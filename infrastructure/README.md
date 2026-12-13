
# Infrastructure and Cloud Engineering

This component provides the infrastructure required
by the CloudGuard ML project.

## Objectives

- Deploy a local Wazuh SIEM.
- Simulate cloud object storage using MinIO.
- Implement IAM and least-privilege access.
- Prepare shared log directories.
- Provide restricted access to Wazuh data.
- Automate infrastructure deployment.
- Ensure reproducibility across team environments.

## Components

| Component | Purpose |
|---|---|
| Wazuh Manager | Security event processing |
| Wazuh Indexer | Event storage and search |
| Wazuh Dashboard | Security monitoring interface |
| MinIO | S3-compatible object storage |
| Docker Compose | Infrastructure orchestration |
| Python and Bash | Infrastructure automation |

## Documentation

- [Installation Guide](docs/installation.md)
- [Architecture](docs/architecture.md)
- [Security Configuration](docs/security.md)
- [Team Integration](docs/integration.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Validation](docs/validation.md)

## Current Status

The infrastructure is operational on the initial
development environment.

IAM and Wazuh RBAC controls have been tested.

The automated installer has passed configuration checks.
A complete clean installation test is still required.

Cloud log collection and ML integration are developed
by the corresponding team members.
