"""Base models and protocol for independent static deployment-risk checks."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field

from deployrisk.config import DeployRiskConfig
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity


class CheckResult(BaseModel):
    """Structured output produced by a single static deployment-risk check."""

    id: str = Field(description="Unique check identifier, e.g. DEP-001.")
    title: str = Field(description="Short human-readable summary of the finding.")
    category: FailureCategory = Field(description="Deployment failure category.")
    severity: Severity = Field(description="Finding severity rating.")
    description: str = Field(description="Detailed explanation of why this poses a risk.")
    evidence: list[str] = Field(
        default_factory=list,
        description="Concrete non-secret evidence observed in the repository.",
    )
    remediation: str = Field(description="Actionable remediation instruction.")
    weight: float = Field(
        ge=0.0,
        le=100.0,
        description="Risk score weight (0-100) contributed when triggered.",
    )
    file_path: str | None = Field(
        default=None,
        description="Primary relative file path associated with the finding.",
    )
    line_number: int | None = Field(
        default=None,
        ge=1,
        description="Optional 1-based line number.",
    )


class RiskCheck(Protocol):
    """Protocol implemented by every independent static risk check."""

    check_id: str

    def evaluate(
        self,
        snapshot: RepositorySnapshot,
        config: DeployRiskConfig,
    ) -> list[CheckResult]:
        """Evaluate `snapshot` under `config` and return any triggered CheckResults."""
        ...
