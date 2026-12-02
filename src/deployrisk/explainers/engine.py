"""Explanation engine combining static check findings into probabilistic ScanReports."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import (
    CategoryProbability,
    ConfidenceLevel,
    FailureCategory,
    Remediation,
    RiskFactor,
    ScanReport,
    Severity,
)

_SEVERITY_TO_PRIORITY: dict[Severity, int] = {
    Severity.CRITICAL: 1,
    Severity.HIGH: 2,
    Severity.MEDIUM: 3,
    Severity.LOW: 4,
    Severity.INFO: 5,
}

# Target multipliers reflect stricter operational blast radius in staging/production.
_TARGET_MULTIPLIERS: dict[TargetEnvironment, float] = {
    TargetEnvironment.PRODUCTION: 1.0,
    TargetEnvironment.STAGING: 0.9,
    TargetEnvironment.DEVELOPMENT: 0.7,
}


class ExplanationEngine:
    """Combines static check results into a transparent, probabilistic ScanReport."""

    def explain(
        self,
        check_results: list[CheckResult],
        snapshot: RepositorySnapshot,
        config: DeployRiskConfig,
        scan_id: str | None = None,
    ) -> ScanReport:
        """Build a `ScanReport` from triggered `CheckResult` findings.

        Scoring formula:
          - Sum `weight` across all triggered checks.
          - Apply the target environment multiplier (production=1.0, staging=0.9,
            development=0.7) and clamp to [0.0, 100.0].
          - Map to LOW (<=24.9), MEDIUM (<=49.9), HIGH (<=74.9), CRITICAL (>74.9).
        """
        ordered = sorted(check_results, key=lambda c: (-c.weight, c.id))
        multiplier = _TARGET_MULTIPLIERS[config.scan.target]
        raw_total = sum(c.weight for c in ordered) * multiplier
        risk_score = round(min(100.0, max(0.0, raw_total)), 2)
        risk_level = config.thresholds.classify(risk_score)

        top_factors: list[RiskFactor] = []
        for chk in ordered[:5]:
            evidence_suffix = (
                f" Evidence: {'; '.join(chk.evidence[:3])}."
                if chk.evidence
                else ""
            )
            top_factors.append(
                RiskFactor(
                    check_id=chk.id,
                    title=chk.title,
                    category=chk.category,
                    severity=chk.severity,
                    contribution=round(min(100.0, chk.weight * multiplier), 2),
                    explanation=f"{chk.description}{evidence_suffix}",
                    file_path=chk.file_path,
                    line_number=chk.line_number,
                )
            )

        recommendations: list[Remediation] = [
            Remediation(
                check_id=chk.id,
                priority=_SEVERITY_TO_PRIORITY[chk.severity],
                action=chk.remediation,
                rationale=chk.description,
                category=chk.category,
            )
            for chk in ordered[:5]
        ]

        # Category probability distribution
        cat_totals: dict[FailureCategory, float] = {cat: 0.01 for cat in FailureCategory}
        for chk in ordered:
            cat_totals[chk.category] += chk.weight
        total_weight = sum(cat_totals.values())
        category_probs = sorted(
            [
                CategoryProbability(category=cat, probability=round(w / total_weight, 4))
                for cat, w in cat_totals.items()
            ],
            key=lambda cp: cp.probability,
            reverse=True,
        )
        predicted_category = category_probs[0].category if ordered else None

        # Evidence-based confidence calculation
        parsed = snapshot.parsed
        signal_families = [
            bool(parsed.dependencies or parsed.lockfiles),
            bool(parsed.env_vars or parsed.compose_files),
            bool(parsed.dockerfiles),
            bool(parsed.workflows),
            bool(parsed.migrations or parsed.has_alembic_setup),
        ]
        data_coverage = round(sum(1 for present in signal_families if present) / 5.0, 2)
        has_git = snapshot.git_metadata.is_git_repo

        if data_coverage >= 0.6:
            confidence = ConfidenceLevel.HIGH
            confidence_reason = (
                f"High signal coverage ({data_coverage:.0%} of deployment artifact families present"
                f"{', plus Git history' if has_git else ''})."
            )
        elif data_coverage >= 0.4:
            confidence = ConfidenceLevel.MEDIUM
            confidence_reason = (
                f"Moderate signal coverage ({data_coverage:.0%} of deployment artifact families present)."
            )
        else:
            confidence = ConfidenceLevel.LOW
            confidence_reason = (
                f"Low signal coverage ({data_coverage:.0%}); few deployment configuration files found."
            )

        return ScanReport(
            scan_id=scan_id or f"scan-{uuid.uuid4().hex[:12]}",
            timestamp=datetime.now(UTC),
            repo_path=snapshot.repo_path,
            target=config.scan.target.value,
            risk_score=risk_score,
            risk_level=risk_level,
            predicted_category=predicted_category,
            category_probabilities=category_probs,
            top_risk_factors=top_factors,
            recommendations=recommendations,
            confidence=confidence,
            confidence_reason=confidence_reason,
            data_coverage=data_coverage,
            model_version="static-rules-v1",
        )
