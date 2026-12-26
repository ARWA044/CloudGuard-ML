# CloudGuard-ML | Member 2 AWS pilot

Start a new branch from elmaataoui-ihssane/CloudGuard-ML main (checked at 0928aa48). Copy data-pipeline/aws into it. Keep the historical MinIO pilot separate. Run from this directory with Python 3.12. Never commit private/, exports, secrets or deployment ZIPs.

## First check

    python -m unittest -v
    python build.py

The build writes activity.zip and process.zip to infrastructure/terraform/modules/cloudguard_audit/v2/code at the repo root. Both are also supplied prebuilt. Give M1 both packages. M1 reviews python3 infrastructure/terraform/infra.py plan wiring from the repo root with the existing state. Confirm two functions, S3 notification, Lambda permission and disabled schedule. Check existing bucket notifications before deployment. M1 handles deployment and costs. Never create duplicate triggers. Keep both archives available for subsequent Terraform plans.

## Console pilot in eu-west-1

1. Confirm M1 has deployed cloudguard-dev-v2-activity and cloudguard-dev-v2-process. Ask for individual temporary TeamSimulation permissions. That policy alone does not grant console discovery, CloudWatch or raw bucket reads. Ask M1/M4 to verify those steps or use the CLI runner below.
2. Lambda Test on activity with {"case":"seed"} once writes 12 small fictional files to TARGET/lab/cloudguard/m2/. It replaces only those synthetic keys. Wait until the next UTC five-minute interval. Test {"case":"review"} once. Save its returned JSON in private/labels/first.json if using the console. A console test is a smoke check. Avoid repeating seed during collection.
3. Note one returned S3 request ID. M1 checks for the same requestID in raw AWSLogs/<account>/CloudTrail/eu-west-1/ gzip Records and request_id under processed/events/. Check both Lambda error metrics. Delivery is asynchronous. The processor accepts the five ALLOWED buckets and GetObject, PutObject, DeleteObject. It hashes actor and object identifiers, keeps absent byte counts null, and rewrites the same output key on redelivery. Deduplicate by event_id across files. Files over 16 MiB decompressed require separate review.
4. M4 connects native Wazuh CloudTrail ingestion to raw with deletion disabled and retains normal events as well as alerts in wazuh-archives-*. Search data.aws.requestID for that same ID. Inspect one _source for data.aws.eventTime, eventID, requestID, requestParameters.key, bucketName and userIdentity. Adjust field mapping if flattened. Do not ingest processed JSON a second time. Confirm normal events appear before scaling.

## Labeled collection

    python -m pip install boto3 requests
    python invoke.py YOUR_GROUND_TRUTH_BUCKET --case seed
    python invoke.py YOUR_GROUND_TRUTH_BUCKET

Skip seed if already done. Run the second command once per independent slot, ideally via a local task every 15 minutes, away from five-minute boundaries. Use your own temporary AWS profile. Stop after a small pilot and review costs with M1. Each invocation writes private/<episode>.json and uploads to labels/ with TeamSimulation permissions. Keep those files private. If upload fails, recover the local file instead of replaying. Do not mix console and runner in the same slot.

The Terraform EventBridge schedule invokes asynchronously with {}. Its response is discarded. Keep it disabled during labeled runs. For unattended AWS scheduling, coordinate a narrowly scoped truth writer with M1 before enabling it. Never put labels in object names or Wazuh. Never infer a label from missing data.

## Wazuh to ML

Run on a trusted machine with indexer access and CA validation. Replace URL, user, certificate and ingestion dates. Include delivery delays on both sides. Use a dedicated manifest folder per campaign. Example for runner manifests in private/ (only episode JSON files at its top level).

    python collect.py https://indexer.example:9200 reader ca.pem 2026-12-01T00:00:00Z 2026-12-10T00:00:00Z private/hits.jsonl
    python export.py private/hits.jsonl private private/run01

The exporter also accepts one Wazuh archive hit per JSON line. It joins S3 request IDs, deduplicates event IDs, uses CloudTrail eventTime UTC and groups by assumed role issuer or principal in fixed five-minute intervals. It excludes seed, partial, split, mixed and unmatched lab windows. Re-export late data to a new directory. Keep audit.csv restricted. Compare event IDs with processed output for reconciliation.

## Dataset decision

The generator selects review 35%, legitimate batch 25%, edit 20%, broad read 10% and repeated read 10%. The latter two are simulated unusual patterns only. Both classes share keys and overlapping counts. No malicious activity is performed. These probabilities are experimental, not prevalence estimates. Short Lambda bursts cannot represent real human timing.

Inspect quality.json for missing IDs, dropped episodes, label counts and conflicting patterns. Investigate every loss before training. Manually trace at least one episode of each case. Matching scenarios can have identical observations. Keep ambiguity visible. Never remove hard examples just to raise scores.

M3 joins windows_features.csv to windows_ground_truth.csv by window_id. Train only on numeric feature columns excluding window_id. Use audit.csv for chronological splits by day, keep entire episodes together, fit preprocessing on training only and reserve later days with both classes for final evaluation. Compare against simple count and majority baselines using precision, recall, PR-AUC and false positives on legitimate batches. Check performance without byte counts. Do not claim generalization to unseen people from a single role. For a stronger study request multiple approved lab principals with overlapping normal and unusual workloads and varied document sizes. Hold one principal out. Never invent users from session IDs.
