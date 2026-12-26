# CloudGuard-ML V1

CloudGuard-ML is an academic project that detects unusual access to objects in Amazon S3. The team uses AWS audit events to compare Wazuh alerts with machine learning predictions. The lab uses synthetic documents.

## AWS pilot

The pilot runs in **eu-west-1 (Ireland)**. It includes five private S3 buckets for documents, a multi-Region CloudTrail trail, separate storage for security data, and one private EC2 instance for the security operations center (SOC). Terraform manages the infrastructure using a separate S3 backend.

The hosting environment is provisioned. The diagram shows the target application flow. Dashed arrows indicate integrations that still need application code or end-to-end verification.

```mermaid
flowchart TD
    Scheduler[EventBridge Scheduler] -.-> Activity[Activity Lambda]
    Activity -.-> Docs[Private S3 document buckets]
    Docs --> Trail[CloudTrail]
    Trail --> Raw[S3 raw logs]
    Raw -.-> Processor[Processing Lambda]
    Processor -.-> Clean[S3 processed logs]
    Clean -.-> Athena[Athena]
    Activity -.-> CW[CloudWatch Logs]
    Processor -.-> CW
    Raw -.-> W[Wazuh on private EC2]
    W -.-> Index[Wazuh Indexer]
    Index -.-> P[Python feature extraction]
    P -.-> ML[ML models]
    ML -.->|Predictions| W
    ML -.-> Artifacts[S3 models and metrics]
    Artifacts -.-> Dashboard[Streamlit evaluation]
    Truth[S3 independent labels] -.-> Dashboard
```

The ML pipeline must extract training events from the Wazuh Indexer, including ordinary activity and alerts. Athena supports separate analysis. Keep ground-truth labels separate from input features.

## Team Responsibilities

| Member | Responsibility |
|---|---|
| M1 | Infrastructure and Cloud Engineering |
| M2 | Data Engineering and Log Collection |
| M3 | Machine Learning |
| M4 | Wazuh Integration and Detection |
| M5 | Evaluation and Streamlit Dashboard |

## Getting started

1. Request individual AWS access for your task and enable MFA. Never share passwords, access keys, session tokens or MFA codes.
2. Read the [infrastructure handoff](infrastructure/README.md) for resources, integration contracts and deployment checks.
3. Use synthetic data only. Keep secrets, state files, saved plans and raw logs out of Git.

The earlier MinIO environment remains available for reference. Its local setup scripts and localhost endpoints belong to the original lab. The AWS pilot does not require every contributor to run that stack.

## Validation

The [infrastructure workflow](.github/workflows/cloudguard-infra-v2.yml) runs Terraform checks without AWS credentials. The [DevSecOps workflow](.github/workflows/devsecops.yml) checks configurations, secrets and container security. See [Actions](https://github.com/elmaataoui-ihssane/CloudGuard-ML/actions) for current results. Passing infrastructure checks alone does not verify the application pipeline.

## Collaboration

Use a fork and a dedicated feature branch. Document the component, its permissions and the checks performed, then open a pull request against main.
