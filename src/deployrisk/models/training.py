"""Group-aware baseline training, selection, held-out evaluation, and persistence."""

from __future__ import annotations

import hashlib
import platform
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from deployrisk.models.dataset import (
    DATASET_TYPE,
    FAILURE_CATEGORIES,
    GROUP_COLUMN,
    LABEL_COLUMN,
    MODEL_FEATURES,
    SCHEMA_VERSION,
    load_dataset,
)
from deployrisk.models.evaluation import binary_metrics, category_metrics, render_markdown_report
from deployrisk.models.persistence import save_artifacts

MODEL_VERSION = "deployrisk-baseline-1.0"
RANDOM_STATE = 42


def _split_groups(data: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create non-overlapping 60/20/20 repository splits."""
    groups = data[GROUP_COLUMN].to_numpy()
    unique_groups = np.unique(groups)
    if len(unique_groups) < 6:
        raise ValueError("Training requires at least 6 unique repositories for grouped splits.")
    test_split = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=RANDOM_STATE)
    remaining_indices, test_indices = next(test_split.split(data, groups=groups))
    remaining = data.iloc[remaining_indices]
    validation_split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=RANDOM_STATE + 1)
    train_relative, validation_relative = next(
        validation_split.split(remaining, groups=remaining[GROUP_COLUMN].to_numpy())
    )
    return (
        remaining_indices[train_relative],
        remaining_indices[validation_relative],
        test_indices,
    )


def _preprocessor() -> ColumnTransformer:
    numeric = Pipeline(
        [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]
    )
    categorical = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [
            ("numeric", numeric, list(MODEL_FEATURES[:-1])),
            ("categorical", categorical, ["deployment_target"]),
        ],
        remainder="drop",
    )


def _build_models() -> dict[str, Pipeline]:
    return {
        "dummy": Pipeline(
            [("preprocess", _preprocessor()), ("classifier", DummyClassifier(strategy="prior"))]
        ),
        "logistic_regression": Pipeline(
            [
                ("preprocess", _preprocessor()),
                (
                    "classifier",
                    LogisticRegression(
                        C=1.0,
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=RANDOM_STATE,
                    ),
                ),
            ]
        ),
        "hist_gradient_boosting": Pipeline(
            [
                ("preprocess", _preprocessor()),
                (
                    "classifier",
                    HistGradientBoostingClassifier(
                        max_iter=100,
                        max_leaf_nodes=15,
                        l2_regularization=1.0,
                        random_state=RANDOM_STATE,
                    ),
                ),
            ]
        ),
    }


def _balanced_weights(labels: np.ndarray) -> np.ndarray:
    values, counts = np.unique(labels, return_counts=True)
    weights = {
        value: len(labels) / (len(values) * count)
        for value, count in zip(values, counts, strict=True)
    }
    return np.asarray([weights[value] for value in labels])


def _fit(model: Pipeline, features: pd.DataFrame, labels: np.ndarray, name: str) -> None:
    kwargs = {}
    if name == "hist_gradient_boosting":
        kwargs["classifier__sample_weight"] = _balanced_weights(labels)
    model.fit(features, labels, **kwargs)


def _cv_results(
    name: str,
    model: Pipeline,
    features: pd.DataFrame,
    labels: np.ndarray,
    groups: np.ndarray,
) -> dict[str, Any]:
    splits = min(5, len(np.unique(groups)))
    if splits < 2:
        return {"folds": 0, "roc_auc_mean": None, "accuracy_mean": None}
    cv = GroupKFold(n_splits=splits)
    aucs: list[float] = []
    accuracies: list[float] = []
    from sklearn.metrics import accuracy_score

    for train_indices, validation_indices in cv.split(features, labels, groups):
        candidate = _build_models()[name]
        _fit(candidate, features.iloc[train_indices], labels[train_indices], name)
        probabilities = candidate.predict_proba(features.iloc[validation_indices])[:, 1]
        predictions = (probabilities >= 0.5).astype(int)
        accuracies.append(float(accuracy_score(labels[validation_indices], predictions)))
        if len(np.unique(labels[validation_indices])) == 2:
            aucs.append(float(roc_auc_score(labels[validation_indices], probabilities)))
    return {
        "folds": splits,
        "roc_auc_mean": float(np.mean(aucs)) if aucs else None,
        "accuracy_mean": float(np.mean(accuracies)),
    }


def train_models(data_path: Path, output_dir: Path) -> dict[str, Any]:
    """Train baseline classifiers with repository-isolated splits and save reports."""
    data = load_dataset(data_path)
    train_indices, validation_indices, test_indices = _split_groups(data)
    train = data.iloc[train_indices]
    validation = data.iloc[validation_indices]
    test = data.iloc[test_indices]
    features = data.loc[:, list(MODEL_FEATURES)]
    labels = data[LABEL_COLUMN].astype(int).to_numpy()
    x_train = features.iloc[train_indices]
    y_train = labels[train_indices]
    groups_train = train[GROUP_COLUMN].to_numpy()
    x_validation = features.iloc[validation_indices]
    y_validation = labels[validation_indices]
    x_test = features.iloc[test_indices]
    y_test = labels[test_indices]

    models = _build_models()
    cross_validation = {
        name: _cv_results(name, model, x_train, y_train, groups_train)
        for name, model in models.items()
    }

    # Keep validation out of fitting until model selection has completed.
    validation_scores: dict[str, float | None] = {}
    for name, model in models.items():
        _fit(model, x_train, y_train, name)
        validation_probabilities = model.predict_proba(x_validation)[:, 1]
        validation_scores[name] = (
            float(roc_auc_score(y_validation, validation_probabilities))
            if len(np.unique(y_validation)) == 2
            else None
        )

    selected_name = max(
        models,
        key=lambda name: (
            validation_scores[name]
            if validation_scores[name] is not None
            else cross_validation[name]["roc_auc_mean"] or 0.0
        ),
    )
    selected_model = models[selected_name]

    # Refit final candidates on train+validation, then evaluate once on held-out test.
    combined_features = pd.concat([x_train, x_validation], ignore_index=True)
    combined_labels = np.concatenate([y_train, y_validation])
    test_metrics: dict[str, dict[str, Any]] = {}
    for name, model in models.items():
        _fit(model, combined_features, combined_labels, name)
        test_probabilities = model.predict_proba(x_test)[:, 1]
        test_metrics[name] = binary_metrics(y_test, test_probabilities)

    failed_train = combined_labels == 1
    category_labels = data.iloc[np.concatenate([train_indices, validation_indices])][
        "failure_category"
    ].to_numpy()[failed_train]
    category_features = combined_features.loc[failed_train]
    categories_present = sorted(set(category_labels))
    category_model: Pipeline | None = None
    if len(categories_present) >= 2:
        category_model = Pipeline(
            [
                ("preprocess", _preprocessor()),
                (
                    "classifier",
                    LogisticRegression(
                        C=1.0,
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=RANDOM_STATE,
                    ),
                ),
            ]
        )
        category_model.fit(category_features, category_labels)

    test_failed = y_test == 1
    if category_model is not None and test_failed.any():
        category_predictions = category_model.predict(x_test.loc[test_failed])
        category_test_labels = data.iloc[test_indices]["failure_category"].to_numpy()[test_failed]
        category_report = category_metrics(
            category_test_labels, category_predictions, FAILURE_CATEGORIES
        )
    else:
        category_report = {}

    importances = permutation_importance(
        selected_model,
        x_test,
        y_test,
        scoring="roc_auc" if len(np.unique(y_test)) == 2 else "accuracy",
        n_repeats=3,
        random_state=RANDOM_STATE,
    )
    feature_importance = {
        name: float(value)
        for name, value in sorted(
            zip(MODEL_FEATURES, importances.importances_mean, strict=True),
            key=lambda item: item[1],
            reverse=True,
        )
    }

    repository_sets = {
        "train": set(train[GROUP_COLUMN]),
        "validation": set(validation[GROUP_COLUMN]),
        "test": set(test[GROUP_COLUMN]),
    }
    if (
        repository_sets["train"] & repository_sets["validation"]
        or repository_sets["train"] & repository_sets["test"]
        or repository_sets["validation"] & repository_sets["test"]
    ):
        raise RuntimeError("Repository group leakage detected across data splits.")

    report: dict[str, Any] = {
        "dataset_type": DATASET_TYPE,
        "synthetic_data_statement": (
            "This dataset is synthetic and these metrics do not represent real-world performance."
        ),
        "dataset": {
            "size": len(data),
            "repositories": int(data[GROUP_COLUMN].nunique()),
            "class_balance": {
                "succeeded": int((labels == 0).sum()),
                "failed": int((labels == 1).sum()),
            },
            "sha256": hashlib.sha256(data_path.read_bytes()).hexdigest(),
        },
        "schema_version": SCHEMA_VERSION,
        "feature_names": list(MODEL_FEATURES),
        "split": {
            "train_repositories": len(repository_sets["train"]),
            "validation_repositories": len(repository_sets["validation"]),
            "test_repositories": len(repository_sets["test"]),
            "train_rows": len(train),
            "validation_rows": len(validation),
            "test_rows": len(test),
            "test_repository_fraction": len(repository_sets["test"]) / data[GROUP_COLUMN].nunique(),
        },
        "model_versions": {
            "deployrisk": MODEL_VERSION,
            "scikit_learn": sklearn.__version__,
            "python": platform.python_version(),
        },
        "hyperparameters": {
            "dummy": {"strategy": "prior"},
            "logistic_regression": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000},
            "hist_gradient_boosting": {
                "max_iter": 100,
                "max_leaf_nodes": 15,
                "l2_regularization": 1.0,
                "class_imbalance": "balanced sample weights",
            },
            "category_logistic_regression": {
                "C": 1.0,
                "class_weight": "balanced",
                "max_iter": 1000,
            },
        },
        "cross_validation": cross_validation,
        "validation_roc_auc": validation_scores,
        "selected_model": selected_name,
        "models": test_metrics,
        "category_metrics": category_report,
        "feature_importance": feature_importance,
        "known_limitations": [
            "Rows are synthetic and not linked to actual deployment or CI outcomes.",
            (
                "The generator encodes known static-risk relationships, so evaluation may "
                "favor those patterns."
            ),
            (
                "Repository grouping reduces leakage but does not model temporal or "
                "organization-level shifts."
            ),
            "Confidence and calibration apply only to this synthetic distribution.",
        ],
    }
    feature_schema = {
        "schema_version": SCHEMA_VERSION,
        "dataset_type": DATASET_TYPE,
        "model_features": list(MODEL_FEATURES),
        "numeric_features": list(MODEL_FEATURES[:-1]),
        "categorical_features": ["deployment_target"],
        "label": LABEL_COLUMN,
        "group": GROUP_COLUMN,
        "failure_categories": list(FAILURE_CATEGORIES),
    }
    training_metadata = {
        "model_version": MODEL_VERSION,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "dataset_sha256": report["dataset"]["sha256"],
        "dataset_type": DATASET_TYPE,
        "selected_model": selected_name,
        "feature_schema_version": SCHEMA_VERSION,
        "scikit_learn_version": sklearn.__version__,
        "random_state": RANDOM_STATE,
    }
    bundle = {
        "model_version": MODEL_VERSION,
        "failure_model": selected_model,
        "category_model": category_model,
        "feature_schema": feature_schema,
    }
    markdown = render_markdown_report(report)
    save_artifacts(output_dir, bundle, feature_schema, training_metadata, report, markdown)
    return report
