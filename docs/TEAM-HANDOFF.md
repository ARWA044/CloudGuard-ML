# CloudGuard ML — team handoff (M2 → M3/M4/M5)

**Use the published files directly.** Running Docker, MinIO or the activity simulator is **optional** for teammates who only need existing data.

| Team member | Exact published input | What to do |
|---|---|---|
| **M3 · Machine Learning** | [windows_features.csv](../datasets/real/pilot01/handoff/windows_features.csv), [windows_ground_truth.csv](../datasets/real/pilot01/handoff/windows_ground_truth.csv), [quality_report.json](../datasets/real/pilot01/handoff/quality_report.json) | Join on the shared `window_id` (also verifiable as `(window_start_utc, user)`); build a baseline from **43** labeled account windows, not 334 independent windows. |
| **M3 · Event-level features** | [events.jsonl](../datasets/real/pilot01/handoff/events.jsonl), [event ground truth](../datasets/real/pilot01/handoff/ground_truth.csv) | Join by `event_id`; keep the labels separate from input features. |
| **M4 · Wazuh/SOC** | [all_sanitized_minio_events.jsonl](../datasets/real/all_sanitized_minio_events.jsonl) | **778** unique historical events suitable for parsing, exploration and rule tests. Not all have ground-truth labels. |
| **M5 · Evaluation** | [pilot ground truth](../datasets/real/pilot01/handoff/windows_ground_truth.csv), [quality report](../datasets/real/pilot01/handoff/quality_report.json) | Report sample count, class balance, join coverage, and limitations. For SIEM coverage/latency, obtain an actual Indexer export rather than assuming every audit event was indexed. |

## Which data are experimental?

- `datasets/real/pilot01/`: **334 matched requests**, **43 labeled five-minute user windows**, 115 normal vs 219 suspicious-intent *events*. Labels mean **controlled scenario intent**, never proven malicious activity.
- `datasets/real/real_run_01/`: **121 matched events**, smoke-mode **episode aggregates**, not chronological five-minute independent windows.
- `datasets/real/smoke01/`: **9 matched events**, three episode groups; integration testing only.
- `datasets/real/all_sanitized_minio_events.jsonl`: broad, **unlabeled** historical audit collection, **778 unique events**. Experiments may overlap; don't sum their event totals.
- `datasets/legacy-synthetic/`: **fabricated events** from older scripts; keep separate from authentic MinIO audit records.

## Data quality and label boundaries

The published `pilot01/handoff/quality_report.json` records **533 manifest rows**, of which **334** had request IDs. All **334** ID-bearing entries were matched; **199** rows without IDs were **not** evidence of successful S3 events and were not labeled via the audit join. The original source manifest is **missing from the upload**, but [334 verified requests reconstructed from the published matching data](../datasets/real/pilot01/request_manifest_reconstructed.csv) can be replayed offline. This is an internal-consistency replay, not an independent recovery of the original 533 rows. Earlier observed 519-row snapshots refer to an earlier moment; do not merge counts across snapshots.

Keep `windows_ground_truth.csv`, event-level `ground_truth.csv`, `window_id` (an identifier), `scenario_id` and `episode_id` **out of predictive features**. For ML validation, split chronologically by episode/run where possible and disclose the risk of repeated scripted behavior. The pilot is a **development sample**, not a defensible final model performance benchmark.

## To generate new data (optional)

To verify the shipped data **without Docker**, run `python data-pipeline/scripts/verify_published_datasets.py` from the project root. See [data-pipeline/README.md](../data-pipeline/README.md). On Windows PowerShell, after deploying infrastructure locally and ensuring the Docker bind mounts reference this checkout:

```powershell
python -m pip install -r data-pipeline/requirements.txt
python -m unittest discover -s data-pipeline/tests -v
python data-pipeline/scripts/check_lab_paths.py
.\infrastructure\scripts\cloudguard.ps1 -Mode smoke -RunId team-smoke-01
```

The one-command pipeline generates **real requests**, receives MinIO audit webhook events, sanitizes them, forwards to Wazuh and exports ML-ready handoffs into the **ignored local** `data-pipeline/data/runs/` directory. For real five-minute windows run `-Mode collect -RunId study-01 -Windows 10`. Never run multiple streamers concurrently or use a checkout different from Docker's live bind mounts.

## Wazuh ingestion vs archival evidence

For live ingestion M4 reads `infrastructure/shared/logs/minio-audit.jsonl` as JSON; configure Manager `logall_json=yes` and Filebeat archives. Query `wazuh-archives-*` to check normal + suspicious observations; `wazuh-alerts-*` only includes rule triggers. A successful file append does **not** prove that the Indexer ingested all events.

## Safe sharing and screenshots

The published dataset is *sanitized*; still review names/object keys for project-specific sensitive information before external distribution. Never commit or share `.env`, `.iam-credentials.json`, signed `raw_minio_audit.jsonl`, Wazuh certificates/private keys, or local credentials. The original unfiltered ZIP is unsafe to distribute. Evidence can show masked real requests/manifests, sanitized JSONL, Manager archive decoder, Indexer event-ID query and label join/coverage **without** raw Authorization headers.
