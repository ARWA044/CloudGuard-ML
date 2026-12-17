# CloudGuard ML — reproducible team project

A controlled cybersecurity laboratory: actual MinIO S3 operations → webhook audit collector → canonical safe JSONL → Wazuh Manager archives → Indexer → ML handoff. Includes an archived, sanitized historical dataset under [`datasets/real/`](datasets/real/README.md). The scenario labels represent controlled intent, **not proof of compromise**.

## Run locally (Windows PowerShell)

1. Install/configure Docker Desktop and dependencies using `infrastructure/docs/installation.md` and `infrastructure/README.md`. The local `.env`, `.iam-credentials.json`, Wazuh-generated certificates and Docker volumes must be generated locally; none are included in the GitHub archive.
2. **Use one project directory.** If containers already exist, run this repository from the path their Docker bind mounts use. A reused audit collector from another checkout will write to the other checkout, causing missing local raw logs.
3. Install Python deps: `python -m pip install -r data-pipeline/requirements.txt`. Run unit tests: `python -m unittest discover -s data-pipeline/tests -v`.
4. Validate containers and mounts using `python data-pipeline/scripts/check_lab_paths.py`. If paths differ, use the existing attached checkout; do not delete running containers.
5. Run `powershell -NoProfile -ExecutionPolicy Bypass -File infrastructure/scripts/cloudguard.ps1 -Mode smoke -RunId my-smoke-01` (only on trusted, locally reviewed script). This creates **real** MinIO requests, records audit, forwards sanitized records to Wazuh, and exports a matching handoff.
6. Run `powershell -NoProfile -ExecutionPolicy Bypass -File infrastructure/scripts/cloudguard.ps1 -Mode collect -RunId pilot-new -Windows 10` to collect 10 actual five-minute windows (approximately 50 minutes). Increase length only when M3 needs more independent time windows; requests ≠ ML samples.

## Team handoff

- **M2 Data:** `data-pipeline/data/runs/<run>/handoff/` is generated locally and is Git-ignored. `datasets/real/` contains the safe previously collected example data already shipped with this project.
- **M3 ML:** use `events.jsonl`, `windows_features.csv`, and **separate** `windows_ground_truth.csv` / `ground_truth.csv`; check `quality_report.json` for coverage. The six-group smoke dataset is only for integration.
- **M4 Wazuh:** `infrastructure/shared/logs/minio-audit.jsonl` is the sanitized live feed. Verify normal events in `wazuh-archives-*`; alerts alone are insufficient. `infrastructure/scripts/configure-wazuh.ps1` configures Wazuh after local infrastructure installation.
- **M5 Evaluation:** use held-out time/episode windows with ground-truth labels; do not use the 43-window pilot to make confident production claims.

## Privacy and reproducibility

This archive intentionally excludes `.git`, `.venv`, raw MinIO signed HTTP headers, `.env` passwords, IAM secrets, and local TLS private keys. Those are generated/stored privately, never pushed to GitHub. The included sanitized datasets preserve all available real audit event records but **not original HTTP payloads**. The `pilot01/request_manifest.csv` is absent from the user-uploaded source, so that experiment cannot be completely regenerated from this archive alone. See `datasets/real/pilot01/README.md`.

Additional instructions: [`data-pipeline/README.md`](data-pipeline/README.md), [`docs/TEAM-HANDOFF.md`](docs/TEAM-HANDOFF.md).
