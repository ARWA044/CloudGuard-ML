
# CloudGuard-ML — AWS Pilot Dataset v1

## Overview

This dataset supports machine learning experiments for detecting unusual
access patterns in cloud storage environments.

It contains 340 validated five-minute activity windows derived from real
AWS S3 API operations performed on synthetic laboratory documents.

### Dataset statistics

| Metric | Value |
|---|---:|
| Total ML samples | 340 |
| Validated campaign operations | 2,380 |
| Request coverage | 100% |
| Missing requests | 0 |
| Invalid requests | 0 |
| Simulated IAM identities | 5 |
| Aggregation window | 5 minutes |
| Behavioral scenarios | 6 |
| Numerical features | 7 |

## Data collection architecture

```mermaid
flowchart TD
    A[Activity Lambda] --> B[AWS S3 Business Buckets]
    A --> C[Private Ground-Truth Bucket]
    B --> D[AWS CloudTrail]
    D --> E[Raw Logs Bucket]
    E --> F[Processing Lambda]
    F --> G[Processed S3 Bucket]
    G --> H[Python Feature Extraction]
    C --> H
    H --> I[Validated ML Dataset]
    I --> J[Model Training and Evaluation]
```

AWS CloudTrail records the activity generated against the S3 business
buckets. A processing Lambda normalizes the audit events, and a Python
exporter reconciles request IDs against private ground-truth manifests
before aggregating events into feature rows.

## Dataset files

| File | Purpose |
|---|---|
| `train.csv` | Labeled training dataset |
| `validation.csv` | Labeled validation dataset |
| `test_features.csv` | Unlabeled held-out test dataset |
| `dataset_summary.json` | Dataset metadata and actual split sizes |

The dataset is split chronologically using approximately 70% of the
activity windows for training, 15% for validation, and 15% for testing.

All activity belonging to the same five-minute time slot remains within
the same subset.

The final test labels are retained privately for independent evaluation.

## Feature dictionary

| Feature | Type | Description |
|---|---|---|
| `requests` | Integer | Total S3 operations within the window |
| `distinct_objects` | Integer | Number of distinct objects accessed |
| `max_repeats` | Integer | Maximum number of accesses to one object |
| `reads` | Integer | Number of GetObject operations |
| `writes` | Integer | Number of PutObject operations |
| `known_bytes` | Integer / Nullable | Sum of known transferred bytes |
| `missing_bytes` | Integer | Number of events with unavailable byte information |

### Additional columns

| Column | Description |
|---|---|
| `label` | Binary ground-truth target, available in training and validation data |
| `sample_id` | Identifier used to match final test predictions with private test labels |

Neither `label` nor `sample_id` should be used as a model input feature.

A missing value in `known_bytes` means that byte information is unavailable.
It should not automatically be interpreted as zero transferred bytes.

## Classification labels

| Label | Meaning |
|---|---|
| 0 | Normal simulated activity |
| 1 | Unusual simulated activity |

Labels describe experimentally generated behavior and do not represent
confirmed real-world attacks.

## Behavioral scenarios

| Scenario | Classification | Description |
|---|---|---|
| review | Normal | Routine document reading |
| batch | Normal | Legitimate access to multiple documents |
| edit | Normal | Routine document reading and modification |
| wide_read | Unusual | Broader document reading activity |
| repeat_read | Unusual | Repeated access to a limited set of documents |
| wide_edit | Unusual | Modification of a broader document collection |

Normal and unusual scenarios deliberately share overlapping characteristics
to avoid creating a trivially separable dataset.

## Local machine learning usage

AWS credentials and access to the cloud infrastructure are not required
to train or evaluate models using this dataset.

Install the required Python libraries:

```bash
pip install pandas scikit-learn
```

Run the following code from the repository root:

```python
import pandas as pd

FEATURES = [
    "requests",
    "distinct_objects",
    "max_repeats",
    "reads",
    "writes",
    "known_bytes",
    "missing_bytes"
]

path = "dataset/aws-pilot-v1"

train = pd.read_csv(f"{path}/train.csv")
validation = pd.read_csv(f"{path}/validation.csv")
test = pd.read_csv(f"{path}/test_features.csv")

X_train = train[FEATURES]
y_train = train["label"]

X_val = validation[FEATURES]
y_val = validation["label"]

X_test = test[FEATURES]
test_ids = test["sample_id"]
```

The explicit feature list prevents labels and identifiers from being
accidentally included in model inputs.

## Evaluation methodology

The dataset supports supervised classification and unsupervised anomaly
detection experiments.

Recommended evaluation practices:

- Preserve the published chronological dataset splits.
- Fit preprocessing, scaling, and imputation on training data only.
- Use validation data for model and threshold selection.
- Do not use held-out test data for model tuning.
- Do not include identifiers or ground-truth metadata in model inputs.
- Submit final predictions with their corresponding sample IDs.
- Compare model performance against simple baseline methods.

Recommended evaluation metrics:

- Precision
- Recall
- F1-score
- PR-AUC
- Confusion matrix
- False positive rate

### Expected test prediction format

```csv
sample_id,predicted_label,anomaly_score
test-0001,0,0.12
test-0002,1,0.87
```

The values above are illustrative.

Final predictions are evaluated against the private test labels.

## Privacy and data leakage prevention

The public dataset excludes:

- AWS account identifiers
- IAM role and session identifiers
- Bucket names and object keys
- Original event timestamps
- CloudTrail event and request IDs
- Episode identifiers
- Original ground-truth manifests
- Raw audit logs
- AWS credentials

The ground-truth manifests are used for dataset reconciliation and target
labeling. They are not included as model input features.

No ground-truth labels are required during production inference.

## Limitations

- The dataset is a small academic laboratory dataset.
- All business documents and behavioral scenarios are synthetic.
- AWS API events are real, but the activity is experimentally generated.
- The class distribution is not an estimate of real-world anomaly prevalence.
- The same five simulated IAM identities appear across the chronological
  subsets.
- Similar feature patterns can occur in both classes.
- Results do not establish production-level detection reliability or
  generalization to unseen organizations or identities.

## Integration status

The initial dataset was extracted and validated using the normalized
S3 processing pipeline.

The dataset was independently verified using Python reconciliation and
Amazon Athena queries.

Wazuh integration and comparison of Wazuh-derived events with the
existing dataset remain planned as part of the complete CloudGuard-ML
SOC integration.

## Project

CloudGuard-ML — Cybersecurity and Cloud Computing

ENSAM Casablanca

Academic AWS cloud security and machine learning project.
