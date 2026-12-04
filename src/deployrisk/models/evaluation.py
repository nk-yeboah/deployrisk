"""Metrics and human-readable reporting for binary and category predictions."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    auc,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)


def binary_metrics(y_true: np.ndarray, probabilities: np.ndarray) -> dict[str, Any]:
    """Calculate threshold and probability metrics for binary failure prediction."""
    predictions = (probabilities >= 0.5).astype(int)
    curve_precision, curve_recall, _ = precision_recall_curve(y_true, probabilities)
    calibration = []
    edges = np.linspace(0.0, 1.0, 11)
    for lower, upper in zip(edges[:-1], edges[1:], strict=True):
        mask = (probabilities >= lower) & (
            probabilities <= upper if upper == 1.0 else probabilities < upper
        )
        if mask.any():
            calibration.append(
                {
                    "lower_bound": round(float(lower), 2),
                    "upper_bound": round(float(upper), 2),
                    "mean_predicted_probability": float(probabilities[mask].mean()),
                    "observed_failure_rate": float(np.asarray(y_true)[mask].mean()),
                    "sample_count": int(mask.sum()),
                }
            )
    calibration_error = sum(
        entry["sample_count"]
        / len(y_true)
        * abs(entry["mean_predicted_probability"] - entry["observed_failure_rate"])
        for entry in calibration
    )
    max_calibration_error = max(
        (
            abs(entry["mean_predicted_probability"] - entry["observed_failure_rate"])
            for entry in calibration
        ),
        default=0.0,
    )
    return {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1": float(f1_score(y_true, predictions, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, probabilities))
        if len(np.unique(y_true)) == 2
        else None,
        "pr_auc": float(auc(curve_recall, curve_precision)),
        "brier_score": float(brier_score_loss(y_true, probabilities)),
        "confusion_matrix": confusion_matrix(y_true, predictions, labels=[0, 1]).tolist(),
        "classification_report": classification_report(
            y_true,
            predictions,
            labels=[0, 1],
            target_names=["succeeded", "failed"],
            output_dict=True,
            zero_division=0,
        ),
        "calibration_bins": calibration,
        "calibration_summary": {
            "expected_calibration_error": float(calibration_error),
            "maximum_bin_error": float(max_calibration_error),
            "populated_bins": len(calibration),
        },
    }


def category_metrics(
    y_true: np.ndarray, predictions: np.ndarray, labels: list[str]
) -> dict[str, Any]:
    """Return category classification metrics including macro and weighted averages."""
    return classification_report(
        y_true,
        predictions,
        labels=labels,
        output_dict=True,
        zero_division=0,
    )


def render_markdown_report(report: dict[str, Any]) -> str:
    """Render the key evaluation results and limitations as Markdown."""
    lines = [
        "# DeployRisk baseline model evaluation",
        "",
        "> **Synthetic data only.** These metrics do not represent real-world performance.",
        "",
        "## Dataset and split",
        "",
        f"- Dataset size: {report['dataset']['size']}",
        f"- Unique repositories: {report['dataset']['repositories']}",
        f"- Class balance: `{report['dataset']['class_balance']}`",
        f"- Repository counts (train/validation/test): "
        f"{report['split']['train_repositories']}/"
        f"{report['split']['validation_repositories']}/"
        f"{report['split']['test_repositories']}",
        f"- Feature schema version: {report['schema_version']}",
        "",
        "## Held-out test metrics",
        "",
        "| Model | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | Brier |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, metrics in report["models"].items():
        roc_auc = metrics["roc_auc"]
        roc_auc_display = f"{roc_auc:.3f}" if roc_auc is not None else "n/a"
        lines.append(
            f"| {name} | {metrics['accuracy']:.3f} | {metrics['precision']:.3f} | "
            f"{metrics['recall']:.3f} | {metrics['f1']:.3f} | "
            f"{roc_auc_display} | {metrics['pr_auc']:.3f} | "
            f"{metrics['brier_score']:.3f} |"
        )
    lines.extend(["", "## Validation calibration comparison", ""])
    lines.extend(
        [
            "Calibration candidates use logistic regression with repository-grouped "
            "cross-validation. Candidate selection uses validation ROC-AUC minus Brier score; "
            "the held-out test is reserved for the selected model.",
            "",
            "| Candidate | ROC-AUC | Brier | ECE |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, metrics in report["calibration_comparison"].items():
        lines.append(
            f"| {name} | {metrics['roc_auc']:.3f} | {metrics['brier_score']:.3f} | "
            f"{metrics['calibration_summary']['expected_calibration_error']:.3f} |"
        )
    lines.extend(
        [
            "",
            f"Selected using validation metrics: `{report['selected_model']}` "
            f"(ROC-AUC - Brier = {report['validation_selection_score']:.3f}).",
            "",
        ]
    )
    for name, metrics in report["calibration_comparison"].items():
        lines.extend(
            [
                f"### {name}",
                "",
                f"- Brier score: {metrics['brier_score']:.4f}",
                f"- Calibration summary: `{json.dumps(metrics['calibration_summary'])}`",
                "",
                "Calibration bins:",
                "",
                f"```json\n{json.dumps(metrics['calibration_bins'], indent=2)}\n```",
                "",
            ]
        )
    lines.extend(["", "## Confusion matrices", ""])
    for name, metrics in report["models"].items():
        lines.extend(
            [
                f"### {name}",
                "",
                "Rows = actual [succeeded, failed]; columns = predicted.",
                "",
                f"`{metrics['confusion_matrix']}`",
                "",
                "Per-class metrics:",
                "",
                f"```json\n{json.dumps(metrics['classification_report'], indent=2)}\n```",
                "Calibration bins:",
                "",
                f"```json\n{json.dumps(metrics['calibration_bins'], indent=2)}\n```",
                "Calibration summary:",
                "",
                f"```json\n{json.dumps(metrics['calibration_summary'], indent=2)}\n```",
                "",
            ]
        )
    lines.extend(
        [
            "## Selected model cross-validation",
            "",
            f"- Selected: `{report['selected_model']}`",
            f"- Validation selection score: "
            f"`{report['validation_selection_score']:.3f}` "
            f"({report['selection_rule']})",
            "- Group-aware CV:",
            "",
            f"```json\n{json.dumps(report['cross_validation'], indent=2)}\n```",
            "",
            "## Category coverage and confidence",
            "",
        ]
    )
    if report["category_coverage"]["level"] == "low":
        lines.extend(
            [
                "> **LOW CONFIDENCE:** one or more failure categories have fewer than "
                f"{report['category_coverage']['minimum_examples_per_category_per_split']} "
                "examples in a repository-isolated split.",
                "",
            ]
        )
    lines.extend(
        [
            f"```json\n{json.dumps(report['category_coverage'], indent=2)}\n```",
            "",
            "## Category prediction",
            "",
            f"```json\n{json.dumps(report['category_metrics'], indent=2)}\n```",
            "",
            "## Feature importance",
            "",
            f"- Source: {report['feature_importance_source']}",
            f"```json\n{json.dumps(report['feature_importance'], indent=2)}\n```",
            "",
            "## Model and training details",
            "",
            f"- Model versions: `{json.dumps(report['model_versions'])}`",
            f"- Hyperparameters: `{json.dumps(report['hyperparameters'])}`",
            f"- Feature names: `{json.dumps(report['feature_names'])}`",
            "",
            "## Known limitations",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in report["known_limitations"])
    lines.extend(
        [
            "",
            "## Data provenance",
            "",
            "The dataset is generated synthetically from static repository signals. "
            "It is not labeled from actual deployments or CI runs and must not be used "
            "to claim expected production performance.",
            "",
        ]
    )
    return "\n".join(lines)
