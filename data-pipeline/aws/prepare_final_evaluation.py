"""Prepare three restricted evaluation archives for CloudGuard-ML AWS pilot v1.

Place in data-pipeline/aws beside prepare_integration.py and run locally.
No AWS calls, no changes to the existing public dataset, no Git operations.
Do not publish the output archives on public GitHub.
"""
import csv
import gzip
import io
import json
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from prepare_integration import (
    PRIVATE, PUBLIC, RAW, PRIVATE_MAP, FEATURES, reconstruct_release,
    rows, require, select_events,
)
from process import normalize

DEST = PRIVATE.parent / "final-evaluation-handoff"


def csv_text(records, columns):
    out = io.StringIO(newline="")
    w = csv.DictWriter(out, fieldnames=columns)
    w.writeheader()
    w.writerows(records)
    return out.getvalue()


def jsonl(records):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records)


def archive(path, files):
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(name, body)
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None and set(z.namelist()) == set(files),
                "Archive verification failed.")


def original_records(actual):
    found = {}
    for path in sorted(RAW.rglob("*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for e in json.load(f)["Records"]:
                eid = e.get("eventID")
                if eid not in actual:
                    continue
                require(normalize(e) == actual[eid],
                        "Original CloudTrail record failed reconciliation.")
                require(eid not in found or found[eid] == e,
                        "Conflicting original CloudTrail records.")
                found[eid] = e
    require(set(found) == set(actual), "Original test CloudTrail records missing.")
    return found


def main():
    require(not DEST.exists(), f"Output exists: {DEST}; no overwrite.")
    audit, features, _, mapping, _ = reconstruct_release()
    # The private correspondence from the first release must still match.
    require(rows(PRIVATE_MAP) == mapping, "Private mapping differs from release.")
    test = [r for r in mapping if r["split"] == "test"]
    test_ids = {r["source_window_id"]: r["window_id"] for r in test}
    require(len(test_ids) == len(test) == 55, "Incorrect test window count.")
    sample_map = [{"window_id": r["source_window_id"], "sample_id": r["window_id"]}
                  for r in test]
    test_audit = [audit[w] for w in test_ids]
    # Match normalized events to original CloudTrail by exact event IDs.
    # select_events works on any validated set of windows, not just development.
    actual, wanted = select_events(audit, features, test_ids)
    require(len(actual) == 370, "Expected 370 test events for this v1 release.")
    for wid in test_ids:
        source_ids = audit[wid]["event_ids"].split()
        events = [actual[eid] for eid in source_ids]
        start = int(audit[wid]["start_epoch"])
        for e in events:
            require(e["actor"] == audit[wid]["actor"] and not e["error"]
                    and start <= int(datetime.fromisoformat(e["utc"]).timestamp()) < start + 300,
                    "Test event does not belong to the declared window.")
        repeats = Counter(e["obj"] for e in events)
        sizes = [e["nbytes"] for e in events if e["nbytes"] is not None]
        calculated = dict(requests=len(events), distinct_objects=len(repeats),
                          max_repeats=max(repeats.values()),
                          reads=sum(e["op"] == "GetObject" for e in events),
                          writes=sum(e["op"] == "PutObject" for e in events),
                          known_bytes=sum(sizes) if sizes else None,
                          missing_bytes=len(events)-len(sizes))
        require(all(features[wid][k] == ("" if v is None else str(v))
                    for k, v in calculated.items()),
                "Test event aggregates do not match published test features.")

    raw = original_records(actual)
    order = sorted(actual, key=lambda eid: (actual[eid]["utc"], eid))
    normalized = jsonl([actual[eid] for eid in order])
    original = [raw[eid] for eid in order]
    map_csv = csv_text(sample_map, ["window_id", "sample_id"])
    audit_csv = csv_text(test_audit, list(test_audit[0]))
    meta = json.dumps({
        "dataset": "aws-pilot-v1", "split": "test",
        "windows": len(test), "events": len(actual),
        "source": "validated normalized CloudTrail",
        "labels_in_team_archive": False,
        "original_cloudtrail_records_in_wazuh_archive": len(raw),
    }, indent=2) + "\n"

    team_readme = """# Restricted test integration handoff (M2)
Do not publish this archive on GitHub. It contains original event/request
IDs, original timestamps and hashed infrastructure identifiers.

- test_events.jsonl: 370 normalized AWS test events, exactly the records
  underlying the 55 previously released ML test windows.
- audit.csv: original window IDs, UTC start_epoch, hashed actor, event IDs.
- window_sample_map.csv: original window_id -> existing public sample_id.
- test_features.csv: unchanged published feature rows.
- summary.json: validated counts.

Join Wazuh detection event IDs to audit.csv, aggregate by window_id, then
join window_sample_map.csv to ML predictions by sample_id. Verify archive
coverage before interpreting missing alerts as negative predictions.
Freeze ML preprocessing/model/threshold and Wazuh rules before using test
events to evaluate. No test labels are included. The separate evaluator
must join the frozen results to private labels. Do not train on test data.
The public v1 random seed/schedule limits the strength of this holdout.
"""

    raw_readme = """# Restricted original CloudTrail test records (Wazuh only)
These are exact selected original records, NOT a sanitized fixture.
They have been extracted from the genuine private CloudTrail files by
eventID and verified against the normalized records. The Records wrapper
has been repackaged; it is not an original delivered CloudTrail gzip.

cloudtrail_test.jsonl: one original event per line.
cloudtrail_test.json.gz: the same 370 original events in Records format.
audit.csv and window_sample_map.csv provide the evaluation correspondence.
No test labels and no unrelated administrative events are included.

Real AWS identifiers and context may be present in these records. Share
only with the authorized Wazuh/evaluation teammate through restricted
storage. Do not upload publicly. Freeze rules before testing. This
archive is not proof of native integration; for genuine native ingestion
use authorized read-only access to the project's private S3 raw logs.
"""

    answers = (PRIVATE / "test_labels_private.csv").read_bytes()
    evaluator_readme = """# Evaluator only
Do not give this archive to model/rule developers while tuning or upload it
to public GitHub. It contains the true labels for the 55 existing test IDs.
Join by sample_id only after ML and Wazuh predictions have been frozen.
The evaluator can produce the final comparison and share aggregate metrics
with the Streamlit member. The v1 holdout is exploratory because the
original campaign/split seed is public.
"""

    # Write only after complete validation. Separate recipients and files.
    DEST.mkdir()
    archive(DEST / "01-team-test-handoff.zip", {
        "test_events.jsonl": normalized,
        "audit.csv": audit_csv,
        "window_sample_map.csv": map_csv,
        "test_features.csv": (PUBLIC / "test_features.csv").read_bytes(),
        "summary.json": meta,
        "README.md": team_readme,
    })
    archive(DEST / "02-wazuh-original-test-restricted.zip", {
        "cloudtrail_test.jsonl": jsonl(original),
        "cloudtrail_test.json.gz": gzip.compress(
            json.dumps({"Records": original}, separators=(",", ":")).encode("utf-8")),
        "audit.csv": audit_csv,
        "window_sample_map.csv": map_csv,
        "summary.json": meta,
        "README.md": raw_readme,
    })
    archive(DEST / "03-evaluator-only-answers.zip", {
        "test_labels_private.csv": answers,
        "README.md": evaluator_readme,
    })
    print("Final evaluation handoff validated.")
    print("Test windows:", len(test))
    print("Normalized test events:", len(actual))
    print("Matching original test events:", len(raw))
    print("Test labels in team/Wazuh archives: 0")
    print("Output:", DEST)
    for path in sorted(DEST.glob("*.zip")):
        print(" ", path.name)


if __name__ == "__main__":
    main()
