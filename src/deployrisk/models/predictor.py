"""Schema-validated inference using the saved synthetic baseline model."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from deployrisk.models.dataset import FAILURE_CATEGORIES, MODEL_FEATURES
from deployrisk.models.persistence import load_artifacts


def predict_features(features: dict[str, Any], model_dir: Path) -> dict[str, Any]:
    """Predict failure probability and conditional category probabilities."""
    bundle, schema = load_artifacts(model_dir)
    expected = schema.get("model_features")
    if expected != list(MODEL_FEATURES):
        raise ValueError(
            "Saved feature schema does not match this DeployRisk version; "
            "retrain the model with the current schema."
        )
    missing = sorted(set(expected) - set(features))
    extra = sorted(set(features) - set(expected))
    if missing or extra:
        details = []
        if missing:
            details.append(f"missing: {', '.join(missing)}")
        if extra:
            details.append(f"unexpected: {', '.join(extra)}")
        raise ValueError(f"Feature vector does not match the model schema ({'; '.join(details)}).")
    if features["deployment_target"] not in {"development", "staging", "production"}:
        raise ValueError("deployment_target must be development, staging, or production.")

    row = pd.DataFrame([{name: features[name] for name in expected}], columns=expected)
    probability = float(bundle["failure_model"].predict_proba(row)[0, 1])
    category_model = bundle["category_model"]
    category_probabilities = {category: 0.0 for category in FAILURE_CATEGORIES}
    if category_model is not None:
        raw_probabilities = category_model.predict_proba(row)[0]
        for category, value in zip(category_model.classes_, raw_probabilities, strict=True):
            category_probabilities[str(category)] = float(value)
    predicted_category = (
        max(category_probabilities, key=category_probabilities.get)
        if probability >= 0.5 and category_model is not None
        else None
    )
    return {
        "ml_failure_probability": probability,
        "ml_predicted_category": predicted_category,
        "ml_category_probabilities": category_probabilities,
        "ml_model_version": bundle["model_version"],
        "ml_confidence": max(probability, 1.0 - probability),
        "ml_category_confidence": bundle["category_confidence"]["level"],
        "ml_category_confidence_reasons": bundle["category_confidence"]["reasons"],
        "ml_source": "trained_machine_learning_model",
        "ml_confidence_source": "maximum of predicted failure and success probability",
        "ml_category_probabilities_source": "conditional category model given failure",
        "ml_category_confidence_source": (
            "minimum per-category examples across repository-isolated "
            "train, validation, and test splits"
        ),
    }
