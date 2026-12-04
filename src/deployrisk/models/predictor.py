"""Schema-validated inference using the saved synthetic baseline model."""

from __future__ import annotations

import math
import numbers
from pathlib import Path
from typing import Any

import pandas as pd

from deployrisk.models.dataset import FAILURE_CATEGORIES, MODEL_FEATURES, SCHEMA_VERSION
from deployrisk.models.persistence import load_artifacts

FAILURE_THRESHOLD = 0.5


def predict_features(
    features: dict[str, Any],
    model_dir: Path,
    data_coverage: float = 1.0,
) -> dict[str, Any]:
    """Predict failure probability and conditional category probabilities."""
    bundle, schema, metadata = load_artifacts(model_dir)
    if schema.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"Feature schema version mismatch: expected {SCHEMA_VERSION}, "
            f"got {schema.get('schema_version')!r}."
        )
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
    numeric_features = schema.get("numeric_features")
    categorical_features = schema.get("categorical_features")
    if numeric_features != list(MODEL_FEATURES[:-1]) or categorical_features != [
        "deployment_target"
    ]:
        raise ValueError("Feature schema has invalid feature types; retrain the model.")
    for name in numeric_features:
        value = features[name]
        if (
            isinstance(value, bool)
            or not isinstance(value, numbers.Real)
            or not math.isfinite(float(value))
        ):
            raise ValueError(f"Feature '{name}' must be a finite numeric value.")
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
    ordered_category_probabilities = sorted(category_probabilities.values(), reverse=True)
    category_margin = (
        ordered_category_probabilities[0] - ordered_category_probabilities[1]
        if len(ordered_category_probabilities) > 1
        else 0.0
    )
    feature_coverage = sum(features[name] is not None for name in expected) / len(expected)
    category_coverage = bundle.get("category_confidence", {})
    category_coverage_adequate = category_coverage.get("level") == "adequate"
    synthetic_training = metadata.get("dataset_type") == "synthetic"
    confidence_signals = [
        "calibrated failure probability is high"
        if probability >= 0.8
        else "calibrated failure probability is low"
        if probability <= 0.2
        else "calibrated failure probability is moderate",
        f"category probability margin {category_margin:.2f}",
        f"feature coverage {feature_coverage:.0%}",
        f"repository data coverage {data_coverage:.0%}",
        "category coverage adequate" if category_coverage_adequate else "category coverage limited",
    ]
    if (
        feature_coverage < 1.0
        or data_coverage < 0.4
        or category_margin < 0.1
        or not category_coverage_adequate
    ):
        confidence = "LOW"
    else:
        # Confidence is capped at MEDIUM for a model trained only on synthetic data.
        confidence = "MEDIUM" if synthetic_training else "HIGH"
    confidence_reason = f"{', '.join(confidence_signals)}."
    if confidence == "LOW":
        confidence_reason += " Low confidence reflects limited coverage or category separation."
    elif synthetic_training:
        confidence_reason += (
            " Confidence is capped at MEDIUM because the model was trained on synthetic data."
        )
    else:
        confidence_reason += " Signals support a high-confidence assessment."
    if synthetic_training and confidence == "LOW":
        confidence_reason += " The model was trained on a synthetic distribution."
    predicted_failure = probability >= FAILURE_THRESHOLD
    predicted_category = (
        max(category_probabilities, key=category_probabilities.get)
        if (predicted_failure and category_model is not None)
        else None
    )
    return {
        "ml_enabled": True,
        "ml_failure_probability": probability,
        "ml_predicted_failure": predicted_failure,
        "ml_predicted_category": predicted_category,
        "ml_category_probabilities": category_probabilities,
        "ml_model_version": metadata["model_version"],
        "ml_confidence": confidence,
        "ml_confidence_reason": confidence_reason,
        "ml_feature_values": {name: features[name] for name in expected},
        "ml_model_available": True,
        "ml_assessment_note": (
            "This estimate reflects a synthetic training distribution and is not a guarantee. "
            "Failure is predicted at probability >= 0.5. Rule-based risk scores, evidence, "
            "and recommendations are separate and unchanged."
        ),
    }
