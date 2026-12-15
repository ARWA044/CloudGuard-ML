
import argparse
import hashlib
import json
import os
import secrets
import subprocess
import tempfile

from datetime import datetime, timezone
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1]
MINIO = INFRA / "minio"
BACKUPS = Path.home() / "cloudguard-backups"

BUCKETS = ["public", "finance", "confidentiel"]

os.umask(0o077)

BACKUPS.mkdir(mode=0o700, exist_ok=True)
BACKUPS.chmod(0o700)

config = json.loads(subprocess.check_output([
    "docker", "compose",
    "--env-file", "images.env",
    "--env-file", ".env",
    "config", "--format", "json"
], cwd=MINIO))

credentials = config["services"]["minio"]["environment"]

user = credentials["MINIO_ROOT_USER"]
password = credentials["MINIO_ROOT_PASSWORD"]

env = os.environ.copy()

env["MC_HOST_cloudguard"] = (
    f"http://{user}:{password}@minio:9000"
)

images = dict(
    line.strip().split("=", 1)
    for line in (MINIO / "images.env").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)


def timestamp():
    return datetime.now(timezone.utc).strftime(
        "%Y%m%d-%H%M%S"
    )


def mc(*args, directory=None, readonly=False):

    command = [
        "docker", "run", "--rm",
        "--network", "cloudguard-storage_cloud_network",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "-e", "HOME=/tmp",
        "-e", "MC_HOST_cloudguard"
    ]

    if directory is not None:

        mode = "ro" if readonly else "rw"

        command.extend([
            "-v",
            f"{directory.resolve()}:/backup:{mode}"
        ])

    command.extend([
        images["MINIO_CLIENT_IMAGE"],
        "--config-dir", "/tmp/mc",
        *args
    ])

    subprocess.run(
        command,
        env=env,
        check=True
    )


def checksum(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def manifest(directory):

    return {
        str(path.relative_to(directory)): checksum(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def backup():

    destination = BACKUPS / (
        "minio-" + timestamp() + "-" + secrets.token_hex(3)
    )

    destination.mkdir(mode=0o700)

    checksums = {}

    print("=" * 55)
    print("CLOUDGUARD - MINIO BACKUP")
    print("=" * 55)

    for bucket in BUCKETS:

        directory = destination / bucket
        directory.mkdir()

        mc(
            "mirror",
            f"cloudguard/{bucket}",
            "/backup",
            directory=directory
        )

        checksums[bucket] = manifest(directory)

        print(
            f"[PASS] {bucket}: "
            f"{len(checksums[bucket])} files backed up"
        )

    (destination / "manifest.json").write_text(
        json.dumps(checksums, indent=2) + "\n"
    )

    print("[PASS] SHA-256 manifest generated")
    print(f"[INFO] Backup location: {destination}")
    print("[PASS] Backup completed")

    return destination


def restore_test(source):

    expected = json.loads(
        (source / "manifest.json").read_text()
    )

    restore_id = timestamp() + "-" + secrets.token_hex(3)

    passed = 0

    print("=" * 55)
    print("CLOUDGUARD - MINIO RESTORE TEST")
    print("=" * 55)

    for bucket in BUCKETS:

        original = source / bucket

        if not original.is_dir():
            raise SystemExit(
                f"[FAIL] Missing backup directory: {bucket}"
            )

        if manifest(original) != expected[bucket]:
            raise SystemExit(
                f"[FAIL] Backup integrity mismatch: {bucket}"
            )

        target = f"restore-{restore_id}-{bucket}"

        mc("mb", f"cloudguard/{target}")

        mc(
            "anonymous", "set", "none",
            f"cloudguard/{target}"
        )

        mc(
            "mirror",
            "/backup",
            f"cloudguard/{target}",
            directory=original,
            readonly=True
        )

        with tempfile.TemporaryDirectory(
            dir=BACKUPS
        ) as temporary:

            verification = Path(temporary)

            mc(
                "mirror",
                f"cloudguard/{target}",
                "/backup",
                directory=verification
            )

            restored = manifest(verification)

            if restored != expected[bucket]:
                raise SystemExit(
                    f"[FAIL] Restored data mismatch: {bucket}"
                )

        passed += 1

        print(f"[PASS] Restored bucket: {target}")
        print(
            f"[PASS] SHA-256 integrity verified: "
            f"{len(expected[bucket])} files"
        )

    print("=" * 55)
    print(f"RESULT: {passed}/{len(BUCKETS)} buckets verified")
    print("[PASS] Restore test completed")
    print("[INFO] Original buckets preserved")
    print("=" * 55)


parser = argparse.ArgumentParser()

parser.add_argument(
    "--backup-only",
    action="store_true"
)

parser.add_argument(
    "--restore",
    type=Path
)

args = parser.parse_args()

if args.restore:

    restore_test(args.restore.resolve())

else:

    source = backup()

    if not args.backup_only:
        restore_test(source)
