"""Build a private ML handoff from ACTUAL MinIO audit records and request IDs.

Ground truth is experimental scenario intent and is NEVER inserted in Wazuh records.
Files are snapshots; export them again after completing collection.
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from minio_to_canonical import normalize


def window_utc(ts):
    dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
    if not dt.tzinfo:
        raise ValueError('timestamp without timezone')
    epoch = int(dt.timestamp())
    start = epoch - epoch % 300
    return datetime.fromtimestamp(start, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def make_window_id(window_start_utc, user):
    """Stable account-window identifier; no label or scenario information."""
    if not user or not window_start_utc.endswith('Z'):
        raise ValueError('Invalid account window key')
    return window_start_utc.replace('-', '').replace(':', '') + '__' + user


def export(raw_path, manifest_path, output_dir, *, mode="collect", input_kind="raw"):
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    attempted = 0
    with manifest_path.open(newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            attempted += 1
            req = row.get('request_id', '')
            if req:
                if req in manifest:
                    raise ValueError('Duplicate request ID in manifest')
                if row.get('label') not in ('0','1'):
                    raise ValueError('Invalid ground truth label')
                manifest[req] = row
    matched = {}
    outside = invalid = rejected_mismatch = 0
    with raw_path.open(encoding='utf-8-sig') as f:
        for line in f:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if input_kind == 'canonical':
                    if not isinstance(record, dict):
                        raise ValueError('Expected canonical JSON object')
                    allowed = {'event_id', 'timestamp', 'user', 'operation', 'bucket',
                               'object', 'bytes_transferred', 'status', 'source_ip', 'source'}
                    required = allowed - {'source_ip'}
                    if not required.issubset(record) or set(record) - allowed:
                        raise ValueError('Unexpected canonical fields (possible labels/secrets)')
                    event = record
                    if '_' not in event['event_id']:
                        raise ValueError('Malformed canonical event ID')
                    req = event['event_id'].rsplit('_', 1)[-1]
                else:
                    event = normalize(record)
                    if event is None:
                        continue
                    req = record.get('requestID')
            except (ValueError, TypeError, KeyError, UnicodeDecodeError):
                invalid += 1
                continue
            row = manifest.get(req)
            if not row:
                outside += 1
                continue
            if any(row.get(x) != event[x] for x in ('user','bucket','object','operation')):
                rejected_mismatch += 1
                continue
            if req not in matched:
                matched[req] = (event, row)
    rows = sorted(matched.values(), key=lambda er: (er[0]['timestamp'], er[0]['event_id']))
    # No labels/scenario IDs in events.jsonl: safe for feature extraction.
    with (output_dir / 'events.jsonl').open('w', encoding='utf-8') as f:
        for event, _ in rows:
            f.write(json.dumps(event, ensure_ascii=False) + '\n')
    with (output_dir / 'ground_truth.csv').open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['event_id','label','scenario_id','episode_id'])
        writer.writeheader()
        for event, row in rows:
            writer.writerow({'event_id':event['event_id'], 'label':row['label'],
                             'scenario_id':row['scenario_id'],'episode_id':row['episode_id']})
    groups = defaultdict(list)
    for event, row in rows:
        key = (window_utc(event['timestamp']), event['user']) if mode == 'collect' else (row['episode_id'], event['user'])
        groups[key].append((event,row))
    time_field = 'window_start_utc' if mode == 'collect' else 'episode_id'
    window_fields = (['window_id'] if mode == 'collect' else []) + [time_field,'user','request_count','successful_requests',
                     'failed_requests','get_count','head_count','put_count','delete_count',
                     'bytes_downloaded','unique_objects']
    label_fields = (['window_id'] if mode == 'collect' else []) + [time_field,'user','label','scenario_id'] + ([] if time_field == 'episode_id' else ['episode_id'])
    prefix = 'windows' if mode == 'collect' else 'episodes'
    with (output_dir/f'{prefix}_features.csv').open('w',newline='',encoding='utf-8') as wf, \
         (output_dir/f'{prefix}_ground_truth.csv').open('w',newline='',encoding='utf-8') as wl:
        features, labels = csv.DictWriter(wf,window_fields),csv.DictWriter(wl,label_fields)
        features.writeheader(); labels.writeheader()
        for (start,user), items in sorted(groups.items()):
            es = [e for e,_ in items]
            intents = {(r['label'],r['scenario_id'],r['episode_id']) for _,r in items}
            # A user/window must contain one episode to avoid labeling ambiguity.
            if len(intents) != 1:
                raise ValueError(f'Multiple episodes within one user/window: {user} {start}')
            lab,scenario,episode = next(iter(intents))
            window_ident = {'window_id': make_window_id(start, user)} if mode == 'collect' else {}
            features.writerow({**window_ident, time_field:start,'user':user,
                'request_count':len(es),
                'successful_requests':sum(e['status']=='success' for e in es),
                'failed_requests':sum(e['status']=='failure' for e in es),
                'get_count':sum(e['operation']=='GetObject' for e in es),
                'head_count':sum(e['operation']=='HeadObject' for e in es),
                'put_count':sum(e['operation']=='PutObject' for e in es),
                'delete_count':sum(e['operation']=='DeleteObject' for e in es),
                'bytes_downloaded':sum(e['bytes_transferred'] for e in es if e['operation']=='GetObject'),
                'unique_objects':len({(e['bucket'],e['object']) for e in es})})
            labels.writerow({**window_ident, **{time_field:start,'user':user,'label':lab, 'scenario_id':scenario},
                             **({} if time_field == 'episode_id' else {'episode_id':episode})})
    counts = dict(Counter(row['label'] for _,row in rows))
    quality = {'mode':mode,'source':'real MinIO S3 audit from controlled lab scenarios',
               'labels_are':'controlled scenario intent, not observed attack outcome',
               'manifest_rows':attempted,'manifest_with_request_id':len(manifest),
               'matched_events':len(rows),'unmatched_manifest_requests':len(manifest)-len(rows),
               'unmatched_external_audit_events':outside,'invalid_audit_lines':invalid,
               'mismatched_request_fields':rejected_mismatch,'labeled_groups':len(groups),
               'event_label_counts':counts,
               'note':'Windows must represent real five-minute UTC bins. Smoke runs do not constitute independent five-minute collection periods.'}
    (output_dir/'quality_report.json').write_text(json.dumps(quality,indent=2),encoding='utf-8')
    print(f"[ML] matched={len(rows)}/{len(manifest)} groups={len(groups)} labels={counts}")
    print(f'[ML] Handoff: {output_dir}')
    return quality


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=['collect','smoke'],default='collect')
    p.add_argument('--input-kind',choices=['raw','canonical'],default='raw',
                   help='canonical permits a safe replay from published sanitized events')
    a=p.parse_args()
    export(a.raw,a.manifest,a.out,mode=a.mode,input_kind=a.input_kind)

if __name__=='__main__':
    main()
