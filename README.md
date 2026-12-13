
# CloudGuard ML

Cloud security monitoring and anomaly detection using
Wazuh, MinIO and Machine Learning.

## Project Overview

CloudGuard ML is an academic cybersecurity and cloud
computing project designed to detect abnormal activities
in a cloud object storage environment.

The project combines cloud infrastructure, access control,
security monitoring, data engineering and machine learning.

## Architecture

```mermaid
flowchart TD
    U[Cloud Users] --> M[MinIO Object Storage]
    IAM[IAM Policies] --> M
    M --> C[Audit Log Collector]
    C --> L[Shared JSONL Logs]
    L --> W[Wazuh Manager]
    W --> I[Wazuh Indexer]
    I --> D[Wazuh Dashboard]
    I --> P[Python Data Pipeline]
    P --> ML[Machine Learning Models]
    ML --> S[Security Integration]
    S --> L
    ML --> E[Streamlit Evaluation Dashboard]
```

The diagram represents the target architecture.
Cloud log collection and ML integration are under development.

## Technology Stack

| Technology | Purpose |
|---|---|
| Docker Compose | Infrastructure deployment |
| Wazuh 4.14.11 | Security monitoring and SIEM |
| OpenSearch | Security event indexing |
| MinIO | S3-compatible object storage |
| Python | Automation and data processing |
| Scikit-learn | Machine learning |
| Streamlit | Evaluation and visualization |
| GitHub | Collaboration and version control |

## Team Responsibilities

| Member | Responsibility |
|---|---|
| M1 | Infrastructure and Cloud Engineering |
| M2 | Data Engineering and Log Collection |
| M3 | Machine Learning |
| M4 | Wazuh Integration and Detection |
| M5 | Evaluation and Streamlit Dashboard |

## Repository Structure

```text
CloudGuard-ML/
├── infrastructure/
│   ├── wazuh-setup/
│   ├── minio/
│   ├── shared/
│   ├── scripts/
│   ├── tests/
│   └── docs/
├── data-pipeline/
├── machine-learning/
├── wazuh-integration/
└── evaluation-dashboard/
```

Additional component directories will be added by
the corresponding team members.

## Infrastructure

The infrastructure includes:

- Wazuh Single Node deployment.
- MinIO object storage.
- Three private storage buckets.
- Five IAM test identities.
- Custom access control policies.
- Local TLS certificates.
- Environment-based credential management.
- Restricted network exposure.
- Persistent Docker volumes.
- Shared JSONL log directory.
- Dedicated Wazuh reader account.
- Automated IAM and RBAC validation.

## Prerequisites

- Linux or Windows with WSL2.
- Docker Engine or Docker Desktop.
- Docker Compose V2.
- Git.
- Python 3.
- Bash and curl.
- Internet access for downloading Docker images.

Wazuh requires at least 4 CPU cores, 8 GB of RAM
available to the Docker host and 50 GB of storage.

The Linux kernel parameter vm.max_map_count must
be at least 262144.

## Installation

Fork this repository and clone your own fork.

```bash
git clone <YOUR_FORK_URL>
cd CloudGuard-ML
```

Check the project configuration:

```bash
bash infrastructure/scripts/setup.sh --check
```

For a fresh installation only:

```bash
bash infrastructure/scripts/setup.sh
```

The installation script generates local credentials
and TLS certificates and initializes the infrastructure.

The complete fresh installation procedure is currently
pending end-to-end validation on a separate environment.

Do not run the installer over an existing deployment.

## Service Endpoints

| Service | Endpoint |
|---|---|
| Wazuh Dashboard | https://localhost:8443 |
| Wazuh Indexer | https://localhost:9200 |
| Wazuh Manager API | https://localhost:55000 |
| MinIO Console | http://localhost:9001 |
| MinIO S3 API | http://localhost:9000 |

All published ports are restricted to localhost.

## Security

Credentials are generated and stored locally.
Do not commit environment files, private keys,
generated authentication configurations or IAM credentials.

The infrastructure uses dedicated accounts,
least-privilege policies and restricted network access.

MinIO currently uses HTTP within the local laboratory.
Remote access requires additional security configuration.

## Validation

The following tests have been performed on the
initial development environment:

- Wazuh deployment and Dashboard access.
- Rotation of the three main Wazuh credentials.
- MinIO bucket creation.
- IAM permission tests.
- Wazuh RBAC validation with TLS verification.
- Installation script configuration checks.

A clean installation test is still required.

## Collaboration

Each team member must:

1. Fork the repository.
2. Create a dedicated feature branch.
3. Implement their assigned component.
4. Document their work.
5. Submit a pull request to the main repository.

Never include credentials or private keys in commits.

## Project Status

Infrastructure components are operational on the
initial development environment.

Cloud log ingestion, machine learning integration,
CI/CD security scanning, backup and recovery testing
remain under development.

## References

- https://documentation.wazuh.com/
- https://github.com/wazuh/wazuh-docker
- https://docs.docker.com/
- https://github.com/minio/minio
