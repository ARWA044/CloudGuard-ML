
import json
import os
import subprocess
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])

credentials = json.loads(
    Path(".iam-credentials.json").read_text()
)

images = dict(
    line.strip().split("=", 1)
    for line in Path("images.env").read_text().splitlines()
    if line.strip() and not line.startswith("#")
)

tests = [
    ("employee", "cat", "public/guide_01.txt", True),
    ("employee", "cat", "finance/report_01.txt", False),
    ("employee", "cat", "confidentiel/security_01.txt", False),

    ("external-user", "cat", "public/guide_01.txt", True),
    ("external-user", "cat", "confidentiel/security_01.txt", False),

    ("finance-user", "cat", "finance/report_01.txt", True),
    ("finance-user", "pipe", "finance/iam_test.txt", True),
    ("finance-user", "cat", "confidentiel/security_01.txt", False),

    ("backup-service", "cat", "confidentiel/security_01.txt", True),
    ("backup-service", "pipe", "confidentiel/backup_test.txt", False),

    ("manager", "cat", "confidentiel/security_01.txt", True),
    ("manager", "pipe", "confidentiel/manager_test.txt", False)
]

denied_messages = [
    "access denied",
    "accessdenied",
    "insufficient permissions"
]

passed = 0

print("=" * 85)
print("CLOUDGUARD - IAM SECURITY TESTS")
print("=" * 85)

for user, operation, target, expected in tests:

    env = os.environ.copy()

    env["MC_HOST_test"] = (
        f"http://{user}:{credentials[user]}@minio:9000"
    )

    result = subprocess.run([
        "docker", "run", "--rm", "-i",
        "--network", "cloudguard-storage_cloud_network",
        "-e", "MC_HOST_test",
        images["MINIO_CLIENT_IMAGE"],
        operation,
        f"test/{target}"
    ],
        env=env,
        input="CloudGuard IAM validation\n",
        text=True,
        capture_output=True
    )

    error = (result.stderr + result.stdout).lower()

    if result.returncode == 0:
        actual = "ALLOWED"

    elif any(message in error for message in denied_messages):
        actual = "DENIED"

    else:
        actual = "ERROR"

        details = result.stderr or result.stdout

        for secret in credentials.values():
            details = details.replace(secret, "[REDACTED]")

        print(f"Details: {details.strip()}")

    expected_status = "ALLOWED" if expected else "DENIED"

    success = actual == expected_status

    if success:
        passed += 1

    status = "PASS" if success else "FAIL"

    print(
        f"[{status}] {user:<15} "
        f"{operation:<5} {target:<35} "
        f"{actual}"
    )

print("=" * 85)
print(f"RESULT: {passed}/{len(tests)} tests passed")
print("=" * 85)

raise SystemExit(0 if passed == len(tests) else 1)

