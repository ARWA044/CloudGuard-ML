# CloudGuard-ML — development integration package

This release is an alternate representation of the existing AWS Pilot v1
training and validation data, not a second dataset. The original training,
validation and test CSVs are unchanged.

## Files

- `development_windows.csv`: 285 existing development windows (235 training,
  50 validation), with pseudonymous window and episode identifiers, the
  seven existing numeric feature columns, the known label and scenario case.
  Sort/order within each split corresponds to the original public CSV rows.
- `cloudtrail_dev.jsonl`: one sanitized CloudTrail-format event per line.
  Intended for offline Wazuh JSON parsing and rule development.
- `cloudtrail_dev.json.gz`: the same fixture in an AWS-style Records wrapper.
- `event_window_map.csv`: joins fixture event IDs to development window IDs.

The fixture was built only from CloudTrail events that exactly matched the
validated processed logs and private development-window audit event IDs.
Its event IDs, request IDs, roles, buckets, objects, sessions, account and
timestamps are fictional replacements. Only selected fields are retained;
source IPs, user agents, account data and other administrative events are
not published. Some standard envelope fields are fixed fixture values.
This is not an original export, an authentic CloudTrail file or evidence of
successful native Wazuh ingestion.

## Wazuh member

Use the development event fixture to test decoding and design rules offline.
When producing window-level detections, join alert eventID(s) to
`event_window_map.csv` and aggregate by window. Verify all expected events
were ingested before treating absence of alerts as a normal prediction.
Do not use scenario labels as input to Wazuh rules.

For the actual AWS integration, use the original private S3 CloudTrail logs
through an authorized read-only integration; verify archives and request-ID
coverage. The offline JSON fixture does not replace the native integration.

## Streamlit member

Use `development_windows.csv` to display activity and known simulated
labels. Join predictions and detections on the pseudonymous `window_id`.
Do not train the model with identifiers, labels, split or scenario metadata
as input features.

Suggested ML output: `window_id,predicted_label,anomaly_score`
Suggested Wazuh output: `window_id,detected_label,alert_count`

Use train-0001, validation-0001, etc. for development prediction identifiers
in the corresponding original CSV row order. The existing test prediction
`sample_id` values (test-0001, etc.) are the test window identifiers.

The evaluator keeps the original-ID correspondence and test labels
privately. Test labels and test event records are NOT included here.
Final evaluation requires confirmed event coverage and frozen predictions.
The deterministic v1 campaign/split ordering makes this an exploratory
dataset; a genuinely independent future holdout is recommended.
