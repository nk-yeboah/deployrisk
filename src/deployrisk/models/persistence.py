"""Persistence helpers for trained models and their feature schemas."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib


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


def load_artifacts(model_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load persisted models and schema; only load joblib artifacts from trusted sources."""
    schema_path = model_dir / "feature_schema.json"
    model_path = model_dir / "model.joblib"
    if not schema_path.is_file():
        raise FileNotFoundError(f"Feature schema not found: {schema_path}")
    if not model_path.is_file():
        raise FileNotFoundError(f"Model artifact not found: {model_path}")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    # joblib is pickle-based; loading untrusted artifacts can execute arbitrary code.
    bundle = joblib.load(model_path)
    return bundle, schema
