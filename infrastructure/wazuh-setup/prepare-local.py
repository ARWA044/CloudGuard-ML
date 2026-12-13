
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

infra = Path(__file__).resolve().parents[1]
setup = infra / "wazuh-setup"
upstream = infra / "wazuh-docker"

VERSION = "v4.14.11"
INDEXER_IMAGE = "wazuh/wazuh-indexer:4.14.11"

template = setup / "docker-compose.template.yml"

required_files = [
    template,
    setup / ".env.example",
    setup / "rbac/cloudguard_readonly.json",
    setup / "rbac/role_mapping.json"
]

for path in required_files:
    if not path.is_file():
        raise SystemExit(f"Missing file: {path.name}")

for path in required_files:
    if path.suffix == ".json":
        json.loads(path.read_text())

print("[OK] Configuration templates available")

if "--check" in sys.argv:
    print("[OK] JSON configuration syntax valid")
    print("[OK] Preparation checks completed")
    print("[INFO] No local files modified")
    raise SystemExit(0)

if upstream.exists():
    raise SystemExit(
        "Existing Wazuh installation detected. "
        "No files modified."
    )


def generate_password():
    return "Aa9!" + secrets.token_hex(20)


def generate_hash(password):

    result = subprocess.run(
        [
            "docker", "run", "--rm", "-i",
            "--entrypoint", "bash",
            INDEXER_IMAGE,
            "-c",
            """
            IFS= read -r password
            [ -n "$password" ] || exit 1
            export password
            export JAVA_HOME=/usr/share/wazuh-indexer/jdk
            bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/hash.sh -env password
            """
        ],
        input=password + "\n",
        text=True,
        capture_output=True,
        check=True
    )

    match = re.search(
        r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}",
        result.stdout
    )

    if not match:
        raise RuntimeError("bcrypt hash generation failed")

    return match.group(0)


passwords = {
    "WAZUH_ADMIN_PASSWORD": generate_password(),
    "WAZUH_DASHBOARD_PASSWORD": generate_password(),
    "WAZUH_API_PASSWORD": generate_password(),
    "WAZUH_READER_PASSWORD": generate_password()
}

with tempfile.TemporaryDirectory(
    prefix=".wazuh-setup-",
    dir=infra
) as temporary:

    checkout = Path(temporary) / "repository"

    subprocess.run([
        "git", "clone",
        "--depth", "1",
        "--branch", VERSION,
        "https://github.com/wazuh/wazuh-docker.git",
        str(checkout)
    ], check=True)

    single = checkout / "single-node"

    print("[OK] Wazuh repository downloaded")

    shutil.copyfile(
        template,
        single / "docker-compose.yml"
    )

    env_file = single / ".env"

    fd = os.open(
        env_file,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600
    )

    with os.fdopen(fd, "w") as file:
        for name, value in passwords.items():
            file.write(f"{name}={value}\n")

    print("[OK] Local passwords generated")

    users_file = (
        single / "config/wazuh_indexer/internal_users.yml"
    )

    users = users_file.read_text()

    indexer_users = {
        "admin": passwords["WAZUH_ADMIN_PASSWORD"],
        "kibanaserver": passwords["WAZUH_DASHBOARD_PASSWORD"],
        "kibanaro": generate_password(),
        "logstash": generate_password(),
        "readall": generate_password(),
        "snapshotrestore": generate_password()
    }

    for username, password in indexer_users.items():

        hashed = generate_hash(password)

        pattern = (
            rf"(?m)^({re.escape(username)}:\n"
            rf"[ \t]+hash: )[^\n]+"
        )

        users, count = re.subn(
            pattern,
            lambda match: match.group(1) + '"' + hashed + '"',
            users
        )

        if count != 1:
            raise RuntimeError(
                f"Unexpected user configuration: {username}"
            )

        print(f"[OK] Credentials configured: {username}")

    users_file.write_text(users)

    dashboard_file = (
        single / "config/wazuh_dashboard/wazuh.yml"
    )

    dashboard = dashboard_file.read_text()

    dashboard, count = re.subn(
        r"(?m)^(\s*password:\s*)[^\n]+",
        lambda match: (
            match.group(1)
            + json.dumps(passwords["WAZUH_API_PASSWORD"])
        ),
        dashboard
    )

    if count != 1:
        raise RuntimeError(
            "Unexpected dashboard configuration"
        )

    dashboard_file.write_text(dashboard)

    checkout.rename(upstream)

logs = infra / "shared/logs"
logs.mkdir(parents=True, exist_ok=True)

for filename in [
    "minio-audit.jsonl",
    "windows.jsonl",
    "ml-predictions.jsonl"
]:
    (logs / filename).touch(exist_ok=True)

print("[OK] Shared log files initialized")
print("[OK] Local Wazuh configuration prepared")
print("[INFO] Containers have not been started")
