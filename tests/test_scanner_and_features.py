"""Unit and integration tests for RepositoryScanner and FeatureExtractor."""

from __future__ import annotations

from pathlib import Path

import pytest

from deployrisk.config import ScanConfig
from deployrisk.features import FEATURE_NAMES, FeatureExtractor
from deployrisk.scanner import RepositoryScanner
from deployrisk.scanner.models import MigrationInfo, ParsedRepoData, RepositorySnapshot

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_scanner_ignores_excluded_directories(tmp_path: Path) -> None:
    for ignored in (
        ".git",
        ".venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        ".pytest_cache",
    ):
        d = tmp_path / ignored
        d.mkdir()
        (d / "ignored_file.py").write_text("x = 1\n", encoding="utf-8")

    (tmp_path / "requirements.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")

    scanner = RepositoryScanner()
    snapshot = scanner.scan(tmp_path)
    rel_paths = [f.relative_path for f in snapshot.files]
    assert rel_paths == ["requirements.txt"]


def test_scanner_respects_max_file_size_and_max_files(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("fastapi==0.115.0\n" * 200, encoding="utf-8")
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "z.txt").write_text("world", encoding="utf-8")

    cfg = ScanConfig(max_file_size_bytes=1024, max_files=2)
    scanner = RepositoryScanner(config=cfg)
    snapshot = scanner.scan(tmp_path)

    assert snapshot.total_files_scanned == 2
    assert snapshot.skipped_files >= 1
    req_entry = next(f for f in snapshot.files if f.relative_path == "requirements.txt")
    assert req_entry.is_truncated is True
    assert snapshot.parsed.dependencies == []


def test_scanner_missing_path_raises(tmp_path: Path) -> None:
    scanner = RepositoryScanner()
    with pytest.raises(FileNotFoundError):
        scanner.scan(tmp_path / "does_not_exist")


def test_clean_fastapi_fixture_features() -> None:
    scanner = RepositoryScanner()
    snapshot = scanner.scan(FIXTURES_DIR / "clean_fastapi")
    features = FeatureExtractor().extract(snapshot)
    f_dict = features.to_dict()

    assert tuple(f_dict.keys()) == FEATURE_NAMES
    assert f_dict["dependency_count"] == 3
    assert f_dict["unpinned_dependency_count"] == 0
    assert f_dict["has_lockfile"] == 1
    assert f_dict["missing_env_var_count"] == 0
    assert f_dict["dockerfile_risk_count"] == 0
    assert f_dict["unpinned_base_image"] == 0
    assert f_dict["runs_as_root"] == 0
    assert f_dict["has_healthcheck"] == 1
    assert f_dict["has_dockerignore"] == 1
    assert f_dict["workflow_count"] == 1
    assert f_dict["workflow_has_tests"] == 1
    assert f_dict["workflow_has_dependency_caching"] == 1
    assert f_dict["migration_count"] == 1
    assert f_dict["unapplied_or_risky_migration_count"] == 0
    assert f_dict["destructive_migration_count"] == 0


def test_risky_app_fixture_features() -> None:
    scanner = RepositoryScanner()
    snapshot = scanner.scan(FIXTURES_DIR / "risky_app")
    features = FeatureExtractor().extract(snapshot)
    f_dict = features.to_dict()

    assert f_dict["dependency_count"] == 3
    assert f_dict["unpinned_dependency_count"] == 2
    assert f_dict["broad_version_constraint_count"] == 1
    assert f_dict["has_lockfile"] == 0
    assert f_dict["missing_env_var_count"] == 2
    assert f_dict["unpinned_base_image"] == 1
    assert f_dict["runs_as_root"] == 1
    assert f_dict["has_healthcheck"] == 0
    assert f_dict["has_dockerignore"] == 0
    assert f_dict["workflow_has_tests"] == 0
    assert f_dict["workflow_has_dependency_caching"] == 0
    assert f_dict["migration_count"] == 2
    assert f_dict["unapplied_or_risky_migration_count"] >= 1
    assert f_dict["unapplied_or_risky_migration_count"] <= f_dict["migration_count"]
    assert f_dict["destructive_migration_count"] == 1


def test_migration_features_count_distinct_files_once() -> None:
    migration = MigrationInfo(
        file_path="alembic/versions/0002.py",
        revision="0002",
        down_revision="missing",
        has_upgrade=True,
        has_downgrade=False,
        destructive_operations=["op.drop_table"],
    )
    snapshot = RepositorySnapshot(
        repo_path="synthetic://fixture",
        parsed=ParsedRepoData(
            migrations=[migration, migration],
            risky_migration_file_count=1,
        ),
    )
    features = FeatureExtractor().extract(snapshot).to_dict()
    assert features["migration_count"] == 1
    assert features["unapplied_or_risky_migration_count"] == 1
    assert features["destructive_migration_count"] == 1
