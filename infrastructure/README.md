# CloudGuard-ML V2 | AWS infrastructure

[Project overview](../README.md) · [Deployment guide](terraform/INFRA-V2.md) · [Terraform modules](terraform/modules/)

## What the infrastructure team provides

| Area | AWS pilot |
|---|---|
| Network | VPC 10.42.0.0/16, private SOC subnet 10.42.20.0/24, SSM interface endpoints and an S3 gateway endpoint |
| Compute | One private Ubuntu EC2 pilot, encrypted 80 GiB gp3 volume, IMDSv2, no public IP or inbound SSH |
| Storage | Private, encrypted and versioned S3 buckets with public access blocked |
| Audit | CloudTrail management and global service events plus S3 object events scoped to the five document buckets |
| Analytics | Athena workgroup `cloudguard-dev-v2`, Glue database `cloudguard_dev_v2` and two Lambda log groups |
| Automation | Terraform, separate S3 state with locking, GitHub Actions validation |

## Handoff to the team

Use the bucket names supplied by the infrastructure owner. Each label below identifies a separate bucket.

| Label | Purpose |
|---|---|
| finance, hr, confidential, shared, backups | Synthetic documents |
| raw-logs | Original CloudTrail files for Wazuh and the processing service |
| processed | Normalized events under events/ and Athena output under results/ |
| ml | Datasets, models and metrics under lab/ |
| ground-truth | Independent evaluation labels under labels/ |

The [access templates](terraform/access-v2/) separate simulation, monitoring, analytics and ML permissions. An authorized administrator assigns access individually. Verify each member's access before handoff. Keep deployment and Terraform state access restricted.

The application team chooses its runtime and installs its software. Session Manager access is reserved for authorized operators. The pilot has no direct Internet route. Arrange a private package delivery path before installing software. Verify capacity before hosting the full Wazuh stack on the two-vCPU pilot. The automatic shutdown timer is configured for eight hours per boot and must be verified on the instance. Storage and interface endpoints can continue to consume credits while EC2 is stopped.

## Integration contracts

- The [Lambda module](terraform/modules/cloudguard_audit/v2/main.tf) expects activity.zip and process.zip under its code/ directory. It provisions both functions only when both artifacts are supplied. The schedule starts disabled.
- The activity role currently targets shared/lab/cloudguard/. The processing role reads regional CloudTrail objects and writes to processed/events/. Review new access requirements before expanding permissions.
- The data team supplies the Athena schema. The Wazuh team verifies ingestion and indexing. These checks are separate from infrastructure provisioning.

## Before reproducing the pilot

The deployed account and a fresh checkout can differ. Check that the CloudTrail management settings, SOC role permissions boundary and corrected pilot IAM policies are present in version control before applying changes. Never apply a plan that unexpectedly removes existing protections.

From the repository root, run the offline infrastructure checks with Terraform and Python 3 installed. Provider downloads may require network access.

```bash
python3 infrastructure/terraform/infra.py check
```

Only the authorized operator should use the configured AWS profile and backend to review a live plan or read outputs. Do not initialize a second state for the same deployment.

```bash
AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1 python3 infrastructure/terraform/infra.py plan pilot
AWS_PROFILE=cloudguard-tf AWS_REGION=eu-west-1 terraform -chdir=infrastructure/terraform output -json infrastructure_v2
```

## Earlier local lab

The [original documentation](docs/architecture.md), MinIO tooling and Wazuh Compose files document the earlier local environment. The original setup script does not provision the AWS pilot.
