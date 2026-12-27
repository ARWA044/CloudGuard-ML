
"""Export validated ML windows from processed AWS S3 events."""

import argparse
import json
from pathlib import Path

from export import export_normalized


ROOT = Path(__file__).resolve().parent / "private"

CAMPAIGNS = {
    "coverage01": 30,
    "scalingtest01": 10,
    "overnight01": 75,
    "overnight02": 225,
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="handoff01")
    args = parser.parse_args()

    if not args.run_id.isalnum():
        raise SystemExit("Use an alphanumeric run ID")

    source = ROOT / "final-check" / "events"
    labels = ROOT / "final-check" / "labels"
    destination = ROOT / args.run_id

    # Read cloud ground-truth manifests
    cloud = {}

    for path in sorted(labels.glob("*.json")):
        manifest = read_json(path)
        episode = manifest["episode"]

        if episode in cloud:
            raise ValueError("Duplicate cloud manifest")

        cloud[episode] = manifest

    # Select only the four validated campaigns
    manifests = []
    episodes = set()

    for campaign, expected_count in CAMPAIGNS.items():

        files = sorted((ROOT / campaign).glob("*.json"))

        if len(files) != expected_count:
            raise ValueError(
                f"{campaign}: expected {expected_count} "
                f"manifests, found {len(files)}"
            )

        for path in files:
            manifest = read_json(path)
            episode = manifest["episode"]

            if episode in episodes:
                raise ValueError("Duplicate campaign episode")

            if cloud.get(episode) != manifest:
                raise ValueError("Ground-truth mismatch")

            episodes.add(episode)
            manifests.append(manifest)

    # Read all normalized S3 JSONL files
    files = sorted(source.glob("*.jsonl"))

    if not files:
        raise ValueError("No processed event files")

    def events():
        for path in files:
            with path.open(encoding="utf-8-sig") as f:
                for line in f:
                    if line.strip():
                        yield json.loads(line)

    # Reuse the existing feature extraction logic
    report = export_normalized(
        events(),
        manifests,
        destination,
        source="processed_s3"
    )

    print("\n=== ML HANDOVER QUALITY REPORT ===")
    print(json.dumps(report, indent=2))

    if (
        report["missing"] != 0
        or report["matched"] != report["expected"]
        or report["windows"] != len(manifests)
        or report["dropped_episodes"] != 0
    ):
        raise SystemExit(
            "Quality validation failed. Do not deliver dataset."
        )

    print("\nDataset export successful.")
    print("Output:", destination)


if __name__ == "__main__":
    main()
