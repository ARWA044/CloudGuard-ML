"""
CloudGuard-ML — Prediction Module

Author: Hiba Karroumi

Loads the frozen machine learning pipeline and applies
the selected decision threshold to new observations.

No model retraining is performed.
"""

import json
import warnings

from pathlib import Path

import joblib
import numpy as np
import pandas as pd


# Resolve paths independently of the working directory
BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"


def load_artifacts():
    """Load the trained pipeline and its configuration."""

    model = joblib.load(MODEL_DIR / "model.joblib")

    with open(MODEL_DIR / "model_config.json") as file:
        config = json.load(file)

    return model, config


def predict_windows(data, model, config):
    """
    Predict behavioral classes and anomaly scores.

    The original input feature contract must be respected.
    """

    features = config["input_features"]

    # Verify that all required input columns are present
    missing_columns = set(features) - set(data.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required features: {missing_columns}"
        )

    # Select and validate numerical input features
    X = data[features].apply(pd.to_numeric, errors="raise")

    # Only known_bytes is allowed to contain missing values
    required = [
        col for col in features
        if col != "known_bytes"
    ]

    if X[required].isna().any().any():
        raise ValueError("Missing required behavioral values.")

    if X.lt(0).any().any():
        raise ValueError("Negative feature values detected.")

    if np.isinf(X.to_numpy(dtype=float)).any():
        raise ValueError("Infinite feature values detected.")

    # Warn about data conditions not observed during training
    if (
        X["missing_bytes"].gt(0).any()
        or X["known_bytes"].isna().any()
    ):
        warnings.warn(
            "Missing byte information detected. "
            "Model performance under this condition is uncertain."
        )

    # Locate the unusual behavior class
    positive_index = list(model.classes_).index(1)

    # Generate scores using the frozen trained pipeline
    scores = model.predict_proba(X)[:, positive_index]

    # Apply the frozen decision threshold
    predictions = (
        scores >= config["threshold"]
    ).astype(int)

    return pd.DataFrame({
        "predicted_label": predictions,
        "anomaly_score": scores
    }, index=data.index)


def main():
    """Generate predictions for the held-out test dataset."""

    test_path = (
        BASE_DIR.parent
        / "dataset"
        / "aws-pilot-v1"
        / "test_features.csv"
    )

    # Load the test dataset without ground-truth labels
    test = pd.read_csv(test_path)

    # Verify identifiers required for independent evaluation
    if test["sample_id"].isna().any():
        raise ValueError("Missing sample identifiers.")

    if test["sample_id"].duplicated().any():
        raise ValueError("Duplicate sample identifiers.")

    model, config = load_artifacts()

    results = predict_windows(test, model, config)

    # Preserve identifiers for matching with private test labels
    results.insert(0, "sample_id", test["sample_id"])

    # Export predictions for the evaluation team
    output_dir = BASE_DIR / "results"
    output_dir.mkdir(exist_ok=True)

    output_path = output_dir / "test_predictions.csv"

    results.to_csv(output_path, index=False)

    print(f"Predictions generated: {len(results)}")
    print(f"Output: {output_path}")


if __name__ == "__main__":
    main()