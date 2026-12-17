# Real MinIO audit datasets

- `all_sanitized_minio_events.jsonl`: all unique canonical events recoverable from the uploaded raw MinIO audit, including events outside labeled scenarios; not all are training examples. No HTTP headers/signatures.
- `pilot01/handoff`: previously verified 334 matched events and 43 five-minute labeled account groups. Missing pilot request manifest in upload; see its README.
- `real_run_01/handoff`: previously collected 121-event laboratory sample, kept for reproducibility. Original request manifest included.
- `smoke01`: short compressed-time integration run; not usable for chronological model evaluation.

`label=1` means **controlled suspicious scenario intent**, not confirmed malicious activity. **Never use ground-truth labels as input features.** Avoid leaking account/episode identity between train and test partitions.

Raw signed audits, private credentials, and TLS keys are intentionally excluded. Store raw evidence in an access-controlled private archive, not GitHub.
