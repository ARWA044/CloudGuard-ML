
"""Prepare a sanitized public dataset from validated AWS activity."""

import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = HERE / "private" / "handoff01"
PUBLIC = HERE.parents[1] / "dataset" / "aws-pilot-v1"

FEATURES = [
    "requests",
    "distinct_objects",
    "max_repeats",
    "reads",
    "writes",
    "known_bytes",
    "missing_bytes",
]


def read_table(filename):
    result = {}

    with (PRIVATE / filename).open(
        encoding="utf-8-sig", newline=""
    ) as f:
        for row in csv.DictReader(f):
            wid = row["window_id"]

            if wid in result:
                raise ValueError("Duplicate window ID")

            result[wid] = row

    return result


def write_csv(path, rows, columns):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():

    quality = json.loads(
        (PRIVATE / "quality.json").read_text()
    )

    if (
        quality.get("windows") != 340
        or quality.get("missing") != 0
        or quality.get("dropped_episodes") != 0
        or quality.get("matched") != 2380
        or quality.get("source") != "processed_s3"
    ):
        raise ValueError("Dataset quality not validated")

    features = read_table("windows_features.csv")
    truth = read_table("windows_ground_truth.csv")
    audit = read_table("audit.csv")

    if not (
        set(features) == set(truth) == set(audit)
        and len(features) == 340
    ):
        raise ValueError("Dataset alignment failed")

    # Split chronologically without splitting a time slot.
    slots = sorted({
        int(row["start_epoch"])
        for row in audit.values()
    })

    train_end = int(len(slots) * 0.70)
    val_end = int(len(slots) * 0.85)

    train_slots = set(slots[:train_end])
    val_slots = set(slots[train_end:val_end])

    splits = {
        "train": [],
        "validation": [],
        "test": [],
    }

    for wid, row in features.items():

        timestamp = int(audit[wid]["start_epoch"])
        label = int(truth[wid]["label"])

        if label not in (0, 1):
            raise ValueError("Invalid class label")

        # Explicit allowlist excludes private identifiers.
        clean = {
            name: row[name]
            for name in FEATURES
        }

        clean["label"] = label

        if timestamp in train_slots:
            splits["train"].append(clean)

        elif timestamp in val_slots:
            splits["validation"].append(clean)

        else:
            splits["test"].append(clean)

    for name, rows in splits.items():

        if {r["label"] for r in rows} != {0, 1}:
            raise ValueError(
                f"{name} does not contain both classes"
            )

    # Shuffle only within each chronological subset.
    rng = random.Random(20261227)

    for rows in splits.values():
        rng.shuffle(rows)

    private_answers = PRIVATE / "test_labels_private.csv"

    if PUBLIC.exists() or private_answers.exists():
        raise FileExistsError(
            "Release already exists. No overwrite."
        )

    PUBLIC.mkdir(parents=True)

    write_csv(
        PUBLIC / "train.csv",
        splits["train"],
        FEATURES + ["label"]
    )

    write_csv(
        PUBLIC / "validation.csv",
        splits["validation"],
        FEATURES + ["label"]
    )

    test_features = []
    test_labels = []

    for i, row in enumerate(splits["test"], 1):

        sample_id = f"test-{i:04d}"

        test_features.append({
            "sample_id": sample_id,
            **{name: row[name] for name in FEATURES}
        })

        test_labels.append({
            "sample_id": sample_id,
            "label": row["label"]
        })

    write_csv(
        PUBLIC / "test_features.csv",
        test_features,
        ["sample_id"] + FEATURES
    )

    write_csv(
        private_answers,
        test_labels,
        ["sample_id", "label"]
    )

    summary = {
        "source": "AWS S3 simulated laboratory activity",
        "total_windows": len(features),
        "window_duration_seconds": 300,
        "split_method": "chronological",
        "training_rows": len(splits["train"]),
        "validation_rows": len(splits["validation"]),
        "test_rows": len(splits["test"]),
        "features": FEATURES,
        "labels": {
            "0": "normal",
            "1": "simulated unusual activity"
        },
        "request_coverage": "100%",
        "test_labels_public": False
    }

    (PUBLIC / "dataset_summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print(json.dumps(summary, indent=2))
    print("Public dataset:", PUBLIC)
    print("Private test labels:", private_answers)


if __name__ == "__main__":
    main()
