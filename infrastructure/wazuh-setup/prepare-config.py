
import subprocess
from pathlib import Path

infra = Path(__file__).resolve().parents[1]
upstream = infra / "wazuh-docker"
output = infra / "wazuh-setup"

version = "v4.14.11"

compose = subprocess.check_output(
    [
        "git", "-C", str(upstream),
        "show",
        f"{version}:single-node/docker-compose.yml"
    ],
    text=True
)

replacements = [
    ('restart: always', 'restart: "no"', 3),

    ('"1514:1514"', '"127.0.0.1:1514:1514"', 1),
    ('"1515:1515"', '"127.0.0.1:1515:1515"', 1),
    ('"514:514/udp"', '"127.0.0.1:514:514/udp"', 1),
    ('"55000:55000"', '"127.0.0.1:55000:55000"', 1),
    ('"9200:9200"', '"127.0.0.1:9200:9200"', 1),
    ('- 443:5601', '- "127.0.0.1:8443:5601"', 1),

    (
        "INDEXER_PASSWORD=SecretPassword",
        "INDEXER_PASSWORD=${WAZUH_ADMIN_PASSWORD:?Set admin password}",
        2
    ),
    (
        "DASHBOARD_PASSWORD=kibanaserver",
        "DASHBOARD_PASSWORD=${WAZUH_DASHBOARD_PASSWORD:?Set dashboard password}",
        1
    ),
    (
        "API_PASSWORD=MyS3cr37P450r.*-",
        "API_PASSWORD=${WAZUH_API_PASSWORD:?Set API password}",
        2
    ),
    (
        "      - wazuh_logs:/var/ossec/logs",
        "      - wazuh_logs:/var/ossec/logs\n"
        "      - ../../shared/logs:/var/log/cloudguard:ro",
        1
    )
]

for old, new, expected_count in replacements:
    if compose.count(old) != expected_count:
        raise SystemExit(
            "Unexpected upstream configuration. "
            "Check the Wazuh version."
        )

    compose = compose.replace(old, new)

(output / "docker-compose.template.yml").write_text(compose)

(output / ".env.example").write_text(
    "WAZUH_ADMIN_PASSWORD=\n"
    "WAZUH_DASHBOARD_PASSWORD=\n"
    "WAZUH_API_PASSWORD=\n"
    "WAZUH_READER_PASSWORD=\n"
)

print("[OK] Wazuh Compose template generated")
print("[OK] Environment template generated")
print("[OK] Local Wazuh installation unchanged")
