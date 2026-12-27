"""
CloudGuard-ML — Training Script

Author: Hiba Karroumi

Reproduces the selected model using its frozen
hyperparameters and the original training dataset.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import f1_score, precision_score, recall_score

from model_pipeline import build_pipeline


BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"
DATA_DIR = BASE_DIR.parent / "dataset" / "aws-pilot-v1"


def main():
    """Reproduce the selected training pipeline."""

    # Load the configuration selected during experimentation
    with open(MODEL_DIR / "model_config.json") as file:
        config = json.load(file)

    # Ensure compatibility with the original training environment
    if sklearn.__version__ != config["scikit_learn_version"]:
        raise RuntimeError("Scikit-learn version mismatch.")

    # Load the original development datasets
    train = pd.read_csv(DATA_DIR / "train.csv")
    validation = pd.read_csv(DATA_DIR / "validation.csv")

    features = config["input_features"]

    X_train = train[features]
    y_train = train["label"]

    X_val = validation[features]
    y_val = validation["label"]

    # Reconstruct the selected classifier
    classifier = GradientBoostingClassifier(
        **config["hyperparameters"]
    )

    # Reconstruct the entire preprocessing and model pipeline
    pipeline = build_pipeline(
        classifier,
        standardize=False
    )

    # Train exclusively on the original training dataset
    pipeline.fit(X_train, y_train)

    # Evaluate using the frozen threshold
    scores = pipeline.predict_proba(X_val)[:, 1]

    predictions = (
        scores >= config["threshold"]
    ).astype(int)

    print("Training completed.")
    print("Precision:", precision_score(y_val, predictions))
    print("Recall:", recall_score(y_val, predictions))
    print("F1-score:", f1_score(y_val, predictions))

    # Verify reproducibility against the original frozen model
    original_path = MODEL_DIR / "model.joblib"

    if original_path.exists():

        original_model = joblib.load(original_path)

        original_scores = original_model.predict_proba(
            X_val
        )[:, 1]

        np.testing.assert_allclose(scores, original_scores)

        print("Training reproducibility verified.")

    # Export a separate copy without overwriting the official model
    output_path = MODEL_DIR / "reproduced_model.joblib"

    joblib.dump(pipeline, output_path)

    print(f"Reproduced model saved: {output_path}")


if __name__ == "__main__":
    main()