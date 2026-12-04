"""Tests for synthetic datasets, group-aware models, artifacts, and ML scan output."""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import accuracy_score
from typer.testing import CliRunner

from deployrisk.cli import app
from deployrisk.models.dataset import MODEL_FEATURES
from deployrisk.models.evaluation import binary_metrics
from deployrisk.models.predictor import predict_features
from deployrisk.models.synthetic_generator import generate_synthetic_dataset
from deployrisk.models.training import _split_groups, train_models
from deployrisk.schemas import ScanReport

runner = CliRunner()
FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_synthetic_dataset_defaults_use_requested_scale() -> None:
    parameters = inspect.signature(generate_synthetic_dataset).parameters
    assert parameters["samples"].default == 5000
    assert parameters["repositories"].default == 2000
    assert parameters["seed"].default == 42


def _dataset(tmp_path: Path, samples: int = 180, repositories: int = 18) -> Path:
    path = tmp_path / "synthetic.csv"
    generate_synthetic_dataset(path, samples, 42, 0.35, repositories)
    return path


def test_synthetic_generation_is_deterministic_and_marked(tmp_path: Path) -> None:
    left = tmp_path / "left.csv"
    right = tmp_path / "right.csv"
    first, first_metadata = generate_synthetic_dataset(left, 60, 17, 0.35, 10)
    second, second_metadata = generate_synthetic_dataset(right, 60, 17, 0.35, 10)
    pd.testing.assert_frame_equal(first, second)
    assert left.read_bytes() == right.read_bytes()
    metadata = json.loads(first_metadata.read_text(encoding="utf-8"))
    assert metadata["synthetic"] is True
    assert (
        metadata["dataset_sha256"]
        == json.loads(second_metadata.read_text(encoding="utf-8"))["dataset_sha256"]
    )


def test_generated_dataset_schema_labels_and_groups(tmp_path: Path) -> None:
    data_path = _dataset(tmp_path, 120, 12)
    data = pd.read_csv(data_path)
    assert list(data.columns) == [
        "repository_id",
        "snapshot_id",
        *MODEL_FEATURES,
        "deployment_failed",
        "failure_category",
    ]
    assert data["snapshot_id"].is_unique
    assert data["repository_id"].nunique() <= 12
    assert set(data["deployment_failed"].unique()) <= {0, 1}
    assert data.loc[data["deployment_failed"] == 1, "failure_category"].notna().all()
    assert data.loc[data["deployment_failed"] == 0, "failure_category"].isna().all()


def test_group_splits_never_share_repositories(tmp_path: Path) -> None:
    data = pd.read_csv(_dataset(tmp_path))
    train_indices, validation_indices, test_indices = _split_groups(data)
    groups = [
        set(data.iloc[indices]["repository_id"])
        for indices in (train_indices, validation_indices, test_indices)
    ]
    assert groups[0].isdisjoint(groups[1])
    assert groups[0].isdisjoint(groups[2])
    assert groups[1].isdisjoint(groups[2])
    assert len(groups[2]) / data["repository_id"].nunique() >= 0.2


def test_binary_metrics_calculate_expected_values() -> None:
    y_true = np.asarray([0, 0, 1, 1])
    probabilities = np.asarray([0.1, 0.4, 0.6, 0.9])
    result = binary_metrics(y_true, probabilities)
    assert result["accuracy"] == accuracy_score(y_true, [0, 0, 1, 1])
    assert result["confusion_matrix"] == [[2, 0], [0, 2]]
    assert result["roc_auc"] == 1.0
    assert result["brier_score"] == pytest.approx(0.085)
    assert result["calibration_bins"]


def test_training_saves_reports_model_and_schema(tmp_path: Path) -> None:
    output = tmp_path / "trained"
    report = train_models(_dataset(tmp_path), output)
    assert set(report["calibration_comparison"]) == {
        "uncalibrated_logistic_regression",
        "sigmoid_calibrated_logistic_regression",
        "isotonic_calibrated_logistic_regression",
    }
    assert report["dataset_type"] == "synthetic"
    assert report["split"]["test_repository_fraction"] >= 0.2
    assert report["calibration_cv"]["splitter"] == "GroupKFold"
    assert report["calibration_cv"]["group_column"] == "repository_id"
    assert report["models"][report["selected_model"]]["confusion_matrix"]
    assert all(
        "brier_score" in metrics
        and "calibration_bins" in metrics
        and "calibration_summary" in metrics
        for metrics in report["calibration_comparison"].values()
    )
    expected_selection = max(
        report["calibration_comparison"],
        key=lambda name: (
            report["calibration_comparison"][name]["roc_auc"]
            - report["calibration_comparison"][name]["brier_score"]
        ),
    )
    assert report["selected_model"] == expected_selection
    for artifact in (
        "model.joblib",
        "feature_schema.json",
        "training_metadata.json",
        "evaluation_report.json",
        "evaluation_report.md",
    ):
        assert (output / artifact).is_file()
    schema = json.loads((output / "feature_schema.json").read_text(encoding="utf-8"))
    assert schema["model_features"] == list(MODEL_FEATURES)
    assert "synthetic" in (output / "evaluation_report.md").read_text(encoding="utf-8").lower()
    import joblib

    bundle = joblib.load(output / "model.joblib")
    assert set(bundle["calibration_models"]) == set(report["calibration_comparison"])
    assert isinstance(
        bundle["calibration_models"]["sigmoid_calibrated_logistic_regression"],
        CalibratedClassifierCV,
    )
    assert isinstance(
        bundle["calibration_models"]["isotonic_calibrated_logistic_regression"],
        CalibratedClassifierCV,
    )


def test_category_confidence_flags_small_splits(tmp_path: Path) -> None:
    report = train_models(_dataset(tmp_path), tmp_path / "low-coverage-model")
    assert report["category_coverage"]["level"] == "low"
    assert report["category_coverage"]["reasons"]
    assert all(
        count >= 0
        for split_counts in report["category_coverage"]["counts_by_split"].values()
        for count in split_counts.values()
    )


def test_predictor_validates_features_and_predicts(tmp_path: Path) -> None:
    model_dir = tmp_path / "models"
    train_models(_dataset(tmp_path), model_dir)
    data = pd.read_csv(tmp_path / "synthetic.csv")
    features = data.loc[0, list(MODEL_FEATURES)].to_dict()
    result = predict_features(features, model_dir)
    assert 0.0 <= result["ml_failure_probability"] <= 1.0
    assert set(result["ml_category_probabilities"]) >= {
        "dependency",
        "configuration",
        "docker",
    }
    assert result["ml_model_version"]
    assert result["ml_category_confidence"] == "low"
    assert "ml_confidence" in result
    with pytest.raises(ValueError, match="missing"):
        incomplete = {key: value for key, value in features.items() if key != "has_lockfile"}
        predict_features(incomplete, model_dir)
    with pytest.raises(ValueError, match="unexpected"):
        predict_features({**features, "unknown": 1}, model_dir)


def test_cli_generation_training_and_separate_scan_assessments(tmp_path: Path) -> None:
    data_path = tmp_path / "cli_data.csv"
    model_dir = tmp_path / "cli_models"
    generated = runner.invoke(
        app,
        [
            "generate-synthetic-data",
            "--samples",
            "180",
            "--repositories",
            "18",
            "--seed",
            "42",
            "--output",
            str(data_path),
        ],
    )
    assert generated.exit_code == 0, generated.stdout
    trained = runner.invoke(app, ["train", "--data", str(data_path), "--output", str(model_dir)])
    assert trained.exit_code == 0, trained.stdout

    scanned = runner.invoke(
        app,
        [
            "scan",
            str(FIXTURES_DIR / "risky_app"),
            "--format",
            "json",
            "--model-dir",
            str(model_dir),
            "--db-path",
            str(tmp_path / "history.db"),
        ],
    )
    assert scanned.exit_code == 0, scanned.stdout
    result = json.loads(scanned.stdout)
    rule_report = ScanReport.model_validate(
        {key: value for key, value in result.items() if not key.startswith("ml_")}
    )
    assert "risk_score" in result
    assert "top_risk_factors" in result
    assert "recommendations" in result
    assert result["ml_source"] == "trained_machine_learning_model"
    assert rule_report.model_dump(mode="json")["risk_score"] == result["risk_score"]
