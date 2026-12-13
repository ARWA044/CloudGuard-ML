
# Troubleshooting

## Docker Engine Unavailable

Start Docker Desktop and verify:

    docker info

## Wazuh Dashboard Not Ready

Check container status:

    docker compose ps -a

Check Indexer and Dashboard logs:

    docker compose logs --tail=50 wazuh.indexer
    docker compose logs --tail=50 wazuh.dashboard

Allow the services to complete initialization.

## TLS Certificate Permission Denied

Generated certificates may be owned by root.

Use sudo when inspecting the certificate directory.

Do not grant unrestricted access to private keys.

## HTTP 000

No HTTP response was received.

Verify service availability, published ports,
container status and initialization.

## HTTP 401

Authentication failed.

Verify the credentials and their synchronization
with the corresponding authentication configuration.

## HTTP 403

The account is not authorized to perform the action.

Verify role mappings, index patterns and permissions.

## MinIO Signature Mismatch

Verify that the client credentials match the server.

Incorrect encoding of credentials can cause
signature validation failures.

## IAM Test Classification

A denied request is a successful security test
when access is expected to be denied.

Network and authentication failures must not be
reported as valid authorization denials.

## Resource Monitoring

    docker stats --no-stream
    free -h

Stop unrelated workloads if necessary.

Do not delete Docker volumes to solve memory issues.
