# Installation and Operations Guide

## Prerequisites

- Linux or Windows with WSL2; Docker Engine or Docker Desktop with Compose V2.
- Git, Python 3, Bash and curl; internet access to download images.
- Plan for at least the documented Wazuh single-node requirements (4 CPU cores, 8 GB RAM and 50 GB storage), plus resources for MinIO and the host operating system.
- The Docker host must have `vm.max_map_count` set to at least 262144.

On native Linux:

```bash
sudo sysctl -w vm.max_map_count=262144
```

On Docker Desktop with WSL2, if needed, from PowerShell:

```powershell
wsl -d docker-desktop -u root sysctl -w vm.max_map_count=262144
```

Verify the setting on the Docker host after restarting it. Stop unrelated workloads if needed. Running below the documented Wazuh requirements is experimental, not the recommended setup.

## Fresh installation

Fork the main repository and clone your fork. Before using a fork, sync it with the approved upstream version. Run commands from the repository root.

```bash
bash infrastructure/scripts/setup.sh --check
bash infrastructure/scripts/setup.sh
```

The second command is for a new installation only. It prepares the Wazuh configuration, generates credentials and TLS certificates, starts Wazuh, synchronizes Indexer users, applies RBAC, checks authentication, starts MinIO, initializes buckets and IAM, runs authorization tests and executes the infrastructure health checks.

The installer refuses to overwrite an existing local installation. A full clean-machine test is still required; syntax and configuration checks alone do not establish reproducibility. If installation fails partway through, preserve the logs and consult the troubleshooting guide rather than deleting volumes or retrying blindly.

## Local access

| Service | Endpoint |
|---|---|
| Wazuh Dashboard | https://localhost:8443 |
| Wazuh Indexer | https://localhost:9200 |
| Wazuh Manager API | https://localhost:55000 |
| MinIO S3 API | http://localhost:9000 |
| MinIO Console | http://localhost:9001 |

These addresses are local to the machine hosting the services. Use a trusted local CA for TLS where supported. Do not expose these ports to the internet.

Generated credentials are stored in:

- `infrastructure/wazuh-docker/single-node/.env`
- `infrastructure/minio/.env`
- `infrastructure/minio/.iam-credentials.json`

Never commit or share these files publicly.

## Start and stop existing services

From the repository root:

```bash
(cd infrastructure/wazuh-docker/single-node && docker compose start)
(cd infrastructure/minio && docker compose --env-file images.env --env-file .env start)
```

To stop without deleting data:

```bash
(cd infrastructure/minio && docker compose --env-file images.env --env-file .env stop)
(cd infrastructure/wazuh-docker/single-node && docker compose stop)
```

To restart, run the stop and start commands above. Allow Wazuh to initialize before testing its interfaces. Use `docker compose up -d` with the relevant environment files if containers no longer exist and the local configuration is intact. See troubleshooting for invalid bind mounts.

Named volumes preserve persistent data when containers are stopped or recreated. Do not use `docker compose down -v` for routine operations.

## Health checks

```bash
bash infrastructure/scripts/health-check.sh
echo "Exit code: $?"
```

`HEALTHY` indicates that all eleven checks passed. `DEGRADED` indicates warnings without failed checks (exit 0). `UNHEALTHY` indicates at least one failed check (exit 1). This is an on-demand script, not a continuous monitoring service. Manager and Dashboard reachability checks do not validate TLS trust; the Indexer cluster check uses the local CA.

## MinIO object backup and restoration

With MinIO running and no concurrent writes to the test buckets, run from the repository root:

```bash
python3 infrastructure/backup/minio_backup.py --backup-only
```

The script prints the backup directory under `~/cloudguard-backups/`. To verify a backup by restoring it to separate private test buckets:

```bash
python3 infrastructure/backup/minio_backup.py --restore "$HOME/cloudguard-backups/REPLACE_WITH_BACKUP_DIRECTORY_NAME"
```

Alternatively, run without arguments to perform both operations. Restoration generates new `restore-*` buckets and checks SHA-256 fingerprints after downloading the restored objects. Original buckets remain intact. Test buckets are retained; remove only verified temporary buckets if no longer needed.

This is a backup of current object contents, not a complete backup of object version history, metadata or IAM. Keep backup directories private and outside Git. A second physical storage location is needed to protect against loss of the host disk.

## Wazuh configuration preservation

Keep the local deployment configuration, credentials, TLS certificates and custom rules securely backed up outside the repository. Never include them in a public archive. An automated backup of active Wazuh security settings or Indexer snapshots and a full Wazuh recovery drill were not implemented in this delivery.
