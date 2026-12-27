

\# CloudGuard-ML — AWS Pilot Dataset v1



\## Overview



This dataset contains 340 validated five-minute activity windows

collected from real AWS S3 operations on synthetic documents.



\- 2,380 validated campaign operations

\- 100% request coverage

\- 5 simulated IAM identities

\- 255 normal and 85 unusual activity windows



\## Dataset files



| File | Purpose |

|---|---|

| train.csv | Labeled training data |

| validation.csv | Labeled validation data |

| test\_features.csv | Held-out testing data |

| dataset\_summary.json | Dataset metadata and split sizes |



Test labels are retained privately for independent evaluation.



\## Features



| Column | Description |

|---|---|

| requests | Number of operations |

| distinct\_objects | Number of distinct accessed objects |

| max\_repeats | Maximum accesses to the same object |

| reads | Number of GetObject operations |

| writes | Number of PutObject operations |

| known\_bytes | Known transferred bytes |

| missing\_bytes | Events with missing byte information |

| label | 0 = normal, 1 = simulated unusual activity |



\## Local ML usage



```python

import pandas as pd



train = pd.read\_csv("dataset/aws-pilot-v1/train.csv")



X\_train = train.drop(columns=\["label"])

y\_train = train\["label"]

```



No AWS access is required.



\## Evaluation rules



\- Preserve the chronological dataset splits.

\- Fit preprocessing on training data only.

\- Exclude sample\_id from test model inputs.

\- Use validation data for model selection.

\- Submit final test predictions with their sample\_id.



\## Data provenance and limitations



AWS S3 activity was recorded by CloudTrail, normalized by

Lambda, and aggregated using Python.



The dataset is synthetic laboratory activity, not real-world

attack traffic. Infrastructure identifiers and original audit

records have been excluded from the public release.



The initial dataset was extracted from processed S3 data.

Wazuh-based extraction remains planned.



