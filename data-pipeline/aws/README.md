# CloudGuard-ML | Member 2 AWS pilot

Start a new branch from elmaataoui-ihssane/CloudGuard-ML main (checked at 0928aa48). Copy data-pipeline/aws into it. Keep the historical MinIO pilot separate. Run from this directory with Python 3.12. Never commit private/, exports, secrets or deployment ZIPs.

## First check

    python -m unittest -v
    python build.py

From the repository root review python infrastructure/terraform/infra.py plan simulation. This stage assumes the two Lambda functions have not been created. Rebuild both ZIPs on every checkout. Review 5 wiring resources and 18 IAM additions with the infrastructure owner. Each new policy is attached as both the grant and boundary. Review both uses before editing any policy. Preserve the previous activity role. The new runner needs PassRole authorization for deployment by the operator. Never bypass the guard. Keep scheduling disabled.

## After authorized deployment

Seed each of shared, finance, hr, confidential and backups once with a separate Lambda test such as {"actor":"shared","case":"seed"}. This overwrites 12 fictional lab keys per bucket. Wait for the next UTC five-minute window, then invoke {"actor":"shared","case":"review"} once. Check the function response and ground-truth labels/m2/ for an identical manifest. No labels are embedded in business keys. A failed invocation may leave partial activity without labels. Exclude those windows.

3. Note one returned S3 request ID. M1 checks for the same requestID in raw AWSLogs/<account>/CloudTrail/eu-west-1/ gzip Records and request_id under processed/events/. Check both Lambda error metrics. Delivery is asynchronous. The processor accepts the five ALLOWED buckets and GetObject, PutObject, DeleteObject. It hashes actor and object identifiers, keeps absent byte counts null, and rewrites the same output key on redelivery. Deduplicate by event_id across files. Files over 16 MiB decompressed require separate review.
4. M4 connects native Wazuh CloudTrail ingestion to raw with deletion disabled and retains normal events as well as alerts in wazuh-archives-*. Search data.aws.requestID for that same ID. Inspect one _source for data.aws.eventTime, eventID, requestID, requestParameters.key, bucketName and userIdentity. Adjust field mapping if flattened. Do not ingest processed JSON a second time. Confirm normal events appear before scaling.

## Labeled collection

    python -m pip install boto3 requests
    python invoke.py --actor shared --case review
    python invoke.py --actor finance

The CLI saves a local copy in private/ and Lambda writes the original manifest to labels/m2/. For console or scheduled data, have an authorized evaluator retrieve the campaign manifests into a private folder. Avoid duplicate copies and keep labels out of training inputs. Rotate actors and sample both classes for each. Identity is tied to bucket here, so actor and bucket effects cannot be separated. Keep role IDs and bucket names out of features.

## Wazuh to ML

Run on a trusted machine with indexer access and CA validation. Replace URL, user, certificate and ingestion dates. Include delivery delays on both sides. Use a dedicated manifest folder per campaign. Example for runner manifests in private/ (only episode JSON files at its top level).

    python collect.py https://indexer.example:9200 reader ca.pem 2026-12-01T00:00:00Z 2026-12-10T00:00:00Z private/hits.jsonl
    python export.py private/hits.jsonl private private/run01

The exporter also accepts one Wazuh archive hit per JSON line. It joins S3 request IDs, deduplicates event IDs, uses CloudTrail eventTime UTC and groups by assumed role issuer or principal in fixed five-minute intervals. It excludes seed, partial, split, mixed and unmatched lab windows. Re-export late data to a new directory. Keep audit.csv restricted. Compare event IDs with processed output for reconciliation.

## Dataset decision

The generator selects review 30%, legitimate batch 25%, edit 25%, broad read 8%, repeated read 6% and broad edit 6%. The latter three are simulated unusual patterns only. Both classes share keys and overlapping counts. No malicious activity is performed. These probabilities are experimental, not prevalence estimates. Short Lambda bursts cannot represent real human timing.

Inspect quality.json for missing IDs, dropped episodes, label counts and conflicting patterns. Investigate every loss before training. Manually trace at least one episode of each case. Matching scenarios can have identical observations. Keep ambiguity visible. Never remove hard examples just to raise scores.

M3 joins windows_features.csv to windows_ground_truth.csv by window_id. Train only on numeric feature columns excluding window_id. Use audit.csv for chronological splits by day, keep entire episodes together, fit preprocessing on training only and reserve later days with both classes for final evaluation. Compare against simple count and majority baselines using precision, recall, PR-AUC and false positives on legitimate batches. Check performance without byte counts. Do not claim generalization to unseen people from a single role. For a stronger study request multiple approved lab principals with overlapping normal and unusual workloads and varied document sizes. Hold one principal out. Never invent users from session IDs.
