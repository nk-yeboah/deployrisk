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

_SEVERITY_CATEGORY_MULTIPLIER: dict[Severity, float] = {
    Severity.CRITICAL: 1.5,
    Severity.HIGH: 1.25,
    Severity.MEDIUM: 1.0,
    Severity.LOW: 0.75,
    Severity.INFO: 0.5,
}

# Target multipliers reflect stricter operational blast radius in staging/production.
_TARGET_MULTIPLIERS: dict[TargetEnvironment, float] = {
    TargetEnvironment.PRODUCTION: 1.0,
    TargetEnvironment.STAGING: 0.9,
    TargetEnvironment.DEVELOPMENT: 0.7,
}

# Reserve 100.0 for future verified historical deployment-failure signals.
MAX_RULE_BASED_SCORE = 95.0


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
            development=0.7) and cap at 95.0 (reserving 100.0 for verified historical
            failure signals).
          - Map to LOW (<=24.9), MEDIUM (<=49.9), HIGH (<=74.9), CRITICAL (>74.9).
        """
        ordered = sorted(check_results, key=lambda c: (-c.weight, c.id))
        multiplier = _TARGET_MULTIPLIERS[config.scan.target]
        raw_total = sum(c.weight for c in ordered) * multiplier
        risk_score = round(min(MAX_RULE_BASED_SCORE, max(0.0, raw_total)), 2)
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
                    contribution=round(min(MAX_RULE_BASED_SCORE, chk.weight * multiplier), 2),
                    explanation=f"{chk.description}{evidence_suffix}",
                    file_path=chk.file_path,
                    line_number=chk.line_number,
                )
            )

        # Deduplicate recommendations by check_id and normalized action text
        recommendations: list[Remediation] = []
        seen_keys: set[tuple[str, str]] = set()
        for chk in ordered:
            key = (chk.id, chk.remediation.strip().lower())
            if key in seen_keys:
                continue
            seen_keys.add(key)
            recommendations.append(
                Remediation(
                    check_id=chk.id,
                    priority=_SEVERITY_TO_PRIORITY[chk.severity],
                    action=chk.remediation,
                    rationale=chk.description,
                    category=chk.category,
                )
            )
            if len(recommendations) >= 5:
                break

        # Heuristic category evidence distribution
        if not ordered:
            category_probs = [
                CategoryProbability(category=cat, probability=0.0)
                for cat in FailureCategory
            ]
            predicted_category = None
            category_note = "No deployment-failure category evidence detected."
        else:
            cat_weights: dict[FailureCategory, float] = {cat: 0.0 for cat in FailureCategory}
            cat_counts: dict[FailureCategory, int] = {cat: 0 for cat in FailureCategory}
            for chk in ordered:
                sev_mult = _SEVERITY_CATEGORY_MULTIPLIER[chk.severity]
                cat_weights[chk.category] += chk.weight * sev_mult
                cat_counts[chk.category] += 1
            # Incorporate number of triggered checks per category
            cat_scores = {
                cat: cat_weights[cat] * (1.0 + 0.1 * cat_counts[cat])
                for cat in FailureCategory
            }
            total_weight = sum(cat_scores.values()) or 1.0
            category_probs = sorted(
                [
                    CategoryProbability(category=cat, probability=round(w / total_weight, 4))
                    for cat, w in cat_scores.items()
                ],
                key=lambda cp: cp.probability,
                reverse=True,
            )
            predicted_category = category_probs[0].category
            category_note = (
                "Heuristic category evidence derived from triggered static check weights, "
                "severities, and counts (not ML probabilities)."
            )

        # Separate data coverage from prediction confidence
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
        strong_evidence = any(
            c.severity in {Severity.HIGH, Severity.CRITICAL} for c in ordered
        )

        if not ordered:
            if data_coverage >= 0.4:
                confidence = ConfidenceLevel.MEDIUM
                confidence_reason = (
                    "No deployment-risk indicators were detected, but static analysis cannot "
                    "verify runtime behavior, secrets, infrastructure state, or external-service health."
                )
            else:
                confidence = ConfidenceLevel.LOW
                confidence_reason = (
                    f"Low signal coverage ({data_coverage:.0%}); no static indicators triggered, "
                    "but static analysis cannot verify runtime behavior or missing infrastructure files."
                )
        elif data_coverage >= 0.6 and (len(ordered) >= 2 or strong_evidence):
            confidence = ConfidenceLevel.HIGH
            confidence_reason = (
                f"High signal coverage ({data_coverage:.0%}"
                f"{', plus Git history' if has_git else ''}) with {len(ordered)} corroborating "
                "static risk finding(s)."
            )
        elif data_coverage >= 0.4 or len(ordered) >= 2:
            confidence = ConfidenceLevel.MEDIUM
            confidence_reason = (
                f"Moderate confidence ({data_coverage:.0%} signal coverage, "
                f"{len(ordered)} triggered check(s) across {snapshot.total_files_scanned} scanned file(s))."
            )
        else:
            confidence = ConfidenceLevel.LOW
            confidence_reason = (
                f"Low signal coverage ({data_coverage:.0%}); assessment relies on limited "
                "static configuration files."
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
            category_evidence_note=category_note,
            top_risk_factors=top_factors,
            recommendations=recommendations,
            confidence=confidence,
            confidence_reason=confidence_reason,
            data_coverage=data_coverage,
            model_version="static-rules-v1",
        )
