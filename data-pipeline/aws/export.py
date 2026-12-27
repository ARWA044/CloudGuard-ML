"""Build a conservative handoff from Wazuh archive hits and private manifests."""
import csv
import json
import sys
from collections import defaultdict, Counter
from datetime import datetime
from pathlib import Path
from activity import ROOT, CASES, UNUSUAL
from process import normalize, digest


def normalized_hits(hits):
    for hit in hits:
        e = hit.get("_source", hit)["data"]["aws"]
        if not ((e.get("requestParameters") or {}).get("key") or "").startswith(ROOT):
            continue
        r = normalize(e)
        if r:
            yield r


def export(hits, manifests, out):
    return export_normalized(
        normalized_hits(hits),
        manifests,
        out,
        source="wazuh_archives"
    )


def export_normalized(rows, manifests, out, source="processed_s3"):
    wanted = {}
    cases = {}
    for m in manifests:
        if m["case"] == "seed":
            continue
        ep = m["episode"]
        if ep in cases or m["case"] not in CASES or not m["requests"]:
            raise ValueError("bad manifest")
        cases[ep] = m["case"]
        for rid, op in m["requests"]:
            if not rid or rid in wanted:
                raise ValueError("duplicate request in truth")
            wanted[rid] = (ep, op)
    events, matched = {}, {}
    groups = defaultdict(list)
    slots = defaultdict(set)
    for r in rows:
        eid, rid = r["event_id"], r["request_id"]
        if eid in events:
            if events[eid] != r:
                raise ValueError("conflicting event IDs")
            continue
        events[eid] = r
        start = int(datetime.fromisoformat(r["utc"]).timestamp())//300*300
        slot = (start,r["actor"])
        ep = None
        if rid in wanted:
            ep, op = wanted[rid]
            if op != r["op"] or rid in matched or r["error"]:
                raise ValueError("ambiguous or failed request")
            matched[rid] = eid
            slots[ep].add(slot)
        groups[slot].append((ep,r))
    missing = set(wanted)-set(matched)
    bad = {wanted[rid][0] for rid in missing}
    features, truth, audit = [], [], []
    patterns = defaultdict(set)
    for (start, actor), group in sorted(groups.items()):
        eps = {ep for ep,r in group}
        if None in eps or len(eps)!=1:
            continue
        ep = next(iter(eps))
        if ep in bad or len(slots[ep])!=1:
            continue
        rows = [r for _,r in group]
        sizes = [r["nbytes"] for r in rows if r["nbytes"] is not None]
        wid = digest(str(start)+actor)
        stats = dict(requests=len(rows), distinct_objects=len({r["obj"] for r in rows}),
                     max_repeats=max(Counter(r["obj"] for r in rows).values()),
                     reads=sum(r["op"]=="GetObject" for r in rows),
                     writes=sum(r["op"]=="PutObject" for r in rows),
                     known_bytes=sum(sizes) if sizes else None, missing_bytes=len(rows)-len(sizes))
        label = int(cases[ep] in UNUSUAL)
        patterns[tuple(stats.values())].add(label)
        features.append(dict(window_id=wid, **stats))
        truth.append(dict(window_id=wid,label=label,case=cases[ep],episode=ep))
        audit.append(dict(window_id=wid,start_epoch=start,actor=actor,event_ids=" ".join(sorted(r["event_id"] for r in rows))))
    report = dict(source=source, expected=len(wanted),matched=len(matched),missing=len(missing),
                  dropped_episodes=len(cases)-len(features),windows=len(features),
                  classes=dict(Counter(r["label"] for r in truth)),
                  scenarios=dict(Counter(r["case"] for r in truth)),
                  conflicting_patterns=sum(len(v)>1 for v in patterns.values()))
    out.mkdir(parents=True,exist_ok=False)
    (out/"quality.json").write_text(json.dumps(report,indent=2))
    if not features:
        raise ValueError("No complete windows. Inspect quality.json and Wazuh mapping.")
    for name, records in [("windows_features",features),("windows_ground_truth",truth),("audit",audit)]:
        with (out/(name+".csv")).open("w",newline="") as f:
            w = csv.DictWriter(f,fieldnames=list(records[0]))
            w.writeheader()
            w.writerows(records)
    return report


if __name__ == "__main__":
    source, labels, dest = map(Path,sys.argv[1:])
    with source.open(encoding="utf-8-sig") as f:
        print(export((json.loads(line) for line in f if line.strip()),
                     (json.loads(p.read_text()) for p in labels.glob("*.json")),dest))
