"""Verify the public pilot dataset and independently replay its sanitized handoff.

No Docker, raw signed audit, credentials, network access, or original source manifest
is needed. This verifies consistency of the *published* dataset, not independent
reconstruction of missing historical request attempts.
"""
import csv
import json
import tempfile
from collections import Counter
from pathlib import Path

from export_ml_handoff import export, make_window_id

ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "datasets/real/pilot01"
HANDOFF = PILOT / "handoff"
HISTORY = ROOT / "datasets/real/all_sanitized_minio_events.jsonl"


def csvrows(path):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def events(path):
    with path.open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def by_key(rows, field):
    keys = [r[field] for r in rows]
    if len(keys) != len(set(keys)):
        raise AssertionError(f"Duplicate {field}")
    return {r[field]: r for r in rows}


def verify():
    history = events(HISTORY)
    pilot_events = events(HANDOFF / "events.jsonl")
    evlabels = csvrows(HANDOFF / "ground_truth.csv")
    manifest = csvrows(PILOT / "request_manifest_reconstructed.csv")
    features = csvrows(HANDOFF / "windows_features.csv")
    labels = csvrows(HANDOFF / "windows_ground_truth.csv")
    report = json.loads((HANDOFF / "quality_report.json").read_text(encoding="utf-8"))

    assert len(history) == 778 and len({x["event_id"] for x in history}) == 778
    assert len(pilot_events) == 334
    assert len(evlabels) == len(manifest) == 334
    assert len(features) == len(labels) == 43
    assert report["matched_events"] == 334 and report["labeled_groups"] == 43
    assert report["manifest_rows"] == 533 and report["manifest_with_request_id"] == 334

    original_by_id = by_key(pilot_events, "event_id")
    assert set(original_by_id) <= {e["event_id"] for e in history}
    truth = by_key(evlabels, "event_id")
    requests = by_key(manifest, "request_id")
    assert set(truth) == set(original_by_id)
    assert {e["event_id"].rsplit("_", 1)[-1] for e in pilot_events} == set(requests)
    assert Counter(r["label"] for r in evlabels) == {"0": 115, "1": 219}
    for e in pilot_events:
        assert "label" not in e and "requestHeader" not in e
        m = requests[e["event_id"].rsplit("_", 1)[-1]]
        assert all(m[k] == e[k] for k in ("user", "operation", "bucket", "object"))
        assert all(m[k] == truth[e["event_id"]][k]
                   for k in ("label", "scenario_id", "episode_id"))
    assert set(r["label"] for r in evlabels) == {"0", "1"}

    source_keys = by_key(features, "window_id")
    label_keys = by_key(labels, "window_id")
    assert set(source_keys) == set(label_keys)
    for key, r in source_keys.items():
        assert key == make_window_id(r["window_start_utc"], r["user"])
        assert "label" not in r and "scenario_id" not in r
        assert all(r[k] == label_keys[key][k] for k in ("user", "window_start_utc"))

    # Rebuild all published features and labels from the canonical audit events
    # and the reconstructed, request-ID-matched source manifest.
    with tempfile.TemporaryDirectory(prefix="cloudguard-replay-") as directory:
        destination = Path(directory)
        quality = export(HANDOFF / "events.jsonl",
                         PILOT / "request_manifest_reconstructed.csv",
                         destination, mode="collect", input_kind="canonical")
        assert quality["matched_events"] == 334
        for filename, key in (("windows_features.csv", "window_id"),
                              ("windows_ground_truth.csv", "window_id"),
                              ("ground_truth.csv", "event_id")):
            actual = by_key(csvrows(destination / filename), key)
            expected = by_key(csvrows(HANDOFF / filename), key)
            assert actual == expected, f"Published dataset differs from replay: {filename}"

    print("PASS: 778 historical audit events, 334 event-label joins, "
          "43 window joins, reproducible sanitized features and labels.")
    print("NOTE: Full reconstruction of 533 original manifest rows is impossible "
          "without the private historical source manifest.")


if __name__ == "__main__":
    verify()
