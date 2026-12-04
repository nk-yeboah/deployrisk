"""Pydantic output schemas for DeployRisk risk reports and explanations."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, Field


class RiskLevel(str, Enum):
    """Categorical deployment risk levels derived from the 0-100 risk score."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class FailureCategory(str, Enum):
    """Predicted primary failure category for a deployment."""

    DEPENDENCY = "dependency"
    CONFIGURATION = "configuration"
    DOCKER = "docker"
    CI_WORKFLOW = "ci_workflow"
    DATABASE_MIGRATION = "database_migration"
    TEST_BUILD = "test_build"


class ConfidenceLevel(str, Enum):
    """Confidence in the prediction based on repository data coverage and model uncertainty."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class Severity(str, Enum):
    """Severity of an individual static or behavioral risk finding."""

    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskFactor(BaseModel):
    """A single contributing risk factor with human-readable explanation."""

    check_id: str = Field(description="Unique identifier of the rule or signal.")
    title: str = Field(description="Short human-readable summary of the risk factor.")
    category: FailureCategory = Field(description="Failure category associated with this risk.")
    severity: Severity = Field(description="Severity rating of this finding.")
    contribution: float = Field(
        ge=0.0,
        le=100.0,
        description="Estimated contribution (0-100 points) to the overall risk score.",
    )
    explanation: str = Field(description="Clear explanation of why this increases deployment risk.")
    file_path: str | None = Field(
        default=None,
        description="Relative repository file path where the signal was detected, if applicable.",
    )
    line_number: int | None = Field(
        default=None,
        ge=1,
        description="1-based line number in the file where the issue was found, if applicable.",
    )


class Remediation(BaseModel):
    """Concrete, actionable remediation recommendation."""

    check_id: str = Field(description="Identifier of the risk factor this fix addresses.")
    priority: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Remediation priority (1 = highest urgency, 5 = lowest).",
    )
    action: str = Field(description="Specific action the developer should take.")
    rationale: str = Field(description="Why this change reduces deployment failure risk.")
    category: FailureCategory = Field(description="Failure category addressed by this fix.")


class CategoryProbability(BaseModel):
    """Predicted probability for a specific failure category."""

    category: FailureCategory
    probability: float = Field(ge=0.0, le=1.0)


class ScanReport(BaseModel):
    """Complete probabilistic deployment-risk report for a repository scan."""

    scan_id: str = Field(description="Unique identifier for this scan.")
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="UTC timestamp when the scan completed.",
    )
    repo_path: str = Field(description="Path or identifier of the scanned repository.")
    target: str = Field(default="production", description="Target deployment environment.")
    risk_score: float = Field(
        ge=0.0,
        le=100.0,
        description="Probabilistic deployment risk score from 0 (lowest) to 100 (highest).",
    )
    risk_level: RiskLevel = Field(description="Categorical risk level.")
    predicted_category: FailureCategory | None = Field(
        default=None,
        description="Most likely failure category if a failure occurs.",
    )
    category_probabilities: list[CategoryProbability] = Field(
        default_factory=list,
        description="Heuristic category evidence distribution across failure categories.",
    )
    category_evidence_note: str = Field(
        default="Heuristic category evidence derived from triggered checks (not ML probabilities).",
        description="Clarifies how category_probabilities were computed.",
    )
    top_risk_factors: list[RiskFactor] = Field(
        default_factory=list,
        description="Top contributing risk factors ordered by impact.",
    )
    recommendations: list[Remediation] = Field(
        default_factory=list,
        description="Concrete, actionable remediation steps.",
    )
    confidence: ConfidenceLevel = Field(
        default=ConfidenceLevel.MEDIUM,
        description="Confidence level based on available signals and model uncertainty.",
    )
    confidence_reason: str = Field(
        default="",
        description="Explanation of why the confidence level was assigned.",
    )
    data_coverage: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Fraction of expected deployment signal sources present in the repository.",
    )
    disclaimer: str = Field(
        default=(
            "This report estimates probabilistic deployment risk from static repository signals "
            "and historical patterns. It does not guarantee deployment success or failure."
        ),
        description="Probabilistic disclaimer.",
    )
    model_version: str | None = Field(
        default=None,
        description="Version or type of ML model used alongside static checks, if any.",
    )
    ml_enabled: bool | None = Field(
        default=None,
        description="Whether an opt-in machine-learning assessment was included.",
    )
    ml_model_version: str | None = Field(default=None)
    ml_failure_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    ml_predicted_failure: bool | None = Field(default=None)
    ml_predicted_category: FailureCategory | None = Field(default=None)
    ml_category_probabilities: dict[str, float] | None = Field(default=None)
    ml_confidence: ConfidenceLevel | None = Field(default=None)
    ml_confidence_reason: str | None = Field(default=None)
    ml_feature_values: dict[str, int | float | str] | None = Field(default=None)
    ml_model_available: bool | None = Field(default=None)
    ml_assessment_note: str | None = Field(default=None)
