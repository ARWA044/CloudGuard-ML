# Team Integration Guide

## Service endpoints

| Service | Local endpoint |
|---|---|
| MinIO S3 API | http://localhost:9000 |
| MinIO Console | http://localhost:9001 |
| Wazuh Dashboard | https://localhost:8443 |
| Wazuh Indexer | https://localhost:9200 |
| Wazuh Manager API | https://localhost:55000 |

Endpoints refer to the member's own deployment. They are not remote endpoints to the M1 machine. Use a synced fork and the installation guide. Keep credentials local, or transfer the minimum required credentials through a private channel if using a shared demonstration environment.

## M2 — Data Engineering

The infrastructure provides three private buckets (`public`, `finance`, `confidentiel`), test identities, fictional objects and the restricted `cloudguard-reader` Indexer account.

Local IAM credentials are generated in `infrastructure/minio/.iam-credentials.json`. The Indexer reader password is stored in the local Wazuh `.env`. Use test identities rather than administrator credentials for scenario activity. The reader is intended for `wazuh-alerts-*` and `wazuh-archives-*` when the indices exist.

Write normalized JSONL events to `infrastructure/shared/logs/minio-audit.jsonl`. Implement the audit receiver or a documented simulated replay and the extraction script. Validate authorized MinIO reads and Wazuh extraction with M4. Do not assume archive indexing is already enabled.

Verify Indexer TLS using the local CA and a hostname matching the certificate, for example `wazuh.indexer` within the relevant Docker network. Do not permanently disable TLS validation or expose the Indexer externally.

## M3 — Machine Learning

Use the dataset and separate ground truth supplied by M2. Agree with M4 on the common aggregation and event contract. The decision unit is a user account and a fixed five-minute UTC window. Retain a stable `window_id` and do not use labels as predictive variables. Do not depend on administrator credentials.

## M4 — SOC and Wazuh Integration

The host directory `infrastructure/shared/logs/` is mounted read-only inside Wazuh Manager at `/var/log/cloudguard/`. The prepared files are:

- `minio-audit.jsonl`
- `windows.jsonl`
- `ml-predictions.jsonl`

Configure Wazuh JSON localfile collection, the appropriate rules and decoders, JSON archives and Filebeat archive indexing so M2 can extract normal as well as suspicious events. Write events to the host directory rather than the read-only container mount. Validate an identifiable test event in Wazuh and coordinate extraction with M2. Do not reload all OpenSearch users or security roles without preserving the restricted account and custom RBAC settings.

## M5 — Evaluation and Dashboard

Use the outputs supplied by M2, M3 and M4. Compare the baseline and enriched detections on the same test windows. Keep the official model threshold fixed and preserve alert traceability. Use restricted Indexer credentials if direct access is required.

## Integration contract

| Artifact | Producer | Consumer |
|---|---|---|
| `minio-audit.jsonl` | M2 | M4 |
| `windows.jsonl` | M3/M4 | M4 |
| `ml-predictions.jsonl` | M4 with M3 | Wazuh Manager |

The project specification defines minimum fields for normalized events (`event_id`, `timestamp`, `user`, `operation`, `bucket`, `object`, `bytes_transferred`, `status`, `source_ip`) and prediction records (`event_type`, `timestamp`, `window_id`, `model_version`, `risk_score`, `prediction`, `threshold`). Confirm the precise schema and conventions collectively. Keep ground truth separate from detection inputs.

## Collaboration

Keep each contribution on a dedicated branch or fork and open a pull request against upstream `main`. Review changes and check the DevSecOps results before merging. Changes to the workflow, scanner, baseline or security gate require careful maintainer review. Never publish generated credentials, keys, backup data or raw private logs.

## Current status

Infrastructure endpoints, local IAM setup, shared paths and RBAC alert access are prepared. A real cross-member test of the complete log ingestion and extraction path remains required before model training. The clean-machine installation also remains to be validated.
