# Troubleshooting

## Docker Engine unavailable

Start Docker Desktop or the Docker Engine and run `docker info`. Verify `docker compose version`, free disk space and the host kernel setting `vm.max_map_count`.

## Wazuh Dashboard not ready or HTTP 000

From `infrastructure/wazuh-docker/single-node`:

```bash
docker compose ps -a
docker compose logs --tail=50 wazuh.indexer
docker compose logs --tail=50 wazuh.dashboard
```

HTTP 000 means that no HTTP response was received. Verify the published ports and container state. A running container may still be initializing. Check the Indexer before the Dashboard.

## WSL2 bind mount failure after restarting Docker Desktop

A file-versus-directory mount error was observed when restarting the existing Indexer container. First confirm that the host configuration is actually a file:

```bash
ls -ld config/wazuh_indexer/wazuh.indexer.yml
file config/wazuh_indexer/wazuh.indexer.yml
```

If the file is missing or is a directory, stop and investigate. If it is a valid file and the error is caused by an invalid existing mount, recreate the Indexer without deleting its named volumes:

```bash
docker compose up -d --no-deps --force-recreate wazuh.indexer
curl -k -sS --max-time 15 -o /dev/null -w 'HTTP %{http_code}\n' https://127.0.0.1:9200/
```

HTTP 401 is the expected unauthenticated response once the Indexer is ready. The `-k` option here is only for a local reachability diagnostic, not a TLS trust check. When ready, recreate the Dashboard if necessary:

```bash
docker compose up -d --no-deps --force-recreate wazuh.dashboard
```

This procedure restored service in the development environment. It is not a general repair for every Indexer failure. Never remove volumes as a first troubleshooting step.

## Authentication and authorization

HTTP 401 usually indicates missing or invalid credentials for a protected endpoint; it is expected in some unauthenticated reachability checks. HTTP 403 indicates that the requested action is forbidden. Inspect roles, index patterns and credentials. Do not reset all security configuration merely to solve an access error; it can remove the custom reader account and roles.

## TLS certificate permissions

Generated private keys may be owned by root. Use restricted administrative access if necessary. Do not make private keys world-readable. Use the local CA and matching hostname for TLS validation.

## MinIO signature mismatch

Verify that client and server credentials agree and that reserved characters are handled correctly in any URL-based client configuration. Never print or publish the credentials while diagnosing the error.

## IAM test classification

A denied request counts as a pass only when authorization denial is expected and actually observed. Authentication failures and network errors are not valid proof of an access policy working.

## Resource monitoring

```bash
docker stats --no-stream
free -h
```

Stop unrelated workloads where appropriate. A stopped container is not automatically evidence of insufficient RAM; inspect its state and error message first.

## Health checks and recovery

From the repository root:

```bash
bash infrastructure/scripts/health-check.sh
```

Inspect failed lines, correct the affected service, and rerun the script. Do not assume that a successful HTTP reachability check proves every feature works. The health script is an on-demand diagnostic, not automatic remediation.
