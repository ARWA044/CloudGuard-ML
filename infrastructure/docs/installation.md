
# Installation Guide

## Prerequisites

- Linux or Windows with WSL2.
- Docker Engine or Docker Desktop.
- Docker Compose V2.
- Git, Python 3, Bash and curl.
- Internet connection for downloading images.

The official Wazuh Docker single-node requirements
include 4 CPU cores, 8 GB of RAM and 50 GB of storage.

The Docker host must have vm.max_map_count
set to at least 262144.

## Linux Kernel Configuration

On a native Linux Docker host:

    sudo sysctl -w vm.max_map_count=262144

On Docker Desktop with WSL2, from PowerShell:

    wsl -d docker-desktop -u root sysctl -w vm.max_map_count=262144

Verify this parameter after restarting the environment.

## Installation

Fork the CloudGuard ML repository and clone your fork.

From the repository root:

    bash infrastructure/scripts/setup.sh --check

For a new installation only:

    bash infrastructure/scripts/setup.sh

The installer is designed to:

1. Download Wazuh 4.14.11.
2. Generate local credentials.
3. Generate TLS certificates.
4. Start Wazuh and configure RBAC.
5. Deploy MinIO.
6. Initialize buckets and IAM policies.
7. Generate fictional test data.
8. Execute security tests.

The complete fresh installation procedure remains
pending end-to-end validation.

Do not execute the installer over an existing installation.

## Local Credentials

Wazuh credentials:

    infrastructure/wazuh-docker/single-node/.env

MinIO administrator credentials:

    infrastructure/minio/.env

MinIO IAM test credentials:

    infrastructure/minio/.iam-credentials.json

Never commit or share these files publicly.

## Starting and Stopping Wazuh

From the repository root:

    cd infrastructure/wazuh-docker/single-node
    docker compose start
    docker compose stop
    docker compose ps -a

## Starting and Stopping MinIO

From the repository root:

    cd infrastructure/minio
    docker compose --env-file images.env --env-file .env start
    docker compose --env-file images.env --env-file .env stop

## Data Persistence

Docker named volumes preserve application data
when containers are stopped or recreated.

Do not use docker compose down -v unless permanent
deletion of laboratory data is intended.

## Resource-Constrained Environments

The initial development environment uses a Windows
computer with 8 GB of physical RAM.

Running Wazuh below its official memory requirements
is experimental and is not the recommended configuration
for other team members.

