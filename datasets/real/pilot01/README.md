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

**The original `pilot01/request_manifest.csv` is missing from the provided archive**, so the exact historical audit-to-label join cannot be rerun from GitHub alone. The saved handoff files, `episode_plan.json`, `start_time.json` and original `ground_truth.csv` are preserved for inspection. Restore the source manifest from the original private workstation to reproduce the join. Never manufacture labels for ID-less rows.

## Interpretation and limitations

Labels represent scripted **normal vs suspicious scenario intent**, **not confirmed compromise**. Don't use `label`, `scenario_id`, `episode_id`, or future information as features. With 43 windows and repeated patterns, this dataset is useful for integration and baseline modeling, not robust final performance evaluation.

The original signed-Authorization MinIO audits and local credentials are deliberately excluded from this public release. Read [team handoff](../../../docs/TEAM-HANDOFF.md) for exact file choices.
