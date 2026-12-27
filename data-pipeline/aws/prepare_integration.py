"""Build a public development-only integration package for AWS pilot v1.

Run from any directory after placing this script in data-pipeline/aws/.
No AWS calls; original raw CloudTrail logs must be downloaded privately first.
Never publishes original identifiers, timestamps, credentials or test labels.
"""
import csv
import gzip
import json
import random
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from prepare_public_dataset import FEATURES, PRIVATE, PUBLIC, read_table
from process import normalize

ROOT = PRIVATE.parent
RAW = ROOT / "final-check" / "raw-cloudtrail"
PROCESSED = ROOT / "final-check" / "events"
OUT = PUBLIC / "integration"
PRIVATE_MAP = PRIVATE / "integration_window_map.csv"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, records, fields):
    with path.open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(records)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reconstruct_release():
    quality = json.loads((PRIVATE / "quality.json").read_text(encoding="utf-8-sig"))
    require(quality.get("source") == "processed_s3" and
            quality.get("matched") == quality.get("expected") == 2380 and
            quality.get("windows") == 340 and quality.get("missing") == 0 and
            quality.get("dropped_episodes") == 0,
            "Original handoff quality checks failed.")
    f, t, a = (read_table(n) for n in
               ("windows_features.csv", "windows_ground_truth.csv", "audit.csv"))
    require(set(f) == set(t) == set(a) and len(f) == 340,
            "Private window tables are not aligned.")
    slots = sorted({int(row["start_epoch"]) for row in a.values()})
    train = set(slots[:int(len(slots) * .70)])
    val = set(slots[int(len(slots) * .70):int(len(slots) * .85)])
    groups = {"train": [], "validation": [], "test": []}
    for wid in f:  # same input order as original public exporter
        ts = int(a[wid]["start_epoch"])
        split = "train" if ts in train else "validation" if ts in val else "test"
        groups[split].append(wid)
    rng = random.Random(20261227)  # reproduce v1 exactly; not new holdout
    for group in groups.values():
        rng.shuffle(group)

    expected_counts = {"train": 235, "validation": 50, "test": 55}
    answers = rows(PRIVATE / "test_labels_private.csv")
    require(len(answers) == 55, "Private test answer count incorrect.")
    development = []
    mapping = []
    dev_ids = {}
    for split, group in groups.items():
        name = "test_features.csv" if split == "test" else split + ".csv"
        published = rows(PUBLIC / name)
        require(len(published) == len(group) == expected_counts[split],
                f"Published {split} count differs from original split.")
        for i, (wid, pub) in enumerate(zip(group, published), 1):
            sid = f"{split}-{i:04d}"
            clean = {key: f[wid][key] for key in FEATURES}
            label = t[wid]["label"]
            require(label in ("0", "1"), "Invalid ground truth label.")
            if split == "test":
                require(pub == {"sample_id": sid, **clean}
                        and answers[i - 1] == {"sample_id": sid, "label": label},
                        "Private test mapping does not match v1 release.")
            else:
                require(pub == {**clean, "label": label},
                        f"Published {split} features/label do not match.")
                dev_ids[wid] = sid
                development.append(dict(window_id=sid, episode=f"episode-{sid}",
                                        split=split, **clean, label=label,
                                        case=t[wid]["case"]))
            mapping.append(dict(window_id=sid, source_window_id=wid,
                                source_episode=t[wid]["episode"], split=split))
    return a, f, development, mapping, dev_ids


def select_events(audit, features, dev_ids):
    """Match exact CloudTrail event IDs and compare to the validated processed logs."""
    wanted = {}
    for wid, sid in dev_ids.items():
        ids = audit[wid]["event_ids"].split()
        require(len(ids) == int(features[wid]["requests"]),
                "Event count differs from window features.")
        for eid in ids:
            require(eid not in wanted, "Event belongs to multiple windows.")
            wanted[eid] = wid

    processed = {}
    for path in sorted(PROCESSED.rglob("*.jsonl")):
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                if not line.strip():
                    continue
                event = json.loads(line)
                eid = event["event_id"]
                if eid in wanted:
                    require(eid not in processed or processed[eid] == event,
                            "Conflicting processed event IDs.")
                    processed[eid] = event
    require(set(processed) == set(wanted), "Missing validated processed events.")

    raw_paths = sorted(RAW.rglob("*.json.gz"))
    require(bool(raw_paths), f"No raw CloudTrail gzip files under {RAW}.")
    actual = {}
    for path in raw_paths:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for item in json.load(f)["Records"]:
                eid = item.get("eventID")
                if eid not in wanted:
                    continue
                normalized = normalize(item)
                require(normalized == processed[eid],
                        "Raw event differs from validated processed event.")
                require(eid not in actual or actual[eid] == normalized,
                        "Conflicting raw event IDs.")
                actual[eid] = normalized
    require(set(actual) == set(wanted),
            f"Raw CloudTrail incomplete: {len(wanted) - len(actual)} development events missing.")
    return actual, wanted


def make_fixture(actual, wanted, audit, dev_ids):
    """Project only allowed fields to fictional CloudTrail-format records.

    This is a heavily redacted offline fixture, not original CloudTrail evidence.
    Original event membership, role/bucket/object associations, operations,
    known byte counts and in-window timing are preserved.
    """
    actors = {v: f"lab-role-{i:02d}" for i, v in
              enumerate(sorted({r["actor"] for r in actual.values()}), 1)}
    buckets = {v: f"lab-bucket-{i:02d}" for i, v in
               enumerate(sorted({r["bucket"] for r in actual.values()}), 1)}
    objects = {v: f"object-{i:03d}.csv" for i, v in
               enumerate(sorted({r["obj"] for r in actual.values()}), 1)}
    sessions = {wid: "lab-" + uuid.uuid4().hex for wid in dev_ids}
    slots = sorted({int(audit[w]["start_epoch"]) for w in dev_ids})
    fake_base = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp())
    fake_slot = {ts: fake_base + i * 300 for i, ts in enumerate(slots)}
    fixture = []
    event_map = []
    account = "000000000000"
    for eid, r in sorted(actual.items(), key=lambda x: (x[1]["utc"], x[0])):
        wid = wanted[eid]
        ts = int(audit[wid]["start_epoch"])
        observed = int(datetime.fromisoformat(r["utc"]).timestamp())
        require(r["actor"] == audit[wid]["actor"] and ts <= observed < ts + 300
                and not r["error"] and r["op"] in ("GetObject", "PutObject"),
                "Unexpected actor, time, operation or failure in development event.")
        role, bucket, obj = actors[r["actor"]], buckets[r["bucket"]], objects[r["obj"]]
        session = sessions[wid]
        fake_time = datetime.fromtimestamp(fake_slot[ts] + observed - ts,
                                           tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        public_event_id = str(uuid.uuid4())
        size = r["nbytes"]
        size_field = "bytesTransferredOut" if r["op"] == "GetObject" else "bytesTransferredIn"
        record = {
            "eventVersion": "1.09",
            "userIdentity": {
                "type": "AssumedRole",
                "principalId": f"LAB-{role}:{session}",
                "arn": f"arn:aws:sts::{account}:assumed-role/{role}/{session}",
                "accountId": account,
                "sessionContext": {"sessionIssuer": {
                    "type": "Role", "principalId": f"LAB-{role}",
                    "arn": f"arn:aws:iam::{account}:role/{role}",
                    "accountId": account, "userName": role}},
            },
            "eventTime": fake_time,
            "eventSource": "s3.amazonaws.com",
            "eventName": r["op"],
            "awsRegion": "eu-west-1",
            "requestParameters": {"bucketName": bucket,
                                  "key": "lab/cloudguard/m2/" + obj},
            "requestID": uuid.uuid4().hex.upper(),
            "eventID": public_event_id,
            "readOnly": r["op"] == "GetObject",
            "eventType": "AwsApiCall",
            "managementEvent": False,
            "eventCategory": "Data",
        }
        if size is not None:
            record["additionalEventData"] = {size_field: size}
        fixture.append(record)
        event_map.append({"event_id": public_event_id, "window_id": dev_ids[wid]})
    return fixture, event_map


def verify_fixture(fixture, event_map, development):
    mapping = {r["event_id"]: r["window_id"] for r in event_map}
    require(len(mapping) == len(fixture), "Fixture event ID duplication.")
    groups = {}
    for event in fixture:
        row = normalize(event)
        groups.setdefault(mapping[event["eventID"]], []).append(row)
    require(set(groups) == {r["window_id"] for r in development},
            "Development windows do not match CloudTrail fixture.")
    for row in development:
        events = groups[row["window_id"]]
        counts = Counter(e["obj"] for e in events)
        sizes = [e["nbytes"] for e in events if e["nbytes"] is not None]
        calculated = dict(requests=len(events), distinct_objects=len(counts),
                          max_repeats=max(counts.values()),
                          reads=sum(e["op"] == "GetObject" for e in events),
                          writes=sum(e["op"] == "PutObject" for e in events),
                          known_bytes=sum(sizes) if sizes else None,
                          missing_bytes=len(events) - len(sizes))
        for name in FEATURES:
            v = calculated[name]
            require(row[name] == ("" if v is None else str(v)),
                    f"Fixture feature mismatch: {row['window_id']} / {name}")


README = """# CloudGuard-ML — development integration package

This release is an alternate representation of the existing AWS Pilot v1
training and validation data, not a second dataset. The original training,
validation and test CSVs are unchanged.

## Files

- `development_windows.csv`: 285 existing development windows (235 training,
  50 validation), with pseudonymous window and episode identifiers, the
  seven existing numeric feature columns, the known label and scenario case.
  Sort/order within each split corresponds to the original public CSV rows.
- `cloudtrail_dev.jsonl`: one sanitized CloudTrail-format event per line.
  Intended for offline Wazuh JSON parsing and rule development.
- `cloudtrail_dev.json.gz`: the same fixture in an AWS-style Records wrapper.
- `event_window_map.csv`: joins fixture event IDs to development window IDs.

The fixture was built only from CloudTrail events that exactly matched the
validated processed logs and private development-window audit event IDs.
Its event IDs, request IDs, roles, buckets, objects, sessions, account and
timestamps are fictional replacements. Only selected fields are retained;
source IPs, user agents, account data and other administrative events are
not published. Some standard envelope fields are fixed fixture values.
This is not an original export, an authentic CloudTrail file or evidence of
successful native Wazuh ingestion.

## Wazuh member

Use the development event fixture to test decoding and design rules offline.
When producing window-level detections, join alert eventID(s) to
`event_window_map.csv` and aggregate by window. Verify all expected events
were ingested before treating absence of alerts as a normal prediction.
Do not use scenario labels as input to Wazuh rules.

For the actual AWS integration, use the original private S3 CloudTrail logs
through an authorized read-only integration; verify archives and request-ID
coverage. The offline JSON fixture does not replace the native integration.

## Streamlit member

Use `development_windows.csv` to display activity and known simulated
labels. Join predictions and detections on the pseudonymous `window_id`.
Do not train the model with identifiers, labels, split or scenario metadata
as input features.

Suggested ML output: `window_id,predicted_label,anomaly_score`
Suggested Wazuh output: `window_id,detected_label,alert_count`

Use train-0001, validation-0001, etc. for development prediction identifiers
in the corresponding original CSV row order. The existing test prediction
`sample_id` values (test-0001, etc.) are the test window identifiers.

The evaluator keeps the original-ID correspondence and test labels
privately. Test labels and test event records are NOT included here.
Final evaluation requires confirmed event coverage and frozen predictions.
The deterministic v1 campaign/split ordering makes this an exploratory
dataset; a genuinely independent future holdout is recommended.
"""


def main():
    require(not OUT.exists() and not PRIVATE_MAP.exists(),
            "Integration output already exists; no overwrite.")
    audit, features, development, mapping, dev_ids = reconstruct_release()
    actual, wanted = select_events(audit, features, dev_ids)
    fixture, event_map = make_fixture(actual, wanted, audit, dev_ids)
    verify_fixture(fixture, event_map, development)
    # No output before validation succeeds.
    OUT.mkdir()
    write_csv(OUT / "development_windows.csv", development,
              ["window_id", "episode", "split", *FEATURES, "label", "case"])
    write_csv(OUT / "event_window_map.csv", event_map, ["event_id", "window_id"])
    with (OUT / "cloudtrail_dev.jsonl").open("x", encoding="utf-8") as f:
        for event in fixture:
            f.write(json.dumps(event, separators=(",", ":")) + "\n")
    with gzip.open(OUT / "cloudtrail_dev.json.gz", "xt", encoding="utf-8") as f:
        json.dump({"Records": fixture}, f, separators=(",", ":"))
    (OUT / "README.md").write_text(README, encoding="utf-8")
    write_csv(PRIVATE_MAP, mapping,
              ["window_id", "source_window_id", "source_episode", "split"])
    print("Integration package validated.")
    print("Development windows:", len(development))
    print("Sanitized development events:", len(fixture))
    print("Private window mappings:", len(mapping))
    print("Public test labels/events:", 0)
    print("Public output:", OUT)
    print("Private correspondence:", PRIVATE_MAP)


if __name__ == "__main__":
    main()
