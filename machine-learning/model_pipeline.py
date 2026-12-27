"""
CloudGuard-ML — Machine Learning Pipeline

Author: Hiba Karroumi

Defines reusable preprocessing and model pipelines
for cloud storage behavioral classification.
"""

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


# Original input features defined by the dataset contract
FEATURES = [
    "requests",
    "distinct_objects",
    "max_repeats",
    "reads",
    "writes",
    "known_bytes",
    "missing_bytes"
]

# Exclude missing_bytes from model learning because
# it has zero variance in the training dataset.
ACTIVE_FEATURES = [
    col for col in FEATURES
    if col != "missing_bytes"
]


def build_preprocessor():
    """
    Build the common preprocessing component.

    Behavioral features are preserved without modification.
    Missing known_bytes values are imputed using a median
    learned exclusively from the fitting data.
    """

    # Separate the feature that requires imputation
    other_features = [
        col for col in ACTIVE_FEATURES
        if col != "known_bytes"
    ]

    # Apply feature-specific transformations
    return ColumnTransformer(
        transformers=[
            ("behavior", "passthrough", other_features),
            ("bytes", SimpleImputer(strategy="median"), ["known_bytes"])
        ],

        # Exclude features not selected for model learning
        remainder="drop",

        # Preserve readable feature names
        verbose_feature_names_out=False
    )


def build_pipeline(model, standardize=False):
    """
    Build a complete machine learning pipeline.

    Parameters
    ----------
    model:
        Scikit-learn classification estimator.

    standardize: bool
        Whether to apply standardization before training.

    Returns
    -------
    Pipeline
        Reusable preprocessing and classification pipeline.
    """

    # Common preprocessing for all classifiers
    steps = [
        ("preprocessing", build_preprocessor())
    ]

    # Scale features when required by the selected model
    if standardize:
        steps.append(("scaler", StandardScaler()))

    # Add the final classification estimator
    steps.append(("classifier", model))

    return Pipeline(steps)