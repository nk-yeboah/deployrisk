"""Unit tests for DeployRisk Pydantic output schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from deployrisk.schemas import (
    CategoryProbability,
    ConfidenceLevel,
    FailureCategory,
    Remediation,
    RiskFactor,
    RiskLevel,
    ScanReport,
    Severity,
)


def test_scan_report_serialization_roundtrip() -> None:
    report = ScanReport(
        scan_id="scan-001",
        repo_path="tests/fixtures/clean_fastapi",
        target="staging",
        risk_score=12.5,
        risk_level=RiskLevel.LOW,
        predicted_category=FailureCategory.CONFIGURATION,
        category_probabilities=[
            CategoryProbability(category=FailureCategory.CONFIGURATION, probability=0.55),
            CategoryProbability(category=FailureCategory.DEPENDENCY, probability=0.45),
        ],
        top_risk_factors=[
            RiskFactor(
                check_id="DEP-001",
                title="Unpinned dependency",
                category=FailureCategory.DEPENDENCY,
                severity=Severity.LOW,
                contribution=8.0,
                explanation="Package 'uvicorn' has no upper version bound.",
                file_path="requirements.txt",
                line_number=3,
            )
        ],
        recommendations=[
            Remediation(
                check_id="DEP-001",
                priority=2,
                action="Pin uvicorn to >=0.30,<1.0 in requirements.txt.",
                rationale="Prevents unexpected breaking upgrades during deployment.",
                category=FailureCategory.DEPENDENCY,
            )
        ],
        confidence=ConfidenceLevel.HIGH,
        confidence_reason="All expected configuration and dependency files were present.",
        data_coverage=0.85,
    )

    payload = report.model_dump_json()
    restored = ScanReport.model_validate_json(payload)
    assert restored.scan_id == "scan-001"
    assert restored.risk_level == RiskLevel.LOW
    assert restored.predicted_category == FailureCategory.CONFIGURATION
    assert "probabilistic" in restored.disclaimer.lower()


def test_risk_score_bounds_enforced() -> None:
    with pytest.raises(ValidationError):
        ScanReport(
            scan_id="bad",
            repo_path=".",
            risk_score=105.0,
            risk_level=RiskLevel.CRITICAL,
            confidence=ConfidenceLevel.LOW,
        )
