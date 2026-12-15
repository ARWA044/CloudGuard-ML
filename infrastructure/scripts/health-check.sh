
#!/usr/bin/env bash
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
INFRA="$ROOT/infrastructure"

WAZUH="$INFRA/wazuh-docker/single-node"
MINIO="$INFRA/minio"

passed=0
warnings=0
failed=0

pass() {
    echo "[PASS] $1"
    passed=$((passed + 1))
}

warn() {
    echo "[WARN] $1"
    warnings=$((warnings + 1))
}

fail() {
    echo "[FAIL] $1"
    failed=$((failed + 1))
}

echo "=================================================="
echo " CLOUDGUARD ML - INFRASTRUCTURE HEALTH CHECK"
echo "=================================================="

echo "Date: $(date -Iseconds)"
echo

if docker info >/dev/null 2>&1; then
    pass "Docker Engine available"
else
    fail "Docker Engine unavailable"
    exit 1
fi

wazuh_compose() {
    (
        cd "$WAZUH" || exit 1
        docker compose "$@"
    )
}

minio_compose() {
    (
        cd "$MINIO" || exit 1
        docker compose \
            --env-file images.env \
            --env-file .env "$@"
    )
}

check_container() {
    local component="$1"
    local compose_command="$2"
    local service="$3"

    local id
    local state

    id="$("$compose_command" ps -a -q "$service" 2>/dev/null)"

    if [[ -z "$id" ]]; then
        fail "$component container not found"
        return
    fi

    state="$(docker inspect \
        --format '{{.State.Status}}' "$id" 2>/dev/null)"

    if [[ "$state" == "running" ]]; then
        pass "$component container running"
    else
        fail "$component container state: $state"
    fi
}

echo
echo "--- Container Status ---"

check_container "Wazuh Manager" wazuh_compose wazuh.manager
check_container "Wazuh Indexer" wazuh_compose wazuh.indexer
check_container "Wazuh Dashboard" wazuh_compose wazuh.dashboard
check_container "MinIO" minio_compose minio

echo
echo "--- Service Availability ---"

api_code="$(curl -k -s \
    --connect-timeout 5 \
    --max-time 15 \
    -o /dev/null \
    -w '%{http_code}' \
    https://127.0.0.1:55000/ || true)"

if [[ "$api_code" == "401" ]]; then
    pass "Wazuh Manager API reachable (HTTP 401)"
else
    fail "Wazuh Manager API returned HTTP $api_code"
fi

cluster_json="$(wazuh_compose exec -T wazuh.manager sh -c '
    curl -fsS \
        --connect-timeout 5 \
        --max-time 15 \
        --cacert /etc/ssl/root-ca.pem \
        -u "$INDEXER_USERNAME:$INDEXER_PASSWORD" \
        "https://wazuh.indexer:9200/_cluster/health"
' 2>/dev/null)"

cluster_status="$(printf '%s' "$cluster_json" |
    python3 -c '
import json
import sys

try:
    print(json.load(sys.stdin)["status"])
except Exception:
    print("unavailable")
' 2>/dev/null)"

case "$cluster_status" in
    green)
        pass "Indexer cluster GREEN - TLS verified"
        ;;
    yellow)
        warn "Indexer cluster YELLOW - replicas unassigned"
        ;;
    red)
        fail "Indexer cluster RED"
        ;;
    *)
        fail "Indexer health verification failed"
        ;;
esac

dashboard_code="$(curl -k -s \
    --connect-timeout 5 \
    --max-time 15 \
    -o /dev/null \
    -w '%{http_code}' \
    https://127.0.0.1:8443/app/login || true)"

case "$dashboard_code" in
    200|302)
        pass "Wazuh Dashboard reachable (HTTP $dashboard_code)"
        ;;
    *)
        fail "Wazuh Dashboard returned HTTP $dashboard_code"
        ;;
esac

minio_code="$(curl -s \
    --connect-timeout 5 \
    --max-time 15 \
    -o /dev/null \
    -w '%{http_code}' \
    http://127.0.0.1:9000/minio/health/ready || true)"

if [[ "$minio_code" == "200" ]]; then
    pass "MinIO readiness check (HTTP 200)"
else
    fail "MinIO readiness returned HTTP $minio_code"
fi

echo
echo "--- Integration Storage ---"

manager_id="$(wazuh_compose ps -q wazuh.manager 2>/dev/null)"

if [[ -n "$manager_id" ]]; then

    mount="$(docker inspect "$manager_id" \
        --format '{{range .Mounts}}{{if eq .Destination "/var/log/cloudguard"}}{{.RW}}{{end}}{{end}}' \
        2>/dev/null)"

    if [[ "$mount" == "false" ]]; then
        pass "Shared logs mounted read-only"
    else
        fail "Shared log mount missing or writable"
    fi

else
    fail "Unable to verify shared log mount"
fi

if wazuh_compose exec -T wazuh.manager sh -c '
    test -r /var/log/cloudguard/minio-audit.jsonl &&
    test -r /var/log/cloudguard/windows.jsonl &&
    test -r /var/log/cloudguard/ml-predictions.jsonl
' >/dev/null 2>&1; then
    pass "All shared JSONL files readable"
else
    fail "Shared JSONL files missing or unreadable"
fi

echo
echo "=================================================="
echo " HEALTH CHECK SUMMARY"
echo "=================================================="

echo "Passed:   $passed"
echo "Warnings: $warnings"
echo "Failed:   $failed"

if [[ "$failed" -gt 0 ]]; then
    echo "Overall status: UNHEALTHY"
    exit 1
elif [[ "$warnings" -gt 0 ]]; then
    echo "Overall status: DEGRADED"
    exit 0
else
    echo "Overall status: HEALTHY"
    exit 0
fi
