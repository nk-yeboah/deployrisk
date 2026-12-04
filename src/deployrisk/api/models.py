"""Pydantic request and response models for the DeployRisk API."""

from __future__ import annotations

from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator

from deployrisk.config import TargetEnvironment
from deployrisk.schemas import RiskLevel, ScanReport


class RepositoryURLRequest(BaseModel):
    """Request to scan a public HTTPS Git repository."""

    model_config = ConfigDict(extra="forbid")

    repository_url: AnyHttpUrl
    target: TargetEnvironment = TargetEnvironment.PRODUCTION
    include_ml: bool = True

    @field_validator("repository_url")
    @classmethod
    def require_https_without_credentials(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        """Require HTTPS and disallow credentials embedded in a repository URL."""
        if value.scheme != "https" or value.username is not None or value.password is not None:
            raise ValueError("repository_url must use HTTPS and must not contain credentials.")
        return value


class HealthResponse(BaseModel):
    """Non-sensitive service capability summary."""

    status: str
    app_version: str
    model_available: bool
    rule_engine_available: bool


class ScanHistoryItem(BaseModel):
    """Safe summary of a scan retained in API history."""

    scan_id: str
    timestamp: datetime
    target: str
    risk_score: float
    risk_level: RiskLevel
    request_id: str


class ScanHistoryPage(BaseModel):
    """Paginated scan-history response."""

    scans: list[ScanHistoryItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)


class ErrorDetail(BaseModel):
    """Structured API error body."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Structured API error response."""

    error: ErrorDetail
    request_id: str


class ScanResponse(ScanReport):
    """The existing report schema returned by the scan endpoint."""
