# pilot01 — labeled MinIO audit pilot

**Ready to use:** [handoff/windows_features.csv](handoff/windows_features.csv) and [handoff/windows_ground_truth.csv](handoff/windows_ground_truth.csv) contain **43 account–five-minute groups**. The event files contain **334 request-ID-matched real MinIO events** with separate event-level labels (115 normal and 219 suspicious scenario-intent).

## How the reported counts reconcile

The preserved [quality_report.json](handoff/quality_report.json) records:

| Measure | Recorded count | Interpretation |
|---|---:|---|
| `manifest_rows` | **533** | All source manifest rows in the snapshot used for export |
| `manifest_with_request_id` | **334** | Requests eligible to join against MinIO audit by request ID |
| `matched_events` | **334** | Request-ID-bearing manifest rows that matched real normalized audit events |
| Rows without request ID | **199** | 533 − 334; **not matched**, not silently labeled |
| `unmatched_manifest_requests` | **0** | Zero **among 334 ID-bearing** requests; not zero among all 533 rows |
| `invalid_audit_lines` / `mismatched_request_fields` | **0 / 0** | No errors reported for these checks |
| `labeled_groups` | **43** | Actual aggregated ML user–five-minute observations |

An earlier workstation inspection saw 519 total rows, apparently at a different snapshot. Do not interpret that earlier observation as the population used in this final quality report.

**The original 533-row `pilot01/request_manifest.csv` is missing.** The repository now includes [request_manifest_reconstructed.csv](request_manifest_reconstructed.csv) with the **334 validated request-ID-bearing matches**, reconstructed from the previously verified canonical audit and event labels. It is **not** a replacement for the original experiment record, and cannot independently prove missing attempts. Use the [offline verifier](../../../data-pipeline/scripts/verify_published_datasets.py) to regenerate the 43 window aggregates from sanitized events; restore the private source manifest and raw audit from the original workstation for an independent full-provenance rerun. Never invent the other 199 source rows.

## Interpretation and limitations

Labels represent scripted **normal vs suspicious scenario intent**, **not confirmed compromise**. Don't use `label`, `scenario_id`, `episode_id`, or future information as features. The `window_id` in both window tables is a stable `timestamp__user` key (not a predictive feature). With 43 windows and repeated patterns, this dataset is useful for integration and baseline modeling, not robust final performance evaluation.

The original signed-Authorization MinIO audits and local credentials are deliberately excluded from this public release. Read [team handoff](../../../docs/TEAM-HANDOFF.md) for exact file choices.
