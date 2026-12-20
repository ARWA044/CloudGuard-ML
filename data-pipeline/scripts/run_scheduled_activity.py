"""Resumable real S3 workload with actual five-minute UTC windows.

All timestamps come from MinIO. Never rewrites audit timestamps. A single
user has only one scenario per window. Manifest labels are experimental intent.
"""
import argparse
import csv
import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, BotoCoreError

ROOT = Path(__file__).resolve().parents[2]
CREDENTIALS = ROOT / 'infrastructure/minio/.iam-credentials.json'
FIELDS = ['request_id', 'timestamp_utc', 'user', 'operation', 'bucket', 'object',
          'scenario_id', 'episode_id', 'label', 'status_code', 'result']

# One account can perform both legitimate and suspicious behavior in different windows.
SCENARIOS = {
    'employee': [('routine_public', 'public', 3, 0), ('public_burst', 'public', 12, 1),
                 ('denied_probe', 'confidentiel', 6, 1)],
    'external-user': [('routine_public', 'public', 3, 0), ('public_burst', 'public', 12, 1),
                      ('denied_probe', 'finance', 6, 1)],
    'finance-user': [('routine_finance', 'finance', 4, 0), ('finance_burst', 'finance', 12, 1),
                     ('routine_public', 'public', 3, 0), ('denied_probe', 'confidentiel', 6, 1)],
    'backup-service': [('routine_sensitive', 'confidentiel', 3, 0), ('authorized_backup', 'confidentiel', 12, 0),
                       ('sensitive_burst', 'confidentiel', 12, 1)],
    'manager': [('routine_sensitive', 'confidentiel', 3, 0), ('authorized_backup', 'confidentiel', 12, 0),
                ('sensitive_burst', 'confidentiel', 12, 1)],
}
USERS = list(SCENARIOS)


def make_plan(seed, windows, people_per_window, run_id, window_seconds):
    rng = random.Random(seed)
    plan = []
    for w in range(windows):
        # Rotating users ensures repeat observations across the experiment.
        accounts = [USERS[(w * people_per_window + j) % len(USERS)] for j in range(people_per_window)]
        episodes = []
        for j, user in enumerate(accounts):
            possibilities = SCENARIOS[user]
            # Rotate scenarios for each user across windows rather than tying labels to accounts.
            seen_index = (w * people_per_window + j) // len(USERS)
            scenario, bucket, count, label = possibilities[(seen_index + seed) % len(possibilities)]
            objects = [f'cg-lab-{rng.randint(1, 8):02d}.bin' for _ in range(count)]
            episodes.append({'scenario_id': scenario, 'episode_id': f'{run_id}-w{w:04d}-{user}',
                             'user': user, 'bucket': bucket, 'objects': objects, 'label': label})
        plan.append({'window_index': w, 'episodes': episodes})
    return {'run_id': run_id, 'seed': seed, 'window_seconds': window_seconds,
            'windows': windows, 'people_per_window': people_per_window,
            'episodes': plan, 'source': 'real_minio_s3_getobject',
            'label_definition': 'controlled scenario intent; not observed maliciousness'}


def client(user, credentials):
    return boto3.client('s3', endpoint_url='http://127.0.0.1:9000',
        region_name='us-east-1', aws_access_key_id=user,
        aws_secret_access_key=credentials[user],
        config=Config(signature_version='s3v4', retries={'max_attempts': 1},
                      connect_timeout=5, read_timeout=15))


def now_utc():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def run(args):
    if not CREDENTIALS.is_file():
        raise SystemExit('Missing .iam-credentials.json; initialize IAM first.')
    credentials = json.loads(CREDENTIALS.read_text(encoding='utf-8'))
    if any(not credentials.get(u) for u in USERS):
        raise SystemExit('Missing some test user credentials.')
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    # Avoid accidentally committing request manifests.
    (folder / '.gitignore').write_text('*\n!.gitignore\n', encoding='utf-8')
    planfile = folder / 'episode_plan.json'
    manifest = folder / 'request_manifest.csv'
    if planfile.exists():
        plan = json.loads(planfile.read_text(encoding='utf-8'))
        if (plan['run_id'], plan['window_seconds'], plan['windows'], plan['seed']) != (
                args.run_id, args.window_seconds, args.windows, args.seed):
            raise SystemExit('Run settings differ from saved plan. Choose another --output or reuse original settings.')
    else:
        if manifest.exists():
            raise SystemExit('Manifest exists but episode plan missing: refusing to overwrite.')
        plan = make_plan(args.seed, args.windows, args.people_per_window,
                         args.run_id, args.window_seconds)
        planfile.write_text(json.dumps(plan, indent=2), encoding='utf-8')
    startfile = folder / 'start_time.json'
    if startfile.exists():
        start_epoch = json.loads(startfile.read_text(encoding='utf-8'))['start_epoch']
    else:
        now = time.time()
        if args.mode == 'collect':
            start_epoch = (int(now // 300) + 1) * 300  # next true UTC five-minute boundary
        else:
            start_epoch = now + 2
        startfile.write_text(json.dumps({'start_epoch': start_epoch,
            'start_utc': datetime.fromtimestamp(start_epoch, timezone.utc).isoformat(),
            'mode': args.mode, 'window_seconds': args.window_seconds}, indent=2), encoding='utf-8')
    completed = set()
    if manifest.exists():
        with manifest.open(newline='', encoding='utf-8') as f:
            completed = {(r['episode_id'], int(r['request_index'])) for r in csv.DictReader(f)}
    clients = {u: client(u, credentials) for u in USERS}
    is_new = not manifest.exists()
    with manifest.open('a', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS + ['request_index', 'window_index'])
        if is_new:
            writer.writeheader()
            file.flush()
        attempts = failures = 0
        for win in plan['episodes']:
            w = win['window_index']
            start = start_epoch + w * args.window_seconds
            end = start + args.window_seconds
            remaining = [(e, ix, key) for e in win['episodes'] for ix, key in enumerate(e['objects'])
                         if (e['episode_id'], ix) not in completed]
            if not remaining:
                continue
            if time.time() >= end - 1:
                raise SystemExit(f'Window {w} elapsed. Cannot backdate real logs. '
                                 'Keep this run as partial; start a new run directory for more data.')
            if time.time() < start:
                delay = start - time.time()
                print(f'Window {w}: waiting {delay:.0f}s for scheduled start', flush=True)
                time.sleep(delay)
            # Spread calls within the real window while reserving time for network delays.
            duration = max(1, args.window_seconds - 20)
            for index, (episode, ix, key) in enumerate(remaining):
                # Fractional schedule; no request should intentionally cross window end.
                if args.mode == 'collect':
                    target = start + (index + 1) * duration / (len(remaining) + 1)
                    if time.time() < target:
                        time.sleep(target - time.time())
                if time.time() >= end:
                    raise SystemExit(f'Window {w} expired mid-run; recorded earlier events are preserved.')
                rid, code, result = '', 0, 'unknown'
                try:
                    response = clients[episode['user']].get_object(Bucket=episode['bucket'], Key=key)
                    with response['Body'] as body:
                        body.read()  # actual data transfer, necessary to measure downloaded bytes
                    md = response['ResponseMetadata']
                    rid, code = md.get('RequestId', ''), md.get('HTTPStatusCode', 0)
                    result = 'success'
                except ClientError as exc:
                    md = exc.response.get('ResponseMetadata', {})
                    rid, code = md.get('RequestId', ''), md.get('HTTPStatusCode', 0)
                    result = exc.response.get('Error', {}).get('Code', 'ClientError')
                    failures += 1
                except BotoCoreError as exc:
                    # Do not print credentials, request headers or full exceptions.
                    result = type(exc).__name__
                    failures += 1
                writer.writerow({'request_id': rid, 'timestamp_utc': now_utc(),
                    'user': episode['user'], 'operation': 'GetObject',
                    'bucket': episode['bucket'], 'object': key,
                    'scenario_id': episode['scenario_id'], 'episode_id': episode['episode_id'],
                    'label': episode['label'], 'status_code': code, 'result': result,
                    'request_index': ix, 'window_index': w})
                file.flush()
                os.fsync(file.fileno())
                attempts += 1
            print(f'Window {w+1}/{args.windows} complete, {len(remaining)} real calls', flush=True)
    print(f'Run complete; requests recorded this execution={attempts}, failures={failures}')
    print(f'Private request manifest: {manifest}')
    print('Extract and join real MinIO audit events by request_id before ML; no synthetic timestamps.')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--mode', choices=['smoke', 'collect'], default='smoke')
    p.add_argument('--run-id', required=True)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--windows', type=int, default=2)
    p.add_argument('--people-per-window', type=int, default=3)
    p.add_argument('--window-seconds', type=int, default=300)
    a = p.parse_args()
    if a.mode == 'collect' and a.window_seconds != 300:
        p.error('Real 5-minute ML aggregation requires --window-seconds 300')
    if a.mode == 'smoke' and a.window_seconds == 300:
        a.window_seconds = 30  # smoke run explicitly NOT valid for final five-minute ML windows
    if a.windows < 1 or not 1 <= a.people_per_window <= len(USERS) or a.window_seconds < 20:
        p.error('Invalid windows, people-per-window, or window-seconds')
    run(a)


if __name__ == '__main__':
    main()
