"""Shared schema and validation helpers for deployment-risk datasets."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from deployrisk.features.extractor import FEATURE_NAMES

SCHEMA_VERSION = "1.1"
DATASET_TYPE = "synthetic"
TARGETS = ("development", "staging", "production")
FAILURE_CATEGORIES = (
    "dependency",
    "configuration",
    "docker",
    "ci_workflow",
    "database_migration",
    "test_build",
)
LABEL_COLUMN = "deployment_failed"
GROUP_COLUMN = "repository_id"
ID_COLUMNS = ("repository_id", "snapshot_id")
MODEL_FEATURES = (*FEATURE_NAMES, "deployment_target")
REQUIRED_COLUMNS = (*ID_COLUMNS, *MODEL_FEATURES, LABEL_COLUMN, "failure_category")


def load_dataset(path: Path) -> pd.DataFrame:
    """Load a labeled dataset after validating its columns and values."""
    data = pd.read_csv(path)
    missing = sorted(set(REQUIRED_COLUMNS) - set(data.columns))
    if missing:
        raise ValueError(f"Dataset is missing required columns: {', '.join(missing)}")
    if data.empty:
        raise ValueError("Dataset must contain at least one row.")
    if data["repository_id"].isna().any() or data["snapshot_id"].isna().any():
        raise ValueError("repository_id and snapshot_id must not be missing.")
    if data["snapshot_id"].duplicated().any():
        raise ValueError("snapshot_id values must be unique.")
    if not set(data[LABEL_COLUMN].dropna().unique()).issubset({0, 1}):
        raise ValueError("deployment_failed must contain only binary values 0 or 1.")
    if data[list(MODEL_FEATURES)].isna().any().any():
        raise ValueError("Model feature values must not be missing.")
    if not set(data["deployment_target"].unique()).issubset(TARGETS):
        raise ValueError(f"deployment_target must be one of: {', '.join(TARGETS)}.")

    failed = data[LABEL_COLUMN].astype(int).eq(1)
    if data.loc[failed, "failure_category"].isna().any():
        raise ValueError("Failed snapshots must have a failure_category.")
    if data.loc[~failed, "failure_category"].notna().any():
        raise ValueError("Successful snapshots must not have a failure_category.")
    categories = set(data.loc[failed, "failure_category"].unique())
    if not categories.issubset(FAILURE_CATEGORIES):
        raise ValueError("Dataset contains an unknown failure_category.")
    return data
