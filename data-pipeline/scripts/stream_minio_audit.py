"""Forward new REAL MinIO audit events to a Wazuh-monitored JSONL, append-only.

- Never forwards raw signed request headers.
- Uses actual MinIO request timestamps; no backdating.
- Replays safely after restart by deriving existing IDs from the destination.
- Checkpoints byte offset after each durable append; protects partial input lines.
- Single writer only. Use cloudguard_pipeline.py to coordinate ownership.
"""
import argparse
import json
import os
import time
from pathlib import Path
from typing import Optional

from minio_to_canonical import normalize


def existing_ids(path):
    result = set()
    if path.exists():
        with path.open('r', encoding='utf-8-sig') as handle:
            for line in handle:
                try:
                    event_id = json.loads(line).get('event_id')
                    if event_id:
                        result.add(event_id)
                except (ValueError, TypeError):
                    # Do not copy or print potentially sensitive lines.
                    continue
    return result


def save_cursor(path, raw, offset):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {'raw_path': str(raw.resolve()), 'offset': offset, 'raw_size': raw.stat().st_size}
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data), encoding='utf-8')
    os.replace(temporary, path)


def forward_once(raw: Path, destination: Path, cursor_file: Path, seen: set):
    if not raw.exists():
        return (0, 0, 0)
    offset = 0
    if cursor_file.exists():
        data = json.loads(cursor_file.read_text(encoding='utf-8'))
        if data.get('raw_path') != str(raw.resolve()):
            raise RuntimeError('Cursor belongs to a different raw file. Choose a fresh cursor.')
        offset = int(data['offset'])
        if raw.stat().st_size < offset:
            raise RuntimeError('Raw audit file was truncated; refusing to silently lose events. Restore the file or use a fresh output/cursor.')
    accepted = skipped = incomplete = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with raw.open('rb') as source, destination.open('a', encoding='utf-8', newline='\n') as target:
        source.seek(offset)
        while True:
            before = source.tell()
            line = source.readline()
            if not line:
                break
            if not line.endswith(b'\n'):
                incomplete += 1
                break  # incomplete concurrent write: never checkpoint it
            after = source.tell()
            try:
                payload = json.loads(line.decode('utf-8-sig'))
                event = normalize(payload)
            except (ValueError, TypeError, UnicodeDecodeError, KeyError):
                event = None
            if event and event['event_id'] not in seen:
                text = json.dumps(event, ensure_ascii=False, separators=(',', ':'))
                target.write(text + '\n')
                target.flush()
                os.fsync(target.fileno())
                seen.add(event['event_id'])
                accepted += 1
            else:
                skipped += 1
            # Destination is durable before advancing the cursor.
            save_cursor(cursor_file, raw, after)
    return accepted, skipped, incomplete


def stream(raw, destination, cursor, *, poll_seconds=1.0, stop=None, on_activity=None):
    seen = existing_ids(destination)
    if stop is None:
        import threading
        stop = threading.Event()
    total = 0
    while not stop.is_set():
        new, skipped, incomplete = forward_once(raw, destination, cursor, seen)
        total += new
        if on_activity and (new or incomplete):
            on_activity(new, skipped, incomplete)
        stop.wait(poll_seconds)
    # One last read after the generator exits.
    new, _, _ = forward_once(raw, destination, cursor, seen)
    return total + new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--cursor', type=Path, required=True)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--poll', type=float, default=1)
    args = parser.parse_args()
    if args.poll <= 0:
        parser.error('--poll must be positive')
    if args.once:
        seen = existing_ids(args.destination)
        new, skipped, incomplete = forward_once(args.input, args.destination, args.cursor, seen)
        print(f'forwarded={new} skipped={skipped} partial_lines={incomplete}')
    else:
        print('[RUN] Streaming sanitized MinIO audit events to Wazuh. Ctrl+C to stop.', flush=True)
        try:
            stream(args.input, args.destination, args.cursor,
                   poll_seconds=args.poll,
                   on_activity=lambda a,b,c: print(f'forwarded={a} skipped={b} partial={c}', flush=True))
        except KeyboardInterrupt:
            print('[STOP] Cursor preserved; restart safely.')

if __name__ == '__main__':
    main()
