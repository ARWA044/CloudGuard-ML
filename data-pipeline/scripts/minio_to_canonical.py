"""Convert raw MinIO audit webhook JSONL to canonical log schema and separate ground truth.
Join controlled scenario labels using MinIO requestID; never add labels to features.
Raw headers and credentials never enter canonical output.
"""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

READ_OPERATIONS = {"GetObject", "HeadObject", "PutObject", "DeleteObject"}


def normalize(raw):
    api = raw.get("api")
    if not isinstance(api, dict) or api.get("name") not in READ_OPERATIONS:
        return None
    request_id = raw.get("requestID")
    timestamp = raw.get("time")
    if not request_id or not timestamp:
        return None
    dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp lacks timezone")
    code = int(api.get("statusCode", 0))
    user = raw.get("accessKey")
    if not user:
        raise ValueError("missing accessKey")
    return {
        "event_id": f"{raw.get('deploymentid', 'minio')}_{request_id}",
        "timestamp": dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "user": user,
        "operation": api["name"],
        "bucket": api.get("bucket") or "unknown",
        "object": api.get("object") or "(none)",
        "bytes_transferred": max(0, int(api.get("tx", 0) or 0)) if api["name"] == "GetObject" and 200 <= code < 300 else 0,
        "status": "success" if 200 <= code < 300 else "failure",
        "source_ip": raw.get("remotehost", "").split(":")[0],
        "source": "minio_audit",
    }


def process(args):
    output = Path(args.output)
    labels_path = Path(args.labels)
    output.parent.mkdir(parents=True, exist_ok=True)
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    scenarios = {}
    if args.requests:
        with Path(args.requests).open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("request_id"):
                    scenarios[row["request_id"]] = row
    seen = set()
    accepted = matched = skipped = 0
    with Path(args.input).open(encoding="utf-8") as src, output.open("w", encoding="utf-8") as out, labels_path.open("w", newline="", encoding="utf-8") as gt:
        writer = csv.DictWriter(gt, fieldnames=["event_id", "label", "scenario_id", "episode_id"])
        writer.writeheader()
        for n, line in enumerate(src, 1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
                event = normalize(raw)
                if event is None or event["event_id"] in seen:
                    skipped += 1
                    continue
            except (ValueError, TypeError, KeyError) as exc:
                print(f"Skipped raw line {n}: {exc}")
                skipped += 1
                continue
            out.write(json.dumps(event, ensure_ascii=False) + "\n")
            seen.add(event["event_id"])
            accepted += 1
            req_id = raw["requestID"]
            if req_id in scenarios:
                row = scenarios[req_id]
                # Avoid silently accepting a mismatched event/request label.
                if (row["user"] == event["user"] and row["bucket"] == event["bucket"]
                        and row["object"] == event["object"] and row["operation"] == event["operation"]):
                    writer.writerow({"event_id": event["event_id"], "label": row["label"],
                                     "scenario_id": row["scenario_id"], "episode_id": row["episode_id"]})
                    matched += 1
    print(f"normalized={accepted} labeled={matched} skipped={skipped}")
    print("Unmatched real events are intentionally left unlabeled; do not invent labels.")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--labels", required=True)
    p.add_argument("--requests", help="request_manifest.csv from run_real_activity.py")
    process(p.parse_args())

if __name__ == "__main__":
    main()
