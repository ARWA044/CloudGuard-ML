"""One-command CloudGuard lab pipeline: real activity -> MinIO audit -> Wazuh -> ML handoff.

Run through infrastructure/scripts/cloudguard.ps1 on Windows. Never stores secrets
in its output; generated logs and manifests remain local, ignored by git.
"""
import argparse
import os
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from export_ml_handoff import export
from stream_minio_audit import stream, existing_ids, forward_once

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'data-pipeline/data/raw_minio_audit.jsonl'
WAZUH_LOG = ROOT / 'infrastructure/shared/logs/minio-audit.jsonl'
CURSOR = ROOT / 'data-pipeline/data/.wazuh_stream_cursor.json'
COLLECTOR = 'cloudguard-audit-collector'
MANAGER = 'cloudguard-wazuh-wazuh.manager-1'
MINIO = 'cloudguard-minio'


def run(cmd, *, quiet=False, check=True):
    completed = subprocess.run([str(v) for v in cmd], cwd=ROOT,
                               capture_output=quiet, text=True)
    if check and completed.returncode:
        if quiet:
            raise RuntimeError(f'Command failed: {cmd[0]} (exit {completed.returncode}). Check Docker/container health.')
        raise RuntimeError(f'Command failed: {cmd[0]} (exit {completed.returncode})')
    return completed


def docker_running(container):
    proc = run(['docker','inspect','-f','{{.State.Running}}',container],quiet=True,check=False)
    return proc.returncode == 0 and proc.stdout.strip() == 'true'


def _host_path(path):
    """Normalize Windows and Docker Desktop bind-source spellings for comparison."""
    s = str(path).replace('\\', '/').lower().rstrip('/')
    for prefix in ('/run/desktop/mnt/host/', '/host_mnt/'):
        if s.startswith(prefix):
            s = s[len(prefix):]
            if len(s) >= 2 and s[1] == '/':
                s = s[0] + ':' + s[1:]
            break
    return s


def check_mount(container, expected):
    """Fail closed if a live container points to a different checkout.

    A second checkout may generate valid MinIO requests but never see the
    collector's raw events or Wazuh's forwarded JSONL.
    """
    proc = run(['docker', 'inspect', container], quiet=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f'Cannot inspect Docker container {container}; check deployment.')
    try:
        mounts = json.loads(proc.stdout)[0]['Mounts']
    except (ValueError, IndexError, KeyError, TypeError):
        raise RuntimeError(f'Invalid Docker mount metadata for {container}')
    target = _host_path(expected.resolve())
    sources = [_host_path(m.get('Source', '')) for m in mounts if m.get('Type') == 'bind']
    if target not in sources:
        raise RuntimeError(
            f'Docker bind-mount MISMATCH for {container}. Expected host path: {expected.resolve()}. '
            f'Actual bind sources: {sources}. Use the checkout already mounted by Docker '
            'or explicitly reconfigure the containers; no activity was generated.'
        )
    print(f'[OK] {container} bind mount matches current checkout.', flush=True)


def preflight_mounts():
    """Check existing live mounts before creating new containers or requests."""
    if docker_running(COLLECTOR):
        check_mount(COLLECTOR, ROOT / 'data-pipeline')
    if docker_running(MANAGER):
        check_mount(MANAGER, ROOT / 'infrastructure/shared/logs')


def ensure_collector():
    if not docker_running(MINIO):
        raise RuntimeError(f'MinIO container not running: {MINIO}. Run existing infrastructure setup first.')
    if docker_running(COLLECTOR):
        check_mount(COLLECTOR, ROOT / 'data-pipeline')
        print('[OK] Audit collector already running.',flush=True)
        return
    # Refuse name collision with stopped container; never delete it silently.
    exists = run(['docker','inspect',COLLECTOR],quiet=True,check=False).returncode == 0
    if exists:
        raise RuntimeError('Audit collector container exists but is stopped. Inspect/restart it or remove it explicitly after verifying its data.')
    mount = str((ROOT/'data-pipeline').resolve())
    print('[INFO] Starting local collector in MinIO network namespace.',flush=True)
    run(['docker','run','-d','--name',COLLECTOR,
         '--network',f'container:{MINIO}',
         '--mount',f'type=bind,source={mount},target=/work',
         '-w','/work','python:3.12-slim','python','scripts/collect_logs.py',
         '--output','/work/data/raw_minio_audit.jsonl'])
    if not docker_running(COLLECTOR):
        raise RuntimeError('Audit collector failed to start; inspect docker logs.')
    check_mount(COLLECTOR, ROOT / 'data-pipeline')


def ensure_audit_hook():
    # Existing MinIO setup uses named webhook and live config update.
    wrapper = ROOT/'infrastructure/minio/scripts/mc_cloudguard.py'
    if not wrapper.exists():
        raise RuntimeError('MinIO client wrapper missing; use project infrastructure installation.')
    print('[INFO] Configuring local MinIO audit webhook (no secrets printed).',flush=True)
    run([sys.executable,wrapper,'admin','config','set','cloudguard',
         'audit_webhook:cloudguard','enable=on','endpoint=http://127.0.0.1:8088/audit'])


def wazuh_ready():
    if not docker_running(MANAGER):
        raise RuntimeError('Wazuh Manager is not running. Install/start it with the existing infrastructure setup.')
    check_mount(MANAGER, ROOT / 'infrastructure/shared/logs')
    a=run(['docker','exec',MANAGER,'sh','-c',
        "grep -q '<logall_json>yes</logall_json>' /var/ossec/etc/ossec.conf && "
        "grep -q '/var/log/cloudguard/minio-audit.jsonl' /var/ossec/etc/ossec.conf && "
        "grep -A 2 'archives:' /etc/filebeat/filebeat.yml | grep -q 'enabled: true'"],quiet=True,check=False)
    return a.returncode == 0


def ensure_wazuh():
    if wazuh_ready():
        print('[OK] Wazuh monitoring and archive indexing configured.',flush=True)
        return
    if os.name != 'nt':
        raise RuntimeError('Wazuh setup needed: run infrastructure/scripts/configure-wazuh.ps1 on Windows.')
    print('[INFO] Applying team Wazuh configuration (backups are created).',flush=True)
    helper = ROOT/'infrastructure/scripts/configure-wazuh.ps1'
    run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',helper])
    if not wazuh_ready():
        raise RuntimeError('Wazuh was not configured successfully; check script output.')


def ensure_object_fixtures():
    run([sys.executable, ROOT/'data-pipeline/scripts/prepare_real_objects.py'])


def quick_test_audit():
    # Trigger a real request, then let the streaming forwarder pick up its event.
    wrapper=ROOT/'infrastructure/minio/scripts/mc_cloudguard.py'
    run([sys.executable,wrapper,'cat','cloudguard/public/cg-lab-01.bin'],quiet=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mode',choices=['smoke','collect','existing'],default='smoke')
    p.add_argument('--run-id',default='team-smoke')
    p.add_argument('--windows',type=int,default=None)
    p.add_argument('--people-per-window',type=int,default=3)
    p.add_argument('--existing-run',type=Path,help='Existing run directory for --mode existing')
    p.add_argument('--skip-wazuh-config',action='store_true')
    p.add_argument('--skip-fixtures',action='store_true')
    a=p.parse_args()
    if a.windows is None:
        a.windows = 2 if a.mode == 'smoke' else 10
    if a.windows < 1:
        p.error('--windows must be positive')
    if not 1 <= a.people_per_window <= 5:
        p.error('--people-per-window must be between 1 and 5')
    if a.mode == 'existing' and not a.existing_run:
        p.error('--existing-run required for --mode existing')
    folder = (a.existing_run if a.mode=='existing' else ROOT/'data-pipeline/data/runs'/a.run_id).resolve()
    if a.mode != 'existing' and (folder/'episode_plan.json').exists():
        raise SystemExit('Run folder already exists. Use a fresh --run-id; never accidentally restart with a different schedule.')
    try:
        preflight_mounts()
    except (OSError, RuntimeError, ValueError) as exc:
        print(f'[FAILED] {exc}', file=sys.stderr)
        return 1
    RAW.parent.mkdir(parents=True,exist_ok=True)
    WAZUH_LOG.parent.mkdir(parents=True,exist_ok=True)
    WAZUH_LOG.touch(exist_ok=True)
    try:
        ensure_collector()
        if not a.skip_wazuh_config:
            ensure_wazuh()
        else:
            print('[WARN] Wazuh configuration check skipped.',flush=True)
        ensure_audit_hook()
        if a.mode != 'existing' and not a.skip_fixtures:
            ensure_object_fixtures()
        # Real activity ensures raw events are generated; streaming is idempotent.
        if a.mode == 'existing':
            if not (folder/'request_manifest.csv').exists():
                raise RuntimeError('Cannot export: request_manifest.csv not found in existing run')
            new,skipped,partial=forward_once(RAW,WAZUH_LOG,CURSOR,existing_ids(WAZUH_LOG))
            print(f'[WAZUH] forwarded={new} skipped={skipped} partial={partial}',flush=True)
            metadata = json.loads((folder/'start_time.json').read_text(encoding='utf-8')) if (folder/'start_time.json').exists() else {}
            mode = metadata.get('mode','collect')
        else:
            ready = threading.Event()
            stop = threading.Event()
            errors=[]
            def worker():
                ready.set()
                try:
                    total=stream(RAW,WAZUH_LOG,CURSOR,stop=stop,poll_seconds=0.6)
                    print(f'[WAZUH] Forwarded {total} sanitized new events during this run.',flush=True)
                except Exception as e:
                    errors.append(e)
            thread=threading.Thread(target=worker,name='audit-stream',daemon=True)
            thread.start(); ready.wait()
            try:
                quick_test_audit()
                run([sys.executable,ROOT/'data-pipeline/scripts/run_scheduled_activity.py',
                     '--mode',a.mode,'--run-id',a.run_id,'--windows',str(a.windows),
                     '--people-per-window',str(a.people_per_window),'--output',folder])
            finally:
                stop.set(); thread.join(timeout=20)
            if errors:
                raise RuntimeError(f'Wazuh streaming failed: {errors[0]}')
            mode=a.mode
        quality=export(RAW,folder/'request_manifest.csv',folder/'handoff',mode=mode)
        if quality['unmatched_manifest_requests']:
            print('[WARN] Some requests have no matching audit record yet. Check collector before sharing ML data.',flush=True)
        print('\n[DELIVERABLES]')
        print('M3 ML features/events + separate ground truth:',folder/'handoff')
        print('M4 Wazuh sanitized stream:',WAZUH_LOG)
        print('Raw collector data stays private:',RAW)
        print('Indexer can be verified with Wazuh Dev Tools (wazuh-archives-*).')
    except KeyboardInterrupt:
        print('[STOP] Completed requests and audit logs preserved. Export existing-run later.',flush=True)
        return 130
    except (OSError,RuntimeError,ValueError) as e:
        print(f'[FAILED] {e}',file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
