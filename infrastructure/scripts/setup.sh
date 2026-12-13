
#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
INFRA="$ROOT/infrastructure"
WAZUH="$INFRA/wazuh-docker/single-node"
MINIO="$INFRA/minio"

cd "$ROOT"

echo "=========================================="
echo " CLOUDGUARD ML - INFRASTRUCTURE SETUP"
echo "=========================================="

for tool in docker git python3 curl; do
    command -v "$tool" >/dev/null || {
        echo "[ERROR] Missing dependency: $tool"
        exit 1
    }
    echo "[OK] $tool available"
done

docker compose version >/dev/null

required_files=(
    "$INFRA/wazuh-setup/prepare-local.py"
    "$MINIO/docker-compose.yml"
    "$MINIO/images.env"
    "$MINIO/scripts/mc_cloudguard.py"
    "$MINIO/scripts/seed-data.sh"
    "$MINIO/scripts/init-iam.py"
    "$MINIO/tests/test_iam.py"
    "$MINIO/policies/employee.json"
    "$MINIO/policies/finance.json"
    "$MINIO/policies/readonly-all.json"
    "$INFRA/wazuh-setup/setup-rbac.py"
)
python3 "$INFRA/wazuh-setup/prepare-local.py" --check
python3 "$INFRA/wazuh-setup/setup-rbac.py" --check

for file in "${required_files[@]}"; do
    if [[ ! -f "$file" ]]; then
        echo "[ERROR] Missing file: $file"
        exit 1
    fi
done


if [[ "${1:-}" == "--check" ]]; then
    echo "[OK] Required project files available"
    echo "[OK] Setup checks completed"
    echo "[INFO] No services started or modified"
    exit 0
fi

if [[ -e "$INFRA/wazuh-docker" ||
      -e "$MINIO/.env" ||
      -e "$MINIO/.iam-credentials.json" ]]; then
    echo "[ERROR] Existing installation detected"
    echo "[INFO] Existing configuration preserved"
    exit 1
fi

docker info >/dev/null

for project in cloudguard-wazuh cloudguard-storage; do
    if [[ -n "$(docker volume ls -q \
        --filter "label=com.docker.compose.project=$project")" ||
          -n "$(docker ps -aq \
        --filter "label=com.docker.compose.project=$project")" ]]; then
        echo "[ERROR] Existing Docker project: $project"
        exit 1
    fi
done

wait_http() {
    local url="$1"
    local expected="$2"
    local code

    for ((attempt=1; attempt<=90; attempt++)); do
        code="$(curl -k -s \
            --connect-timeout 3 --max-time 5 \
            -o /dev/null -w '%{http_code}' \
            "$url" || true)"

        if [[ "$code" == "$expected" ]]; then
            echo "[OK] Service available: $url"
            return 0
        fi

        sleep 5
    done

    echo "[ERROR] Service unavailable: $url"
    return 1
}

echo
echo "[1/6] Preparing Wazuh"

python3 "$INFRA/wazuh-setup/prepare-local.py"

printf '\nCOMPOSE_PROJECT_NAME=cloudguard-wazuh\n' \
    >> "$WAZUH/.env"

cd "$WAZUH"

echo "[2/6] Generating TLS certificates"

docker compose -f generate-indexer-certs.yml \
    run --rm generator

echo "[3/6] Starting Wazuh"

docker compose config --quiet
docker compose pull
docker compose up -d

wait_http "https://127.0.0.1:9200/" "401"
echo "[INFO] Configuring Wazuh RBAC"

python3 "$INFRA/wazuh-setup/setup-rbac.py"
docker compose exec -T wazuh.indexer bash -c '
export JAVA_HOME=/usr/share/wazuh-indexer/jdk
BASE=/usr/share/wazuh-indexer
CONFIG=$BASE/config

bash "$BASE/plugins/opensearch-security/tools/securityadmin.sh" \
    -f "$CONFIG/opensearch-security/internal_users.yml" \
    -t internalusers \
    -nhnv \
    -cacert "$CONFIG/certs/root-ca.pem" \
    -cert "$CONFIG/certs/admin.pem" \
    -key "$CONFIG/certs/admin-key.pem" \
    -p 9200 \
    -icl
'

wait_http "https://127.0.0.1:55000/" "401"

docker compose ps -a

echo "[4/6] Preparing and starting MinIO"

cd "$MINIO"

python3 - <<'PY'
import os
import secrets
from pathlib import Path

fd = os.open(
    ".env",
    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
    0o600
)

with os.fdopen(fd, "w") as f:
    f.write("MINIO_ROOT_USER=cloudguard-admin\n")
    f.write(
        "MINIO_ROOT_PASSWORD=Aa9!"
        + secrets.token_hex(20)
        + "\n"
    )
PY

docker compose --env-file images.env \
    --env-file .env config --quiet

docker compose --env-file images.env \
    --env-file .env pull

docker compose --env-file images.env \
    --env-file .env up -d

wait_http "http://127.0.0.1:9000/minio/health/live" "200"

CLIENT_IMAGE="$(sed -n 's/^MINIO_CLIENT_IMAGE=//p' images.env)"

docker pull "$CLIENT_IMAGE"

echo "[5/6] Initializing MinIO storage and IAM"

for bucket in public finance confidentiel; do

    python3 scripts/mc_cloudguard.py mb \
        --ignore-existing "cloudguard/$bucket"

    python3 scripts/mc_cloudguard.py anonymous set \
        none "cloudguard/$bucket"

done

bash scripts/seed-data.sh

python3 scripts/mc_cloudguard.py admin policy create \
    cloudguard employee-policy /policies/employee.json

python3 scripts/mc_cloudguard.py admin policy create \
    cloudguard finance-policy /policies/finance.json

python3 scripts/mc_cloudguard.py admin policy create \
    cloudguard readonly-all-policy /policies/readonly-all.json

python3 scripts/init-iam.py

echo "[6/6] Running IAM security tests"

python3 tests/test_iam.py

echo
echo "=========================================="
echo " CLOUDGUARD - BASE DEPLOYMENT COMPLETED"
echo "=========================================="
echo "Wazuh Dashboard: https://localhost:8443"
echo "MinIO Console:   http://localhost:9001"
echo "MinIO API:       http://localhost:9000"
echo
echo "Credentials are stored in local .env files"
echo "Do not publish these files"

