# Pilot01 dataset (controlled real MinIO operations)

`handoff/` is the previously generated and verified snapshot: **334 matched real audit events**, **43 labeled five-minute account groups**; 115 normal and 219 suspicious-intent request labels.

**Limitations:** The uploaded ZIP does not contain `pilot01/request_manifest.csv`, although that file existed on the original workstation. The quality report says the original source contained 533 manifest rows, of which 334 had request IDs. The earlier local CLI showed 519 rows at an earlier point. These are different snapshots; do not treat those numbers as contradictory counts from the same instant. Restore the original `request_manifest.csv` from your workstation to reproduce the exact label join. The 199+ unlabeled request rows cannot be automatically labeled.

`episode_plan.json`, `start_time.json` and original `ground_truth.csv` are preserved for provenance. The raw MinIO audit with signed headers is deliberately omitted from this GitHub-safe release.
