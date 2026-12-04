"""Deterministic, explicitly synthetic repository-snapshot dataset generation."""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

from deployrisk.checks import CheckRunner
from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.features.extractor import FeatureExtractor
from deployrisk.models.dataset import (
    DATASET_TYPE,
    FAILURE_CATEGORIES,
    MODEL_FEATURES,
    SCHEMA_VERSION,
    TARGETS,
)
from deployrisk.scanner.models import (
    DependencySpec,
    DockerfileInfo,
    EnvVarSpec,
    GitMetadata,
    LockfileInfo,
    MigrationInfo,
    ParsedRepoData,
    RepositorySnapshot,
    WorkflowInfo,
)
from deployrisk.scanner.parsers import compute_risky_migration_file_count
from deployrisk.schemas import FailureCategory

_CATEGORY_TO_CHECK_CATEGORY = {
    FailureCategory.DEPENDENCY: "dependency",
    FailureCategory.CONFIGURATION: "configuration",
    FailureCategory.DOCKER: "docker",
    FailureCategory.CI_WORKFLOW: "ci_workflow",
    FailureCategory.DATABASE_MIGRATION: "database_migration",
    FailureCategory.TEST_BUILD: "test_build",
}


def _snapshot(rng: random.Random, target: str) -> RepositorySnapshot:
    """Construct parsed repository signals which the production extractor consumes."""
    dependency_count = rng.randint(2, 14)
    unpinned_count = sum(rng.random() < 0.24 for _ in range(dependency_count))
    broad_count = sum(rng.random() < 0.12 for _ in range(dependency_count))
    has_lockfile = rng.random() < 0.68
    env_count = rng.randint(1, 8)
    missing_env_count = sum(rng.random() < 0.14 for _ in range(env_count))
    has_docker = rng.random() < 0.55
    unpinned_docker = has_docker and rng.random() < 0.30
    root_container = has_docker and rng.random() < 0.30
    has_healthcheck = has_docker and rng.random() < 0.65
    has_dockerignore = rng.random() < 0.72
    workflow_count = rng.randint(0, 3)
    has_tests = workflow_count > 0 and rng.random() < 0.70
    has_caching = workflow_count > 0 and rng.random() < 0.55
    migration_count = rng.randint(0, 4)
    destructive_count = sum(rng.random() < 0.12 for _ in range(migration_count))
    broken_migration = migration_count > 1 and rng.random() < 0.12
    recent_changes = rng.randint(0, 10)
    infra_changes = sum(rng.random() < 0.22 for _ in range(recent_changes))
    commits = rng.randint(0, 8)

    dependencies = [
        DependencySpec(
            name=f"synthetic-package-{index}",
            specifier="" if index < unpinned_count else ">=1.0,<2.0",
            source_file="requirements.txt",
            is_unpinned=index < unpinned_count,
            is_broad_constraint=index < broad_count,
        )
        for index in range(dependency_count)
    ]
    env_vars = [
        EnvVarSpec(
            name=f"SYNTHETIC_ENV_{index}",
            has_default=index >= missing_env_count,
            is_empty_default=index < missing_env_count,
            source_file=".env.example",
        )
        for index in range(env_count)
    ]
    dockerfiles = (
        [
            DockerfileInfo(
                file_path="Dockerfile",
                base_images=["python:latest" if unpinned_docker else "python:3.12-slim"],
                unpinned_base_images=["python:latest"] if unpinned_docker else [],
                has_user_directive=not root_container,
                runs_as_root=root_container,
                has_healthcheck=has_healthcheck,
                risk_count=int(unpinned_docker) + int(root_container),
            )
        ]
        if has_docker
        else []
    )
    workflows = [
        WorkflowInfo(
            file_path=f".github/workflows/ci-{index}.yml",
            has_test_job=has_tests if index == 0 else False,
            has_dependency_caching=has_caching if index == 0 else False,
        )
        for index in range(workflow_count)
    ]
    migrations = [
        MigrationInfo(
            file_path=f"alembic/versions/{index}.py",
            revision=str(index),
            down_revision=(
                "missing-parent"
                if broken_migration and index == 1
                else str(index - 1)
                if index
                else None
            ),
            has_upgrade=True,
            is_empty_upgrade=False,
            has_downgrade=not (broken_migration and index == 0),
            is_empty_downgrade=broken_migration and index == 0,
            destructive_operations=["drop_column"] if index < destructive_count else [],
        )
        for index in range(migration_count)
    ]
    return RepositorySnapshot(
        repo_path="synthetic://repository",
        has_dockerignore=has_dockerignore,
        git_metadata=GitMetadata(
            recent_commit_count=commits,
            recent_changed_files=[f"change-{index}.py" for index in range(recent_changes)],
            infra_file_changes=[f"infra-{index}.yml" for index in range(infra_changes)],
        ),
        parsed=ParsedRepoData(
            dependencies=dependencies,
            lockfiles=(
                [LockfileInfo(file_path="uv.lock", lock_type="uv", is_valid=True)]
                if has_lockfile
                else []
            ),
            env_vars=env_vars,
            dockerfiles=dockerfiles,
            workflows=workflows,
            migrations=migrations,
            risky_migration_file_count=compute_risky_migration_file_count(migrations),
        ),
    )


def _failure_probabilities(
    check_results: Sequence[CheckResult], features: dict[str, int], target: str
) -> dict[str, float]:
    scores = dict.fromkeys(FAILURE_CATEGORIES, 0.10)
    for result in check_results:
        category = _CATEGORY_TO_CHECK_CATEGORY.get(result.category)
        if category is not None:
            scores[category] += float(result.weight) / 18.0
    scores["configuration"] += features["missing_env_var_count"] * 0.18
    scores["dependency"] += (
        features["unpinned_dependency_count"] * 0.14 + (1 - features["has_lockfile"]) * 0.75
    )
    scores["docker"] += features["unpinned_base_image"] * 0.75 + features["runs_as_root"] * 0.55
    scores["test_build"] += (1 - features["workflow_has_tests"]) * 0.55
    scores["database_migration"] += features["destructive_migration_count"] * 0.45
    infra_factor = min(features["infra_file_change_count"], 5) * 0.035
    scores = {name: score + infra_factor for name, score in scores.items()}
    if target == "production":
        scores = {name: score * 1.10 for name, score in scores.items()}
    total = sum(scores.values())
    # Keep every category represented while retaining the static-signal ranking.
    return {name: 0.5 / len(scores) + 0.5 * score / total for name, score in scores.items()}


def generate_synthetic_dataset(
    output: Path,
    samples: int = 5000,
    seed: int = 42,
    failure_rate: float = 0.35,
    repositories: int = 2000,
) -> tuple[pd.DataFrame, Path]:
    """Generate a deterministic CSV and companion metadata file."""
    if samples < 1:
        raise ValueError("samples must be at least 1.")
    if repositories < 1 or repositories > samples:
        raise ValueError("repositories must be between 1 and samples.")
    if not 0.0 < failure_rate < 1.0:
        raise ValueError("failure_rate must be greater than 0 and less than 1.")

    rng = random.Random(seed)
    numpy_rng = np.random.default_rng(seed)
    repository_assignments = list(range(repositories))
    repository_assignments.extend(
        rng.randrange(repositories) for _ in range(samples - repositories)
    )
    rng.shuffle(repository_assignments)
    rows: list[dict] = []
    probabilities: list[float] = []
    categories: list[str] = []
    for index in range(samples):
        target = rng.choice(TARGETS)
        snapshot = _snapshot(rng, target)
        feature_set = FeatureExtractor().extract(snapshot)
        features = feature_set.to_dict()
        checks = CheckRunner().run(
            snapshot,
            DeployRiskConfig(scan={"target": TargetEnvironment(target)}),
        )
        category_probabilities = _failure_probabilities(checks, features, target)
        target_category = str(
            numpy_rng.choice(
                list(category_probabilities),
                p=list(category_probabilities.values()),
            )
        )
        categories.append(target_category)
        latent = (
            1.0 * features["missing_env_var_count"]
            + 0.85 * features["unpinned_dependency_count"]
            + 0.65 * (1 - features["has_lockfile"])
            + 0.85 * features["unpinned_base_image"]
            + 0.7 * features["runs_as_root"]
            + 0.8 * (1 - features["workflow_has_tests"])
            + 0.8 * features["destructive_migration_count"]
            + 0.18 * features["infra_file_change_count"]
            + (0.12 if target == "production" else 0.0)
            + rng.gauss(0, 1.0)
        )
        probabilities.append(latent)
        rows.append(
            {
                "repository_id": f"repo-{repository_assignments[index]:05d}",
                "snapshot_id": f"snapshot-{index:07d}",
                **features,
                "deployment_target": target,
            }
        )

    # Calibrate the intercept to the requested expected failure rate while preserving
    # the feature-linked ranking and a small stochastic label-noise component.
    low, high = -20.0, 20.0
    for _ in range(60):
        midpoint = (low + high) / 2
        mean = sum(1 / (1 + math.exp(-(value + midpoint))) for value in probabilities) / samples
        if mean < failure_rate:
            low = midpoint
        else:
            high = midpoint
    intercept = (low + high) / 2
    for row, latent, category in zip(rows, probabilities, categories, strict=True):
        probability = 1 / (1 + math.exp(-(latent + intercept)))
        failed = int(rng.random() < probability)
        row["deployment_failed"] = failed
        row["failure_category"] = category if failed else None

    frame = pd.DataFrame(rows)
    frame = frame[
        ["repository_id", "snapshot_id", *MODEL_FEATURES, "deployment_failed", "failure_category"]
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False, lineterminator="\n")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    metadata_path = output.with_suffix(output.suffix + ".metadata.json")
    metadata = {
        "dataset_type": DATASET_TYPE,
        "synthetic": True,
        "schema_version": SCHEMA_VERSION,
        "generator": "deployrisk.models.synthetic_generator",
        "generator_version": "1.2.0",
        "configuration": {
            "samples": samples,
            "seed": seed,
            "requested_failure_rate": failure_rate,
            "repositories": repositories,
            "category_sampling_uniform_mixture": 0.5,
        },
        "failure_categories": list(FAILURE_CATEGORIES),
        "dataset_sha256": digest,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return frame, metadata_path
