"""Local-only HTTP audit receiver; raw events require later normalization.

Configure a MinIO audit webhook to POST JSON here only after checking the
installed MinIO version and confirming the audit target endpoint.
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

LOCK = Lock()


def handler_factory(output, token):
    class Receiver(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != '/audit':
                self.send_error(404)
                return
            if token and self.headers.get('Authorization') != 'Bearer ' + token:
                self.send_error(401)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024 * 1024:
                    self.send_error(413)
                    return
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('expected JSON object')
                with LOCK, output.open('a', encoding='utf-8') as handle:
                    handle.write(json.dumps(data) + '\n')
            except (ValueError, UnicodeError, json.JSONDecodeError):
                self.send_error(400)
                return
            self.send_response(204)
            self.end_headers()
    return Receiver


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8088)
    p.add_argument('--output', type=Path, default=Path('data-pipeline/data/raw_minio_audit.jsonl'))
    p.add_argument('--token-env', default='CLOUDGUARD_AUDIT_TOKEN')
    a = p.parse_args()
    import os
    if a.host not in ('127.0.0.1', '::1', 'localhost'):
        p.error('Receiver is restricted to loopback. Use a secured reverse proxy for remote collection.')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    print(f'Listening on http://{a.host}:{a.port}/audit (raw records, unverified)', flush=True)
    ThreadingHTTPServer((a.host, a.port), handler_factory(a.output, os.getenv(a.token_env))).serve_forever()


if __name__ == '__main__':
    main()
