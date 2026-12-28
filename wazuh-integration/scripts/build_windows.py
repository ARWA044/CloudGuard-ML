"""Agrege les evenements S3 en fenetres (compte, 5 minutes UTC) pour Wazuh.

Entree : archives.json de Wazuh (recommande) ou JSONL CloudTrail.
Sortie : windows.jsonl, sans label ni scenario.
L'option --features-csv convertit test_features.csv, deja agrege par le
membre 2 : ces fenetres n'ont pas d'event_ids, donc pas de trace brute.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone

from common import FEATURES, read_csv, read_jsonl, write_jsonl
from process import digest, normalize  # membre 2


def cloudtrail_events(records):
    """Accepte un evenement brut, une archive Wazuh, ou le module aws-s3."""
    for r in records:
        data = r.get("data", r)
        if isinstance(data, dict):
            yield data.get("aws", data)


def build_windows(records):
    events, roles = {}, {}
    for e in cloudtrail_events(records):
        row = normalize(e)
        if row is None:
            continue
        previous = events.setdefault(row["event_id"], row)
        if previous != row:
            raise ValueError(f"event_id en conflit : {row['event_id']}")
        issuer = ((e.get("userIdentity") or {}).get("sessionContext") or {}).get("sessionIssuer") or {}
        roles[row["actor"]] = issuer.get("userName", "")

    groups = defaultdict(list)
    for row in events.values():
        start = int(datetime.fromisoformat(row["utc"]).timestamp()) // 300 * 300
        groups[start, row["actor"]].append(row)

    for (start, actor), rows in sorted(groups.items()):
        sizes = [r["nbytes"] for r in rows if r["nbytes"] is not None]
        objects = Counter(r["obj"] for r in rows)
        window = {
            "event_type": "cloudguard_window",
            "window_id": digest(str(start) + actor),  # meme formule que export.py (M2)
            "window_start": datetime.fromtimestamp(start, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "actor": actor,
            "role_name": roles[actor],
            "requests": len(rows),
            "distinct_objects": len(objects),
            "max_repeats": max(objects.values()),
            "reads": sum(r["op"] == "GetObject" for r in rows),
            "writes": sum(r["op"] == "PutObject" for r in rows),
            "known_bytes": sum(sizes) if sizes else None,
            "missing_bytes": len(rows) - len(sizes),
            "event_ids": sorted(r["event_id"] for r in rows),
        }
        yield {k: v for k, v in window.items() if v is not None}


def windows_from_features(rows):
    for r in rows:
        w = {"event_type": "cloudguard_window", "window_id": r["sample_id"]}
        w.update({k: int(float(r[k])) for k in FEATURES if r[k] != ""})
        yield w


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--events", help="archives.json Wazuh ou CloudTrail JSONL")
    src.add_argument("--features-csv", help="test_features.csv du membre 2")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    result = list(build_windows(read_jsonl(a.events)) if a.events
                  else windows_from_features(read_csv(a.features_csv)))
    if not result:
        raise SystemExit("Aucune fenetre : verifier la collecte Wazuh.")
    write_jsonl(a.out, result)
    print(f"{len(result)} fenetres -> {a.out}")
