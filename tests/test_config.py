"""Unit tests for DeployRisk configuration models and loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from deployrisk.config import (
    DeployRiskConfig,
    RiskThresholds,
    TargetEnvironment,
    load_config,
)
from deployrisk.schemas import RiskLevel


def test_default_config_is_offline_and_production() -> None:
    cfg = DeployRiskConfig()
    assert cfg.scan.offline is True
    assert cfg.scan.target == TargetEnvironment.PRODUCTION
    assert cfg.scan.github_token is None


def test_risk_thresholds_classification() -> None:
    thresholds = RiskThresholds()
    assert thresholds.classify(0.0) == RiskLevel.LOW
    assert thresholds.classify(24.9) == RiskLevel.LOW
    assert thresholds.classify(25.0) == RiskLevel.MEDIUM
    assert thresholds.classify(49.9) == RiskLevel.MEDIUM
    assert thresholds.classify(50.0) == RiskLevel.HIGH
    assert thresholds.classify(74.9) == RiskLevel.HIGH
    assert thresholds.classify(75.0) == RiskLevel.CRITICAL
    assert thresholds.classify(100.0) == RiskLevel.CRITICAL


def test_risk_thresholds_reject_invalid_ordering() -> None:
    with pytest.raises(ValidationError):
        RiskThresholds(low_max=60.0, medium_max=50.0, high_max=80.0)


def test_github_token_is_not_exposed_in_repr() -> None:
    cfg = load_config()
    cfg_with_token = cfg.model_copy(
        update={
            "scan": cfg.scan.model_copy(update={"github_token": "ghp_super_secret_token_123"})
        }
    )
    # SecretStr masks the value in repr/str
    assert "ghp_super_secret_token_123" not in repr(cfg_with_token)


def test_load_config_from_json_and_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_file = tmp_path / "deployrisk.json"
    config_file.write_text(
        json.dumps({"scan": {"target": "development", "max_commits": 10}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("DEPLOYRISK_TARGET", "staging")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test_env_token")

    cfg = load_config(config_file)
    assert cfg.scan.target == TargetEnvironment.STAGING
    assert cfg.scan.max_commits == 10
    assert cfg.scan.github_token is not None
    assert cfg.scan.github_token.get_secret_value() == "ghp_test_env_token"
    assert "ghp_test_env_token" not in repr(cfg)


def test_load_config_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "nonexistent.json")
