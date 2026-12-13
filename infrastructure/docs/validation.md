
# Infrastructure Validation

## Initial Environment

| Test | Status |
|---|---|
| Wazuh container deployment | Passed |
| Wazuh Dashboard access | Passed |
| Main Wazuh credential rotation | Passed |
| MinIO deployment | Passed |
| Bucket and object creation | Passed |
| Anonymous access restriction | Configured |
| IAM users and policies | Configured |
| Shared log directory | Configured |
| Wazuh reader authentication | Passed |
| Wazuh alert search | Passed |
| Administrative access restriction | Passed |
| RBAC validation with TLS | Passed |
| Installer configuration checks | Passed |

## Automated MinIO IAM Tests

From the repository root:

    python3 infrastructure/minio/tests/test_iam.py

The suite contains 12 authorization tests covering
allowed and denied read/write operations.

## Automated Wazuh RBAC Tests

    python3 infrastructure/wazuh-setup/setup-rbac.py --verify

Observed result:

    RESULT: 3/3 tests passed

The reader account has only the cloudguard_readonly role.

## Installer Checks

    bash -n infrastructure/scripts/setup.sh
    bash infrastructure/scripts/setup.sh --check

Configuration checks completed successfully.

These checks do not constitute a complete
installation test.

## Pending Validation

- Clean installation from a fresh clone.
- Reproducibility of pinned MinIO images.
- Cloud audit event ingestion.
- Wazuh archive extraction.
- Full integration with ML components.
- Automated security scanning.
- Backup and restoration.
