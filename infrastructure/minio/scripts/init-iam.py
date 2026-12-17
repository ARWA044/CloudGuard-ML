
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)

users = {
    "employee": "employee-policy",
    "external-user": "employee-policy",
    "finance-user": "finance-policy",
    "backup-service": "readonly-all-policy",
    "manager": "readonly-all-policy"
}

credentials_file = Path(".iam-credentials.json")

if credentials_file.exists():
    credentials = json.loads(
        credentials_file.read_text(encoding="utf-8")
    )
else:
    credentials = {
        user: secrets.token_hex(20)
        for user in users
    }

    fd = os.open(
        credentials_file,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600
    )

    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(credentials, file, indent=4)


def mc(*args):
    result = subprocess.run(
        [sys.executable, "scripts/mc_cloudguard.py", *args],
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        details = result.stderr or result.stdout

        # Do not display passwords in errors.
        for secret in credentials.values():
            details = details.replace(secret, "[REDACTED]")

        print(f"[ERROR] MinIO command failed: {args[:3]}")
        print(details.strip())
        raise SystemExit(1)


for user, policy in users.items():

    mc(
        "admin", "user", "add",
        "cloudguard", user, credentials[user]
    )

    mc(
        "admin", "policy", "attach",
        "cloudguard", policy, "--user", user
    )

    print(f"[OK] {user} -> {policy}")


print("IAM configuration completed.")
