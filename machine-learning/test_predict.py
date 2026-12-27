"""
CloudGuard-ML — Automated Inference Tests

Author: Hiba Karroumi

Verifies prediction consistency, input validation
and held-out prediction completeness.
"""

import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from predict import load_artifacts, predict_windows


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR.parent / "dataset" / "aws-pilot-v1"


class TestPrediction(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Load the frozen pipeline and validation observations."""

        cls.model, cls.config = load_artifacts()

        cls.data = pd.read_csv(
            DATA_DIR / "validation.csv"
        )

    def test_valid_predictions(self):
        """Verify valid binary predictions and bounded scores."""

        result = predict_windows(
            self.data, self.model, self.config
        )

        self.assertEqual(len(result), len(self.data))

        self.assertTrue(
            result["anomaly_score"].between(0, 1).all()
        )

        self.assertEqual(
            set(result["predicted_label"]),
            {0, 1}
        )

    def test_threshold_consistency(self):
        """Verify that predictions respect the frozen threshold."""

        result = predict_windows(
            self.data, self.model, self.config
        )

        expected = (
            result["anomaly_score"] >= self.config["threshold"]
        ).astype(int)

        np.testing.assert_array_equal(
            result["predicted_label"],
            expected
        )

    def test_missing_feature(self):
        """Reject an observation missing a required feature."""

        invalid_data = self.data.drop(columns=["requests"])

        with self.assertRaises(ValueError):
            predict_windows(
                invalid_data, self.model, self.config
            )

    def test_negative_values(self):
        """Reject invalid negative behavioral values."""

        invalid_data = self.data.copy()
        invalid_data["requests"] = -1

        with self.assertRaises(ValueError):
            predict_windows(
                invalid_data, self.model, self.config
            )

    def test_missing_known_bytes(self):
        """Verify that missing byte values are handled."""

        incomplete_data = self.data.copy()
        incomplete_data["known_bytes"] = np.nan
        incomplete_data["missing_bytes"] = 1

        with self.assertWarns(UserWarning):
            result = predict_windows(
                incomplete_data,
                self.model,
                self.config
            )

        self.assertTrue(
            np.isfinite(result["anomaly_score"]).all()
        )

    def test_held_out_predictions(self):
        """Verify test prediction completeness without labels."""

        predictions = pd.read_csv(
            BASE_DIR / "results" / "test_predictions.csv"
        )

        original_ids = pd.read_csv(
            DATA_DIR / "test_features.csv",
            usecols=["sample_id"]
        )

        self.assertEqual(len(predictions), 55)

        self.assertTrue(
            predictions["sample_id"].is_unique
        )

        self.assertEqual(
            predictions["sample_id"].tolist(),
            original_ids["sample_id"].tolist()
        )


if __name__ == "__main__":
    unittest.main()