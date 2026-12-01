"""Configuration models and dependency-injection helpers for DeployRisk."""

from __future__ import annotations

import json
import os
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr, model_validator

from deployrisk.schemas import RiskLevel


class TargetEnvironment(str, Enum):
    """Target deployment environment for a repository scan."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class RiskThresholds(BaseModel):
    """Score boundaries mapping a 0-100 risk score to a RiskLevel."""

    low_max: float = Field(default=24.9, ge=0.0, le=100.0)
    medium_max: float = Field(default=49.9, ge=0.0, le=100.0)
    high_max: float = Field(default=74.9, ge=0.0, le=100.0)

    @model_validator(mode="after")
    def validate_ordering(self) -> RiskThresholds:
        """Ensure threshold boundaries are strictly increasing."""
        if not (self.low_max < self.medium_max < self.high_max):
            raise ValueError(
                "RiskThresholds must satisfy low_max < medium_max < high_max."
            )
        return self

    def classify(self, score: float) -> RiskLevel:
        """Map a numeric risk score (0-100) to a categorical RiskLevel."""
        if score <= self.low_max:
            return RiskLevel.LOW
        if score <= self.medium_max:
            return RiskLevel.MEDIUM
        if score <= self.high_max:
            return RiskLevel.HIGH
        return RiskLevel.CRITICAL


class ScanConfig(BaseModel):
    """Settings controlling repository scanning and optional GitHub API enrichment."""

    target: TargetEnvironment = Field(default=TargetEnvironment.PRODUCTION)
    max_commits: int = Field(default=20, ge=1, le=200)
    max_files: int = Field(default=5000, ge=1, le=100_000)
    max_file_size_bytes: int = Field(default=1_048_576, ge=1024, le=50_000_000)
    github_token: SecretStr | None = Field(
        default=None,
        repr=False,
        description="Optional GitHub token for prior CI run lookups. Never logged.",
    )
    github_repo: str | None = Field(
        default=None,
        description="Optional owner/repo slug for GitHub Actions history.",
    )
    offline: bool = Field(
        default=True,
        description="When True, never perform network calls during scanning.",
    )


class ModelConfig(BaseModel):
    """Settings for ML model training, loading, and artifact paths."""

    model_dir: Path = Field(default=Path("models"))
    default_model_name: str = Field(default="deployrisk_model.joblib")
    schema_file_name: str = Field(default="feature_schema.json")
    eval_report_name: str = Field(default="evaluation_report.json")
    random_state: int = Field(default=42, ge=0)


class StorageConfig(BaseModel):
    """Settings for local SQLite scan history persistence."""

    db_path: Path = Field(default=Path("deployrisk_history.db"))


class DeployRiskConfig(BaseModel):
    """Top-level configuration container injected across DeployRisk components."""

    scan: ScanConfig = Field(default_factory=ScanConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    thresholds: RiskThresholds = Field(default_factory=RiskThresholds)


def load_config(config_path: Path | None = None) -> DeployRiskConfig:
    """Build a DeployRiskConfig from an optional JSON file and environment variables.

    Environment variables (optional):
      - DEPLOYRISK_TARGET: development | staging | production
      - DEPLOYRISK_DB_PATH: path to SQLite history database
      - DEPLOYRISK_MODEL_DIR: directory containing trained model artifacts
      - GITHUB_TOKEN: optional token for prior CI run enrichment (stored as SecretStr)
    """
    data: dict = {}
    if config_path is not None:
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        data = json.loads(config_path.read_text(encoding="utf-8"))

    config = DeployRiskConfig.model_validate(data)

    env_target = os.environ.get("DEPLOYRISK_TARGET")
    if env_target:
        config.scan.target = TargetEnvironment(env_target.lower())

    env_db = os.environ.get("DEPLOYRISK_DB_PATH")
    if env_db:
        config.storage.db_path = Path(env_db)

    env_model_dir = os.environ.get("DEPLOYRISK_MODEL_DIR")
    if env_model_dir:
        config.model.model_dir = Path(env_model_dir)

    env_token = os.environ.get("GITHUB_TOKEN")
    if env_token and config.scan.github_token is None:
        config.scan.github_token = SecretStr(env_token)

    return config
