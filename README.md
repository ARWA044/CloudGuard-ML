# CloudGuard ML

Cloud security monitoring and anomaly detection using
Wazuh, MinIO and Machine Learning.

## Project Overview

CloudGuard ML is an academic cybersecurity and cloud
computing project designed to detect abnormal activities
in a cloud object storage environment.

The project combines cloud infrastructure, access control,
security monitoring, data engineering and machine learning.

## Data pipeline and ready-to-use datasets

**You do not need Docker or MinIO to analyze the published datasets.** Choose the `data-pipeline` branch until these changes have been reviewed and merged.

| Person | Use this now | Purpose |
|---|---|---|
| M2 — Data Engineering | [Data pipeline and scripts](data-pipeline/README.md) | Generate real MinIO S3 activity, collect and normalize audit records |
| M3 — Machine Learning | [Pilot features](datasets/real/pilot01/handoff/windows_features.csv) + [separate labels](datasets/real/pilot01/handoff/windows_ground_truth.csv) | Prototype a model with 43 account–five-minute observations |
| M4 — Security monitoring | [778 sanitized audit events](datasets/real/all_sanitized_minio_events.jsonl) | Develop detection rules; Wazuh installation needed only for live SIEM experiments |
| M5 — Evaluation | [Pilot quality report](datasets/real/pilot01/handoff/quality_report.json) + [event labels](datasets/real/pilot01/handoff/ground_truth.csv) | Validate labels, matching and baseline metrics |

All historical experiments are documented in [datasets/real/README.md](datasets/real/README.md); [docs/TEAM-HANDOFF.md](docs/TEAM-HANDOFF.md) gives exact team entry points. Dataset labels describe **scripted scenario intent**, not independently proven compromises. The pilot is too small for reliable final performance claims. Do not train on labels, scenario IDs, episode IDs, the identifier `window_id`, or other future information.

### Reproduce data collection on Windows (optional)

Provision the MinIO/Wazuh infrastructure first using the infrastructure installation documentation. Keep local `.env`, IAM credentials, raw audit events and certificates **out of Git**. In a PowerShell terminal at the project root:

```powershell
python -m pip install -r data-pipeline/requirements.txt
python -m unittest discover -s data-pipeline/tests -v
python data-pipeline/scripts/check_lab_paths.py
.\infrastructure\scripts\cloudguard.ps1 -Mode smoke -RunId my-smoke-01
```

For 10 actual five-minute windows (roughly 50 minutes), use `-Mode collect -RunId pilot-new -Windows 10`. **Never start collection from a second checkout while containers bind-mount the first one.** The pipeline now refuses known mount mismatches before generating activity. A clean deployment still needs end-to-end validation on the contributor's actual Docker host.

### Reproducibility caveat

The historical source `pilot01/request_manifest.csv` (533 rows) is absent from the archive, but [the reconstructed manifest](datasets/real/pilot01/request_manifest_reconstructed.csv) contains **334 request-ID-verified records**. The other 199 source rows did not have request IDs and are not reconstructed. The [offline verifier](data-pipeline/scripts/verify_published_datasets.py) checks the 334-event join and reproduces the 43 window feature/label rows from sanitized data; this does not replace an independent raw-audit verification. The original signed HTTP audit stays private. See [pilot notes](datasets/real/pilot01/README.md).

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
MinIO audit collection, sanitizer, and labeled pilot handoff are implemented in `data-pipeline/`. ML models and end-to-end integration require continued team work.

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
├── datasets/                   # sanitized, ready-to-use datasets
├── machine-learning/
├── wazuh-integration/
└── evaluation-dashboard/
```

Each component is owned by its designated team member. See the handoff links below.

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

Clone the repository or fork it for independent changes.

```bash
git clone https://github.com/ARWA044/CloudGuard-ML.git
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

The MinIO-to-Wazuh audit pipeline and pilot data exports are implemented. ML model training, full evaluation, and clean-clone end-to-end deployment validation remain team tasks.

## References

- https://documentation.wazuh.com/
- https://github.com/wazuh/wazuh-docker
- https://docs.docker.com/
- https://github.com/minio/minio
