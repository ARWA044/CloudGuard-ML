
"""Bounded CloudGuard extended data collection campaign."""

import argparse
import json
import random
import time
from datetime import datetime, timezone
from pathlib import Path

from pilot import aws, ACTORS, ACCOUNT

WEIGHTS = {
    "review": 30,
    "batch": 25,
    "edit": 25,
    "wide_read": 8,
    "repeat_read": 6,
    "wide_edit": 6,
}

FUNCTION = "cloudguard-dev-v2-activity"


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--windows", type=int, default=60)
    parser.add_argument("--run-id", default="extended01")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--skip-windows", type=int, default=0)

    args = parser.parse_args()

    # Validate arguments
    if not 1 <= args.windows <= 60:
        raise SystemExit("Allowed range: 1-60 windows")

    if not 0 <= args.skip_windows < args.windows:
        raise SystemExit("Invalid number of skipped windows")

    if not args.run_id.isalnum():
        raise SystemExit("Use an alphanumeric run ID")

    # Preserve the original campaign sequence
    rng = random.Random(20261227)

    directory = (
        Path(__file__).resolve().parent
        / "private"
        / args.run_id
    )

    # Generate the complete campaign plan
    plan = []

    for _ in range(args.windows):
        actors = list(ACTORS)
        rng.shuffle(actors)

        plan.append([
            (
                actor,
                rng.choices(
                    list(WEIGHTS),
                    weights=list(WEIGHTS.values())
                )[0]
            )
            for actor in actors
        ])

    # Skip previously completed windows
    plan = plan[args.skip_windows:]

    total = len(plan) * len(ACTORS)

    print("Original windows:", args.windows)
    print("Skipped windows:", args.skip_windows)
    print("Remaining windows:", len(plan))
    print("Identities:", len(ACTORS))
    print("Target episodes:", total)
    print("Maximum S3 activity requests:", total * 10)
    print("Duration (minutes):", len(plan) * 5)

    # Preview mode
    if not args.run:
        print("Preview only. No AWS calls.")
        return

    # Verify AWS identity
    identity = aws("sts", "get-caller-identity")

    if identity["Arn"] != (
        f"arn:aws:iam::{ACCOUNT}:user/cloudguard-admin"
    ):
        raise SystemExit("Unexpected AWS identity")

    # Ensure the existing scheduler is disabled
    schedule = aws(
        "scheduler", "get-schedule",
        "--name", "cloudguard-dev-v2-sample"
    )

    if schedule["State"] != "DISABLED":
        raise SystemExit("Existing scheduler must be disabled")

    # Protect existing campaign results
    directory.mkdir(parents=True, exist_ok=False)

    start = (int(time.time()) // 300 + 1) * 300
    completed = 0

    for index, pairs in enumerate(plan):

        slot = start + index * 300
        window_number = args.skip_windows + index + 1

        print(
            f"\nWindow {window_number}/{args.windows}",
            "Waiting for",
            time.strftime(
                "%H:%M:%S UTC",
                time.gmtime(slot + 30)
            ),
            flush=True
        )

        time.sleep(max(0, slot + 30 - time.time()))

        for actor, case in pairs:

            # Prevent activity from crossing window boundaries
            if not slot <= time.time() < slot + 240:
                raise SystemExit(
                    f"Window {window_number} missed. "
                    f"Campaign stopped after {completed} episodes."
                )

            payload = directory / "input.tmp"
            destination = (
                directory / f"{window_number}-{actor}.json"
            )

            payload.write_bytes(
                json.dumps({
                    "actor": actor,
                    "case": case
                }).encode()
            )

            try:
                result = aws(
                    "lambda", "invoke",
                    "--function-name", FUNCTION,
                    "--payload", "fileb://" + str(payload),
                    str(destination)
                )

            finally:
                payload.unlink(missing_ok=True)

            # Verify Lambda response
            if (
                result.get("FunctionError")
                or result.get("StatusCode") != 200
            ):
                raise SystemExit(
                    "Lambda failure. Campaign stopped."
                )

            manifest = json.loads(destination.read_bytes())

            # Validate ground-truth manifest
            if (
                manifest.get("actor") != actor
                or manifest.get("case") != case
                or not manifest.get("requests")
            ):
                raise SystemExit("Invalid manifest")

            completed += 1

            print(
                datetime.now(timezone.utc).isoformat(),
                f"{completed}/{total}",
                actor,
                case,
                len(manifest["requests"]),
                flush=True
            )

    print("\nCampaign completed:", completed, "episodes")
    print("Manifests:", directory)


if __name__ == "__main__":
    main()
