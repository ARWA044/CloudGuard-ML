# CloudGuard ML — Member 2: Real MinIO data pipeline

**Single entry point (Windows PowerShell, at repository root):**

```powershell
.\infrastructure\scripts\cloudguard.ps1 -Mode smoke -RunId team-smoke-01
```

The script checks that the preinstalled **MinIO and Wazuh** are running, starts a private local audit collector if missing, enables the MinIO webhook, checks/apply Wazuh Manager JSON and Filebeat archive settings, creates fictional variable-sized test objects if missing, performs **real S3 requests**, streams **sanitized append-only events** to Wazuh, and exports an ML handoff by request ID. Install prerequisites and provision MinIO IAM once using infrastructure's documented setup; this script does **not** install Docker or replace setup.sh.

## How to use existing published data without Docker

Run `python data-pipeline/scripts/verify_published_datasets.py` from the repository root. This validates the 334-record reconstructed request manifest and **replays all 43 pilot windows from sanitized events**. No new requests, MinIO credentials, Wazuh, or containers required. See `datasets/real/pilot01/README.md` for the distinction between reconstructed evidence and the original 533-row manifest. The historical 199 rows without request IDs are not fabricated.

## How to run

| Goal | One command | Result |
|---|---|---|
| End-to-end quick test | `.\infrastructure\scripts\cloudguard.ps1 -Mode smoke -RunId smoke-02` | Real S3 events over compressed test episodes; **NOT** proper five-minute ML observations |
| Real chronological sample | `.\infrastructure\scripts\cloudguard.ps1 -Mode collect -RunId study-01 -Windows 10 -PeoplePerWindow 5` | ~50 minutes for 10 real five-minute windows; no fabricated timestamps |
| Export a partial/current run | `.\infrastructure\scripts\cloudguard.ps1 -Mode existing -ExistingRun data-pipeline/data/pilot01` | Export and forward existing raw audit data without new S3 activity |

**Existing `pilot01`:** after you end the 100-window process with `Ctrl+C`, use `-Mode existing`. Keep `data-pipeline/data/pilot01` and the raw audit file. Do **not** restart the same run and expect elapsed windows to be recovered. Use a new run ID for subsequent experiments.

Prerequisites: PowerShell, Python 3 with `boto3` and `requests` (installed using `pip install -r data-pipeline/requirements.txt`), Docker Desktop and running project infrastructure. The existing IAM credential file `infrastructure/minio/.iam-credentials.json` and MinIO `.env` stay **local**. Ensure Wazuh setup helper has been installed (`infrastructure/scripts/configure-wazuh.ps1`).

## Handoff files

A run exports to `data-pipeline/data/runs/<run-id>/handoff/` (or the existing run's `handoff/`):

| File | Recipient | Purpose |
|---|---|---|
| `events.jsonl` | M3 | Only **matched real MinIO audit events**, canonical fields, **no labels** |
| `ground_truth.csv` | M3 / M5 | `event_id,label,scenario_id,episode_id`, join by `event_id` only |
| `windows_features.csv` + `windows_ground_truth.csv` | M3 | Five-minute per-account features + separate labels joined by `window_id` (**collect mode only**; never train on identifier) |
| `episodes_features.csv` + `episodes_ground_truth.csv` | M3 integration test only | Smoke-mode episode aggregates; **not 5-min independent windows** |
| `quality_report.json` | M3/M4/M5 | matched/missing request IDs, counts, class distribution, evidence limitations |
| `infrastructure/shared/logs/minio-audit.jsonl` | M4/Wazuh | **All sanitized real events** sent append-only to Wazuh, including unlabelled support operations |

M4 should configure Wazuh's `wazuh-archives-*` Indexer pattern to preserve both normal and suspicious events. Indexer ingestion is asynchronous: validate indexed counts separately; successful appends do not certify the cluster indexed all records. The generator's `label=1` means **controlled suspicious scenario**, not proof of compromise.

## Operational and data-quality constraints

- The pipeline never synthesizes MinIO request timestamps. Collect mode requires 300-second real UTC windows; a 100-window run takes ~8h20 or more.
- Current workload focuses on `GetObject` with normal, suspicious and denied-request scenarios. This is an **experimental baseline**, not fully representative of production (missing varied PutObject/DeleteObject behavior, richer identities, real incidents). Do not claim it is a production-grade threat dataset.
- Backup-service bulk reads can be **normal**. Labels are derived from explicit episode intent via real MinIO request IDs, not from Wazuh alert flags or user identity alone.
- `raw_minio_audit.jsonl` contains **signed HTTP headers** and must NEVER be uploaded, committed, pasted, or delivered. The original uploaded repository ZIP included this sensitive file—do not share that ZIP with teammates. Rotate exposed credentials if the ZIP was shared outside your trusted group.
- Do not run multiple streaming scripts against the same destination at once. The forwarding cursor lives locally; the destination is scanned for known `event_id` values on startup to avoid replays after interruption.
- Avoid editing the Wazuh shared JSONL in a spreadsheet/VS Code preview while the pipeline writes to it; Windows may lock the file.
- `-Mode existing` imports only the requests present at invocation time. Rerun after a stopped collection if you need the final snapshot.
- Git only tracks **code, requirements, schemas and documentation**; real logs/labels/credentials remain ignored and should be handed over via controlled internal transfer.

## Minimal structure

```
data-pipeline/
  README.md
  requirements.txt
  data_dictionary.md            # canonical schema + limitations
  scripts/
    cloudguard_pipeline.py       # one-command orchestrator
    collect_logs.py              # receives real MinIO audit webhook
    prepare_real_objects.py      # staged fictional test objects
    run_scheduled_activity.py    # real S3 workload; collect/smoke
    minio_to_canonical.py        # signed-header-free schema converter
    stream_minio_audit.py        # checkpointed append-only forwarder
    export_ml_handoff.py         # labels + features separated
    extract_wazuh.py            # optional Indexer export for ML
  tests/
  data/                        # ignored PRIVATE local artifacts
infrastructure/
  scripts/cloudguard.ps1        # team entry point
  scripts/review-cloudguard-files.ps1  # safe cleanup preview
  scripts/configure-wazuh.ps1  # validated prior Wazuh setup helper
  shared/logs/                 # ignored sanitized Wazuh stream
```

Older `generate_activity.py` (pure synthetic) and `run_real_activity.py` (older workload) are **legacy compatibility scripts**, not part of the new one-command workflow; move/remove only after reviewing the branch and checking whether teammates rely on them. Do not indiscriminately delete files or Docker volumes.

## Safe cleanup preview

Run `.\infrastructure\scripts\review-cloudguard-files.ps1` for a **read-only** view of old scripts and accidentally tracked data. The new `.gitignore` excludes `data-pipeline/data/**`, but existing tracked files remain tracked until reviewed with `git rm --cached`. Do not share a ZIP containing `.git`, `.venv` or raw audit and credential files.

## Local tests

```powershell
python -m unittest discover -s data-pipeline/tests -v
```

## Follow-up: Indexer extraction

`extract_wazuh.py` is optional and uses Indexer TLS and read-only credentials; see `python data-pipeline/scripts/extract_wazuh.py --help`. The ML handoff from raw MinIO audit is immediately available without fetching the Indexer, but the project should eventually compare it with a Wazuh export to measure end-to-end completeness.
