"""Extrait de Wazuh Indexer les archives ou les alertes CloudGuard, avec pagination.

La sortie JSONL s'utilise directement avec build_windows.py, export_alerts.py et
trace_alert.py, a la place d'archives.json ou alerts.json.
"""
import argparse

from common import write_jsonl
from indexer_api import indexer

PREFIX = "/var/log/cloudguard/"


def extract(kind, since="now-7d", page=1000):
    query = {"bool": {"filter": [{"prefix": {"location": PREFIX}},
                                 {"range": {"timestamp": {"gte": since}}}]}}
    r = indexer("POST", f"/wazuh-{kind}-4.x-*/_search?scroll=2m",
                {"size": page, "query": query, "sort": ["_doc"], "track_total_hits": True})
    total, rows = r["hits"]["total"]["value"], []
    while r["hits"]["hits"]:
        rows += [h["_source"] for h in r["hits"]["hits"]]
        r = indexer("POST", "/_search/scroll", {"scroll": "2m", "scroll_id": r["_scroll_id"]})
    if len(rows) != total:
        raise RuntimeError(f"extraction incomplete : {len(rows)}/{total}")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=["archives", "alerts"])
    p.add_argument("--since", default="now-7d", help="filtre temporel, ex. now-24h")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    result = extract(a.kind, a.since)
    write_jsonl(a.out, result)
    print(f"{len(result)} documents extraits de wazuh-{a.kind} -> {a.out}")
