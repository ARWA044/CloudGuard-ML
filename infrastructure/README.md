# Infrastructure and Cloud Engineering

The infrastructure component provides a local, isolated laboratory for CloudGuard ML, a project combining S3-compatible object storage, Wazuh security monitoring and machine learning.

## Components

| Component | Purpose |
|---|---|
| Wazuh Manager 4.14.11 | Security event processing |
| Wazuh Indexer 4.14.11 | Event storage and search |
| Wazuh Dashboard 4.14.11 | Security monitoring interface |
| MinIO | S3-compatible object storage |
| Docker Compose | Service orchestration and persistent volumes |
| Python and Bash | Deployment, authorization tests, health checks and object backup |
| GitHub Actions, Gitleaks, Trivy | Configuration validation, secret and vulnerability scanning |

MinIO and its client are pinned by digest in `minio/images.env`. Wazuh images use a fixed version tag. Published service ports are restricted to loopback for the local laboratory.

## Quick start

From the repository root, verify prerequisites and configuration:

```bash
bash infrastructure/scripts/setup.sh --check
```

On a fresh environment only, after checking the prerequisites in the installation guide:

```bash
bash infrastructure/scripts/setup.sh
```

For an existing running installation:

```bash
bash infrastructure/scripts/health-check.sh
```

Do not run the installer over an existing installation. Credentials and generated logs are local and must never be committed.

## Documentation

- [Installation and operations](docs/installation.md)
- [Architecture](docs/architecture.md)
- [Security configuration](docs/security.md)
- [Team integration](docs/integration.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Validation results](docs/validation.md)

## Delivery status

The initial development environment has passed Wazuh RBAC validation, infrastructure health checks, a controlled MinIO outage and recovery test, and a three-bucket object backup and restoration test. The DevSecOps workflow has successfully executed its three jobs and a baseline-based critical vulnerability gate.

The revised automated installer still requires an end-to-end test on a clean machine. Collection, indexing of normal audit events and machine learning integration require coordination with the other project members. Full Wazuh disaster recovery is outside the implemented scope.
