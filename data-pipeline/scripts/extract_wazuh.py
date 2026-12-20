"""Extract all matching Wazuh Indexer records with the Scroll API.

Requires requests; real connections need Wazuh credentials and a trusted CA.
Default index is configurable because normal archived events need explicit indexing.
"""
import argparse
import json
import os
from pathlib import Path


def extract(base, index, start, end, source, outfile, username, password, ca, batch):
    import requests
    session = requests.Session()
    session.auth = (username, password)
    session.verify = ca
    session.headers.update({'Content-Type': 'application/json'})
    base = base.rstrip('/')
    # Dedicated index or source filter must be agreed with M4 to include normal events.
    filters = [{'range': {'@timestamp': {'gte': start, 'lt': end}}}]
    if source:
        filters.append({'term': {'data.source.keyword': source}})
    payload = {'size': batch, 'sort': ['_doc'], 'query': {'bool': {'filter': filters}}}
    scroll_id = None
    count = 0
    try:
        response = session.post(f'{base}/{index}/_search', params={'scroll': '2m'}, json=payload, timeout=30)
        response.raise_for_status()
        page = response.json()
        scroll_id = page.get('_scroll_id')
        with outfile.open('w', encoding='utf-8') as out:
            while True:
                hits = page.get('hits', {}).get('hits', [])
                if not hits:
                    break
                for hit in hits:
                    out.write(json.dumps(hit.get('_source', {})) + '\n')
                    count += 1
                if not scroll_id:
                    raise RuntimeError('Scroll ID missing; export might be incomplete')
                response = session.post(f'{base}/_search/scroll', json={'scroll': '2m', 'scroll_id': scroll_id}, timeout=30)
                response.raise_for_status()
                page = response.json()
                scroll_id = page.get('_scroll_id', scroll_id)
    finally:
        if scroll_id:
            try:
                session.delete(f'{base}/_search/scroll', json={'scroll_id': [scroll_id]}, timeout=10)
            except requests.RequestException:
                pass
    return count


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--url', default='https://localhost:9200')
    p.add_argument('--index', required=True, help='Allowed Indexer index pattern agreed with M4')
    p.add_argument('--start', required=True, help='UTC ISO8601, inclusive')
    p.add_argument('--end', required=True, help='UTC ISO8601, exclusive')
    p.add_argument('--source', default='', help='Exact data.source.keyword value; omit if not mapped')
    p.add_argument('--out', type=Path, default=Path('data-pipeline/data/wazuh_export.jsonl'))
    p.add_argument('--ca', default=os.getenv('WAZUH_CA_CERT'))
    p.add_argument('--batch', type=int, default=500)
    a = p.parse_args()
    username, password = os.getenv('WAZUH_INDEXER_USER'), os.getenv('WAZUH_INDEXER_PASSWORD')
    if not username or not password or not a.ca:
        p.error('Set WAZUH_INDEXER_USER, WAZUH_INDEXER_PASSWORD and WAZUH_CA_CERT (trusted CA)')
    if not 1 <= a.batch <= 10000 or not a.index.replace('-', '').replace('_', '').replace('*', '').replace('.', '').isalnum():
        p.error('Invalid batch size or index pattern')
    a.out.parent.mkdir(parents=True, exist_ok=True)
    n = extract(a.url, a.index, a.start, a.end, a.source, a.out, username, password, a.ca, a.batch)
    print(f'exported={n} file={a.out} (inspect full index coverage before treating as complete)')


if __name__ == '__main__':
    main()
