# Real MinIO audit datasets

- `all_sanitized_minio_events.jsonl`: all unique canonical events recoverable from the uploaded raw MinIO audit, including events outside labeled scenarios; not all are training examples. No HTTP headers/signatures.
- `pilot01/handoff`: previously verified 334 matched events and 43 five-minute labeled account groups. The complete source manifest was missing; a separate **334-row reconstructed matched-request manifest** is now included. See its README.
- `real_run_01/handoff`: previously collected 121-event laboratory sample, kept for reproducibility. Original valid request rows retained; spreadsheet padding removed.
- `smoke01`: short compressed-time integration run, with 9 valid request-manifest rows after removing empty padding; not usable for chronological model evaluation.

`label=1` means **controlled suspicious scenario intent**, not confirmed malicious activity. **Never use ground-truth labels as input features.** Avoid leaking account/episode identity between train and test partitions.

Raw signed audits, private credentials, and TLS keys are intentionally excluded. Store raw evidence in an access-controlled private archive, not GitHub.
