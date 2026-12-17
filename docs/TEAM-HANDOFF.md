# CloudGuard ML: M2 → M3/M4/M5 handoff

**Team quick start:** See `data-pipeline/README.md` and run `infrastructure/scripts/cloudguard.ps1`.

**M3 (Machine Learning):** Consume `handoff/events.jsonl` and separate `handoff/ground_truth.csv` (join on `event_id`). The **collect** mode additionally exports `windows_features.csv` and `windows_ground_truth.csv` keyed by (`window_start_utc`, `user`). Never include `label`, `scenario_id`, `episode_id`, `request_id` or future-period aggregates in model features. Split **chronologically by episode / collection day** to avoid leakage. A ten-window pilot is a pipeline test, not a reliable final model performance study. Validate class balance and distinct independent episodes before reporting accuracy.

**M4 (Wazuh/SOC):** Ingest `infrastructure/shared/logs/minio-audit.jsonl` as JSON, `logall_json=yes`, Filebeat archives enabled. Use Indexer `wazuh-archives-*` to retrieve **all** normal + suspicious events; `wazuh-alerts-*` covers only rule triggers. Build Wazuh rules and SOC visualizations separately; controlled ML labels must never be injected into monitored events.

**M5 (Evaluation):** Use `quality_report.json` and ground truth to compute event-ID coverage from requests through MinIO/Wazuh Indexer; measure latency and false positive/negative metrics at consistent user-window granularity. Label 1 is scenario intent, not verified unauthorized harm.

**Evidence:** Screenshots should show (a) real MinIO requests + manifest, (b) masked sanitized JSONL, (c) Manager archive `decoder=json`, (d) Indexer term query for the event ID, (e) label joins and coverage; never expose credentials or raw `requestHeader.Authorization`.

**Clean repository rules:** Commit scripts, schemas, tests, docs. Never commit `.venv`, `.git`, `.env`, `.iam-credentials.json`, `data-pipeline/data/**`, Wazuh archive output, raw audit JSONL or local TLS private keys. Previously tracked data may need `git rm --cached` (not a filesystem delete). Review changes before committing. Do not share an unfiltered ZIP of the current working folder.
