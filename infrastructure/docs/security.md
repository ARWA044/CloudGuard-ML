
# Security Configuration

## Network Hardening

All published ports are bound to 127.0.0.1.

Services are not directly exposed to external networks.

MinIO and Wazuh use separate Docker networks.

## Secrets Management

Sensitive credentials are stored locally in environment
files and are excluded from Git version control.

The repository only contains configuration templates.

Generated TLS private keys, password hashes,
IAM credentials and runtime logs must remain private.

Environment variables are suitable for this local
laboratory but are accessible to Docker administrators.

## Wazuh Authentication

The three main credentials are replaced:

- admin
- kibanaserver
- wazuh-wui

OpenSearch passwords are stored as bcrypt hashes.

Additional predefined accounts must be reviewed
during clean installation validation.

## TLS

Wazuh uses locally generated TLS certificates.

Each installation generates its own certificates.

The RBAC validation script verifies the Indexer
certificate using the local root CA.

MinIO currently uses HTTP in the local laboratory.
TLS must be configured before remote exposure.

## MinIO IAM

| User | Public | Finance | Confidentiel |
|---|---|---|---|
| employee | Read | Denied | Denied |
| external-user | Read | Denied | Denied |
| finance-user | Read | Read/Write | Denied |
| backup-service | Read | Read | Read |
| manager | Read | Read | Read |

Write permission does not include object deletion.

All buckets deny anonymous access.

## Wazuh RBAC

Dedicated account:

    cloudguard-reader

Assigned role:

    cloudguard_readonly

Authorized index patterns:

    wazuh-alerts-*
    wazuh-archives-*

The account has read permissions without
administrative access.

The universal own_index role mapping is restricted
to prevent unnecessary write permissions.

## Shared Log Protection

The shared log directory is mounted as read-only
inside Wazuh Manager.

Generated logs are excluded from version control.

## Security Limitations

This infrastructure is an academic laboratory.

Remote access, production-grade secrets management,
centralized certificate management and disaster
recovery require additional configuration.
