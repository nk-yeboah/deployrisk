"""Persistence helpers for trained models and their feature schemas."""

from __future__ import annotations

import json
import pickle
from pathlib import Path
from typing import Any

import joblib

from deployrisk.models.dataset import (
    DATASET_TYPE,
    FAILURE_CATEGORIES,
    GROUP_COLUMN,
    LABEL_COLUMN,
    MODEL_FEATURES,
    SCHEMA_VERSION,
)


def save_artifacts(
    output_dir: Path,
    model_bundle: dict[str, Any],
    feature_schema: dict[str, Any],
    training_metadata: dict[str, Any],
    evaluation_report: dict[str, Any],
    markdown_report: str,
) -> None:
    """Write all required model, schema, metadata, and evaluation artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model_bundle, output_dir / "model.joblib")
    (output_dir / "feature_schema.json").write_text(
        json.dumps(feature_schema, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "training_metadata.json").write_text(
        json.dumps(training_metadata, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "evaluation_report.json").write_text(
        json.dumps(evaluation_report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (output_dir / "evaluation_report.md").write_text(markdown_report, encoding="utf-8")


def _artifact_path(model_dir: Path, filename: str) -> Path:
    path = model_dir / filename
    if path.is_symlink():
        raise ValueError(f"Model artifact must not be a symlink: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Required model artifact not found: {path}")
    resolved = path.resolve(strict=True)
    if resolved.parent != model_dir:
        raise ValueError(f"Model artifact must be directly inside the model directory: {path}")
    return resolved


def load_artifacts(
    model_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], Path]:
    """Validate metadata and paths before loading a trusted joblib model artifact."""
    if model_dir.is_symlink():
        raise ValueError(f"Model directory must not be a symlink: {model_dir}")
    try:
        resolved_dir = model_dir.expanduser().resolve(strict=True)
    except OSError as exc:
        raise FileNotFoundError(f"Model directory not found: {model_dir}") from exc
    if not resolved_dir.is_dir():
        raise FileNotFoundError(f"Model directory is not a directory: {resolved_dir}")

    schema_path = _artifact_path(resolved_dir, "feature_schema.json")
    metadata_path = _artifact_path(resolved_dir, "training_metadata.json")
    model_path = _artifact_path(resolved_dir, "model.joblib")
    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid model schema or training metadata: {exc}") from exc
    if not isinstance(schema, dict) or not isinstance(metadata, dict):
        raise ValueError("Feature schema and training metadata must be JSON objects.")
    if schema.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            "Feature schema version mismatch: "
            f"expected {SCHEMA_VERSION}, got {schema.get('schema_version')!r}."
        )
    if schema.get("model_features") != list(MODEL_FEATURES):
        raise ValueError("Feature schema does not match the current required feature list.")
    if schema.get("numeric_features") != list(MODEL_FEATURES[:-1]):
        raise ValueError("Feature schema has an invalid numeric feature definition.")
    if schema.get("categorical_features") != ["deployment_target"]:
        raise ValueError("Feature schema has an invalid categorical feature definition.")
    if schema.get("failure_categories") != list(FAILURE_CATEGORIES):
        raise ValueError("Feature schema has an invalid failure category definition.")
    if schema.get("label") != LABEL_COLUMN or schema.get("group") != GROUP_COLUMN:
        raise ValueError("Feature schema has invalid label or repository group metadata.")
    if metadata.get("feature_schema_version") != SCHEMA_VERSION:
        raise ValueError(
            "Training metadata feature schema version mismatch: "
            f"expected {SCHEMA_VERSION}, got {metadata.get('feature_schema_version')!r}."
        )
    if schema.get("dataset_type") != DATASET_TYPE or metadata.get("dataset_type") != DATASET_TYPE:
        raise ValueError("Model artifacts must identify the training dataset as synthetic.")

    # joblib is pickle-based: this validation does not make an untrusted artifact safe.
    # The explicitly selected model directory must still be a trusted source.
    try:
        bundle = joblib.load(model_path)
    except (OSError, EOFError, pickle.UnpicklingError, ValueError, ImportError) as exc:
        raise ValueError(
            f"Unable to load model artifact at {model_path}; "
            "verify it is a valid, trusted joblib file."
        ) from exc
    if not isinstance(bundle, dict):
        raise ValueError("Model artifact has an invalid structure.")
    if bundle.get("model_version") != metadata.get("model_version"):
        raise ValueError("Model version does not match training metadata.")
    if not callable(getattr(bundle.get("failure_model"), "predict_proba", None)):
        raise ValueError("Model artifact does not contain a valid failure predictor.")
    category_model = bundle.get("category_model")
    if category_model is not None and not callable(getattr(category_model, "predict_proba", None)):
        raise ValueError("Model artifact does not contain a valid category predictor.")
    return bundle, schema, metadata, model_path
