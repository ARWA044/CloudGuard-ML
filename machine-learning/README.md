# CloudGuard-ML — Machine Learning Module

**Author:** Hiba Karroumi  
**Role:** Machine Learning Engineer — Member 3

## Objective

Detect unusual cloud storage access patterns from AWS S3
activity windows using supervised binary classification.

## Dataset

The AWS Pilot Dataset v1 contains 340 validated
five-minute activity windows.

| Split | Samples |
|---|---:|
| Training | 235 |
| Validation | 50 |
| Held-out test | 55 |

The original chronological splits are preserved.
Test labels remain private.

## Methodology

1. Exploratory data analysis and data quality auditing.
2. Feature selection and model-specific preprocessing.
3. Supervised model training.
4. Hyperparameter optimization using ParameterGrid.
5. Decision threshold optimization on validation data.
6. Frozen pipeline export and held-out test prediction.

## Compared Models

- Dummy majority-class baseline
- Logistic Regression
- Weighted Logistic Regression
- Random Forest
- Gradient Boosting

## Selected Model

Gradient Boosting Classifier:

| Parameter | Value |
|---|---:|
| Number of estimators | 50 |
| Learning rate | 0.05 |
| Maximum depth | 2 |
| Decision threshold | 0.25 |

Hyperparameters were selected using Average Precision.
The decision threshold was selected using F1-score.

## Validation Results

| Metric | Value |
|---|---:|
| Accuracy | 0.840 |
| Precision | 0.700 |
| Recall | 0.583 |
| F1-score | 0.636 |
| ROC-AUC | 0.79 |
| Average Precision | 0.670 |
| True Positives | 7 |
| True Negatives | 35 |
| False Positives | 3 |
| False Negatives | 5 |

These are validation results, not independent test results.

## Project Structure

- 01_exploratory_data_analysis.ipynb
- 02_preprocessing.ipynb
- 03_model_training.ipynb
- 04_model_evaluation.ipynb
- model_pipeline.py
- predict.py
- requirements.txt
- models/
- results/

## Installation

From the repository root, execute:

```bash
python -m pip install -r machine-learning/requirements.txt
```

## Reproducing the Experiments

Run the first three notebooks in their numerical order.
They reproduce the analysis, preprocessing, training,
hyperparameter search, threshold selection and model export.

Generate the test predictions before running notebook 04.

## Generate Test Predictions

```bash
python machine-learning/predict.py
```

Output:

`machine-learning/results/test_predictions.csv`

The file contains sample identifiers, predicted labels
and anomaly scores for the 55 held-out observations.

## SOC Integration

The predict.py module provides:

- load_artifacts()
- predict_windows(data, model, config)

These functions allow the SOC integration team to reuse
the fitted pipeline without retraining it.

Input observations must respect the original seven-feature
schema. Window identifiers and timestamps should be preserved
externally for event correlation in Wazuh.

## Limitations

- Small academic laboratory dataset.
- Synthetic behavioral scenarios and documents.
- Only five simulated IAM identities.
- Overlapping patterns between normal and unusual classes.
- Missing byte information was not observed in development data.
- The validation set was used for model and threshold selection.
- An independent test evaluation requires private ground-truth labels.
- Real-world production detection reliability is not established.

The complete Wazuh integration and comparison against
its traditional detection rules remain responsibilities
of the SOC integration and evaluation phases.

## Reproducible Training

The selected pipeline can be reproduced from the original
training dataset and frozen model configuration.

```bash
python machine-learning/train.py
```

The reproduced model is saved separately to avoid
overwriting the official frozen pipeline.

## Automated Testing

```bash
python -m unittest discover -s machine-learning -p "test_*.py" -v
```

Results: 6 out of 6 automated tests passed.

The tests verify input validation, missing value handling,
threshold consistency, valid predictions and held-out
prediction completeness.