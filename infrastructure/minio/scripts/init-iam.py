import json
import os
import secrets
import subprocess
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])

users = {
    "employee": "employee-policy",
    "external-user": "employee-policy",
    "finance-user": "finance-policy",
    "backup-service": "readonly-all-policy",
    "manager": "readonly-all-policy"
}

credentials_file = Path(".iam-credentials.json")

if credentials_file.exists():
    credentials = json.loads(credentials_file.read_text())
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

    with os.fdopen(fd, "w") as file:
        json.dump(credentials, file, indent=4)

def mc(*args):
    result = subprocess.run(
        ["python3", "scripts/mc_cloudguard.py", *args],
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit("MinIO command failed. Check configuration.")

for user, policy in users.items():

    mc("admin", "user", "add",
       "cloudguard", user, credentials[user])

    mc("admin", "policy", "attach",
       "cloudguard", policy, "--user", user)

    print(f"[OK] {user} -> {policy}")

print("IAM configuration completed.")
