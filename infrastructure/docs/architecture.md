
# Infrastructure Architecture

## Overview

CloudGuard ML uses a containerized infrastructure
to simulate cloud storage and monitor security events.

## Architecture Diagram

```mermaid
flowchart TD
    U[Cloud Users]

    subgraph Cloud_Network
        M[MinIO Server]
        V[(MinIO Persistent Volume)]
        IAM[IAM Policies]
        M --- V
        IAM --> M
    end

    subgraph Data_Integration
        C[Python Audit Collector - M2]
        L[Shared JSONL Files]
    end

    subgraph Security_Network
        WM[Wazuh Manager]
        WI[Wazuh Indexer]
        WD[Wazuh Dashboard]
        WV[(Persistent Volumes)]
        WM --> WI
        WD --> WI
        WD --> WM
        WI --- WV
    end

    U --> M
    M -. Audit Events .-> C
    C -. Normalized Logs .-> L
    L -. JSON Collection .-> WM
    WI --> P[Python Extraction - M2]
    P -. Features .-> ML[ML Models - M3]
    ML -. Predictions .-> SOC[SOC Integration - M4]
    SOC -. JSON Events .-> L
    ML -. Evaluation .-> E[Streamlit - M5]
```

Dashed connections represent planned integration flows.

## Network Configuration

MinIO and Wazuh operate through separate Docker
Compose networks.

Published service ports are restricted to the local host.

Shared log files provide a communication interface
between the data pipeline and Wazuh Manager.

## Shared Storage

Host directory:

    infrastructure/shared/logs/

Container directory:

    /var/log/cloudguard/

The directory is mounted in read-only mode
inside Wazuh Manager.

## Persistent Storage

Docker named volumes are used to preserve:

- MinIO objects and configuration.
- Wazuh configuration and logs.
- Wazuh Indexer data.
- Wazuh Dashboard configuration.
