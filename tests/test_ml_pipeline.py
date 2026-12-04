"""Tests for synthetic datasets, group-aware models, artifacts, and ML scan output."""

from __future__ import annotations

import inspect
import json
import re
import shutil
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
    result = predict_features(features, model_dir, data_coverage=1.0)
    assert 0.0 <= result["ml_failure_probability"] <= 1.0
    assert set(result["ml_category_probabilities"]) >= {
        "dependency",
        "configuration",
        "docker",
    }
    assert result["ml_model_version"]
    assert result["ml_enabled"] is True
    assert result["ml_predicted_failure"] is (result["ml_failure_probability"] >= 0.5)
    assert result["ml_confidence"] in {"LOW", "MEDIUM", "HIGH"}
    assert result["ml_confidence"] != result["ml_failure_probability"]
    assert len(result["ml_confidence_reason"]) > 30
    with pytest.raises(ValueError, match="missing"):
        incomplete = {key: value for key, value in features.items() if key != "has_lockfile"}
        predict_features(incomplete, model_dir, data_coverage=1.0)
    with pytest.raises(ValueError, match="unexpected"):
        predict_features({**features, "unknown": 1}, model_dir, data_coverage=1.0)
    with pytest.raises(ValueError, match="finite numeric"):
        predict_features({**features, "dependency_count": "many"}, model_dir, data_coverage=1.0)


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

    db_path = tmp_path / "history.db"
    base_args = [
        "scan",
        str(FIXTURES_DIR / "risky_app"),
        "--format",
        "json",
        "--db-path",
        str(db_path),
    ]
    rule_only = runner.invoke(app, base_args)
    assert rule_only.exit_code == 0, rule_only.output
    rule_payload = json.loads(rule_only.stdout)
    assert not any(key.startswith("ml_") for key in rule_payload)

    output_path = tmp_path / "ml-report.json"
    scanned = runner.invoke(
        app,
        base_args
        + [
            "--ml",
            "--model-dir",
            str(model_dir),
            "--output",
            str(output_path),
        ],
    )
    assert scanned.exit_code == 0, scanned.output
    result = json.loads(scanned.stdout)
    output_payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert result == output_payload
    expected_ml_fields = {
        "ml_enabled",
        "ml_model_version",
        "ml_failure_probability",
        "ml_predicted_failure",
        "ml_predicted_category",
        "ml_category_probabilities",
        "ml_confidence",
        "ml_confidence_reason",
        "ml_feature_values",
        "ml_model_available",
        "ml_assessment_note",
    }
    assert expected_ml_fields.issubset(result)
    assert result["ml_enabled"] is True
    assert result["ml_predicted_failure"] is (result["ml_failure_probability"] >= 0.5)
    assert result["ml_model_available"] is True
    assert "synthetic" in result["ml_assessment_note"].lower()
    assert result["ml_confidence_reason"]
    assert result["risk_score"] == rule_payload["risk_score"]
    for key in (
        "risk_level",
        "predicted_category",
        "category_probabilities",
        "top_risk_factors",
        "recommendations",
    ):
        assert result[key] == rule_payload[key]
    serialized = json.dumps(result)
    assert "C:\\\\" not in serialized
    assert "C:/" not in serialized
    assert str(Path.home()) not in serialized
    assert re.search(r"(?<![A-Za-z0-9])[A-Za-z]:[\\\\/]", serialized) is None

    clean = runner.invoke(
        app,
        [
            "scan",
            str(FIXTURES_DIR / "clean_fastapi"),
            "--format",
            "json",
            "--ml",
            "--model-dir",
            str(model_dir),
            "--db-path",
            str(tmp_path / "clean-history.db"),
        ],
    )
    assert clean.exit_code == 0, clean.output
    assert json.loads(clean.stdout)["ml_enabled"] is True

    rich = runner.invoke(
        app,
        [
            "scan",
            str(FIXTURES_DIR / "clean_fastapi"),
            "--ml",
            "--model-dir",
            str(model_dir),
            "--db-path",
            str(tmp_path / "rich-history.db"),
        ],
    )
    assert rich.exit_code == 0, rich.output
    assert "ML assessment" in rich.stdout
    assert "Failure probability:" in rich.stdout
    assert "Predicted outcome:" in rich.stdout
    assert "Confidence:" in rich.stdout
    rich_text = " ".join(rich.stdout.split()).lower()
    assert "synthetic training distribution" in rich_text
    assert "not a guarantee" in rich_text

    missing_dir = runner.invoke(
        app,
        base_args + ["--ml", "--model-dir", str(tmp_path / "missing-model-dir")],
    )
    assert missing_dir.exit_code == 1
    assert "Model directory not found" in missing_dir.output

    missing_model_dir = tmp_path / "missing-model-file"
    missing_model_dir.mkdir()
    for filename in ("feature_schema.json", "training_metadata.json"):
        shutil.copy2(model_dir / filename, missing_model_dir / filename)
    missing_model = runner.invoke(
        app,
        base_args + ["--ml", "--model-dir", str(missing_model_dir)],
    )
    assert missing_model.exit_code == 1
    assert "model.joblib" in missing_model.output

    invalid_schema_dir = tmp_path / "invalid-schema"
    shutil.copytree(model_dir, invalid_schema_dir)
    schema_path = invalid_schema_dir / "feature_schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    schema["schema_version"] = "999"
    schema_path.write_text(json.dumps(schema), encoding="utf-8")
    invalid_schema = runner.invoke(
        app,
        base_args + ["--ml", "--model-dir", str(invalid_schema_dir)],
    )
    assert invalid_schema.exit_code == 1
    assert "Feature schema version mismatch" in invalid_schema.output
