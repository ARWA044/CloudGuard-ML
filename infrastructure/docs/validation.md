# Infrastructure Validation

## Local deployment and authorization

The initial development environment was used to deploy Wazuh Manager, Indexer and Dashboard, MinIO, three private buckets, test identities and shared JSONL paths. The local Dashboard and MinIO interfaces were accessed successfully.

From the repository root, run the IAM authorization suite:

```bash
python3 infrastructure/minio/tests/test_iam.py
```

The suite contains 12 authorization cases covering permitted and denied operations. Re-run it on the final installation and retain the actual result. A network or authentication error must not be counted as a successful authorization denial.

Wazuh reader validation:

```bash
python3 infrastructure/wazuh-setup/setup-rbac.py --verify
```

Observed result: **3/3 tests passed**. Authentication and alert search returned HTTP 200; the administrative endpoint returned HTTP 403. The reader was assigned the `cloudguard_readonly` role without `own_index`. The test used TLS verification.

## Health checks and controlled failure

On 14 December 2026, the following results were observed on the development environment:

| Test | Passed | Warnings | Failed | Exit code |
|---|---:|---:|---:|---:|
| Normal operation | 11 | 0 | 0 | 0 |
| MinIO stopped | 9 | 0 | 2 | 1 |
| MinIO restarted | 11 | 0 | 0 | 0 |

The two failed checks during the outage were the MinIO container state and readiness endpoint. Wazuh remained available. Recovery was manual; the script detected the return to a healthy state.

## MinIO backup and restoration

On 15 December 2026, all three original buckets (`public`, `finance`, `confidentiel`) were backed up and restored to separate test buckets. The script reported 3/3 buckets verified and successful SHA-256 comparisons. The original buckets were preserved. The test verifies current object contents, not a complete MinIO or Wazuh disaster recovery procedure.

## DevSecOps pipeline

GitHub Actions performs configuration validation, Gitleaks secret scanning and Trivy image scanning. Trivy produces text and JSON reports. The security quality gate rejects new critical findings relative to the approved baseline and fails if the baseline is missing.

| Image | HIGH | CRITICAL |
|---|---:|---:|
| Wazuh Manager | 168 | 10 |
| Wazuh Indexer | 91 | 2 |
| Wazuh Dashboard | 96 | 1 |
| MinIO | 2 | 0 |
| MinIO Client | 2 | 0 |
| Total | 359 | 13 |

These were the observed detections in the initial scan; they are not necessarily distinct CVEs or exploitable in this laboratory. The baseline permits the 13 existing critical findings temporarily. It does not remediate them. Review the findings and update images when appropriate; new database detections may also trigger the gate.

- [Initial scan](https://github.com/elmaataoui-ihssane/CloudGuard-ML/actions/runs/49182287529)
- [Expected failure when baseline was missing](https://github.com/elmaataoui-ihssane/CloudGuard-ML/actions/runs/49183792300)
- [Successful gate with 13 known and 0 new critical findings](https://github.com/elmaataoui-ihssane/CloudGuard-ML/actions/runs/49255761772)

A passing pipeline is not proof that the infrastructure has no vulnerabilities. Branch rules and the protection of security-sensitive changes must be verified on a real pull request.

## Final acceptance checklist

- [ ] Run the revised installer on a clean machine using the final branch or merged revision.
- [ ] Open both web interfaces and run all health, IAM and RBAC checks.
- [ ] Verify object persistence after restarting the services.
- [ ] Confirm M2 can perform an authorized MinIO read and access the intended Indexer data.
- [ ] Confirm M4 can receive a test JSON event in Wazuh and M2 can extract it.
- [ ] Verify required checks and review on the final pull request before merging.

Record the actual output and tested commit for each acceptance step. Configuration checks and local tests must not be presented as a completed clean-machine or end-to-end integration test.
