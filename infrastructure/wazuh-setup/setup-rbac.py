
import argparse
import getpass
import json
import subprocess
from pathlib import Path

infra = Path(__file__).resolve().parents[1]
setup = infra / "wazuh-setup"
wazuh = infra / "wazuh-docker/single-node"

parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
parser.add_argument("--verify", action="store_true")
args = parser.parse_args()

role = json.loads(
    (setup / "rbac/cloudguard_readonly.json").read_text()
)

mapping = json.loads(
    (setup / "rbac/role_mapping.json").read_text()
)

username = "cloudguard-reader"
role_name = "cloudguard_readonly"

if args.check:
    print("[OK] RBAC configuration files valid")
    print("[INFO] No changes applied")
    raise SystemExit(0)

config = json.loads(subprocess.check_output(
    ["docker", "compose", "config", "--format", "json"],
    cwd=wazuh,
    text=True
))

admin_password = config["services"]["wazuh.manager"][
    "environment"
]["INDEXER_PASSWORD"]

if args.verify:

    reader_password = getpass.getpass(
        "CloudGuard reader password: "
    )

else:

    variables = dict(
        line.strip().split("=", 1)
        for line in (wazuh / ".env").read_text().splitlines()
        if line.strip()
        and not line.startswith("#")
        and "=" in line
    )

    reader_password = variables.get("WAZUH_READER_PASSWORD")

    if not reader_password:
        raise SystemExit(
            "[ERROR] WAZUH_READER_PASSWORD missing"
        )


def request(method, path, user, password, data=None):

    options = [
        "user = " + json.dumps(f"{user}:{password}")
    ]

    if data is not None:
        options.append(
            "data = " + json.dumps(json.dumps(data))
        )

    result = subprocess.run([
        "docker", "compose", "exec", "-T",
        "wazuh.indexer",
        "curl",
        "--config", "-",
        "--silent", "--show-error",
        "--connect-timeout", "5",
        "--max-time", "30",
        "--cacert",
        "/usr/share/wazuh-indexer/config/certs/root-ca.pem",
        "-X", method,
        "-H", "Content-Type: application/json",
        "-w", "\n%{http_code}",
        "https://wazuh.indexer:9200" + path
    ],
        cwd=wazuh,
        input="\n".join(options) + "\n",
        text=True,
        capture_output=True
    )

    if result.returncode != 0:
        raise SystemExit(
            "[ERROR] Indexer connection or TLS validation failed"
        )

    body, code = result.stdout.rsplit("\n", 1)

    return int(code), body


def admin_request(method, path, data=None):

    code, body = request(
        method, path, "admin", admin_password, data
    )

    if code not in (200, 201):
        raise SystemExit(
            f"[ERROR] {method} {path}: HTTP {code}"
        )

    return body


if not args.verify:

    admin_request(
        "PATCH",
        "/_plugins/_security/api/rolesmapping/own_index",
        [
            {
                "op": "replace",
                "path": "/users",
                "value": []
            }
        ]
    )

    print("[OK] Default own_index mapping restricted")

    admin_request(
        "PUT",
        f"/_plugins/_security/api/roles/{role_name}",
        role
    )

    print("[OK] RBAC role configured")

    admin_request(
        "PUT",
        f"/_plugins/_security/api/internalusers/{username}",
        {"password": reader_password}
    )

    print("[OK] Reader account configured")

    admin_request(
        "PUT",
        f"/_plugins/_security/api/rolesmapping/{role_name}",
        mapping
    )

    print("[OK] Role mapping configured")


tests = [
    (
        "Reader authentication",
        "/_plugins/_security/authinfo",
        200
    ),
    (
        "Read Wazuh alerts",
        "/wazuh-alerts-*/_search?size=0&allow_no_indices=true",
        200
    ),
    (
        "Administrative access",
        "/_plugins/_security/api/internalusers",
        403
    )
]

passed = 0

print("=" * 55)
print("CLOUDGUARD - WAZUH RBAC VALIDATION")
print("=" * 55)

for name, path, expected in tests:

    code, body = request(
        "GET", path, username, reader_password
    )

    success = code == expected

    if name == "Reader authentication" and success:

        roles = json.loads(body).get("roles", [])

        success = (
            role_name in roles
            and "own_index" not in roles
        )

        print("[INFO] Assigned roles:", ", ".join(roles))

        if "own_index" in roles:
            print("[ERROR] Unnecessary own_index role detected")

        elif role_name not in roles:
            print("[ERROR] Required RBAC role missing")

    if success:
        passed += 1

    status = "PASS" if success else "FAIL"

    print(
        f"[{status}] {name}: "
        f"HTTP {code} (expected {expected})"
    )

print("=" * 55)
print(f"RESULT: {passed}/{len(tests)} tests passed")
print("=" * 55)

raise SystemExit(0 if passed == len(tests) else 1)
