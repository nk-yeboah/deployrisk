"""Temporary rule-based risk scorer for Milestone 2 CLI scanning.

Will be superseded by the full static check suite and ML explanation engine
in Milestones 3 and 5.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.features.extractor import FeatureSet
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


def build_baseline_scan_report(
    snapshot: RepositorySnapshot,
    features: FeatureSet,
    config: DeployRiskConfig,
) -> ScanReport:
    """Produce a probabilistic ScanReport from extracted features and parsed signals."""
    factors: list[RiskFactor] = []
    recommendations: list[Remediation] = []
    parsed = snapshot.parsed

    # 1. Dependency risks
    if features.unpinned_dependency_count > 0:
        contrib = min(25.0, features.unpinned_dependency_count * 7.5)
        factors.append(
            RiskFactor(
                check_id="DEP-UNPINNED",
                title="Unpinned dependencies detected",
                category=FailureCategory.DEPENDENCY,
                severity=Severity.HIGH
                if features.unpinned_dependency_count >= 3
                else Severity.MEDIUM,
                contribution=contrib,
                explanation=(
                    f"Found {features.unpinned_dependency_count} dependency(ies) without version pins, "
                    "increasing the chance of unexpected upstream breaking releases."
                ),
            )
        )
        recommendations.append(
            Remediation(
                check_id="DEP-UNPINNED",
                priority=1,
                action="Pin all direct dependencies with explicit compatible bounds (e.g., >=1.0,<2.0) or commit a lockfile.",
                rationale="Reproducible dependency resolution prevents build-time and runtime drift.",
                category=FailureCategory.DEPENDENCY,
            )
        )

    if features.broad_version_constraint_count > 0:
        contrib = min(15.0, features.broad_version_constraint_count * 5.0)
        factors.append(
            RiskFactor(
                check_id="DEP-BROAD",
                title="Overly broad dependency version constraints",
                category=FailureCategory.DEPENDENCY,
                severity=Severity.MEDIUM,
                contribution=contrib,
                explanation=(
                    f"Found {features.broad_version_constraint_count} dependency(ies) with lower-bound-only "
                    "or wildcard constraints."
                ),
            )
        )
        recommendations.append(
            Remediation(
                check_id="DEP-BROAD",
                priority=2,
                action="Add upper version bounds (e.g., <next_major) to open-ended constraints.",
                rationale="Protects deployments from major-version API changes.",
                category=FailureCategory.DEPENDENCY,
            )
        )

    # 2. Environment & configuration risks
    if features.missing_env_var_count > 0:
        contrib = min(25.0, features.missing_env_var_count * 8.0)
        factors.append(
            RiskFactor(
                check_id="CFG-MISSING-ENV",
                title="Potentially missing required environment variables",
                category=FailureCategory.CONFIGURATION,
                severity=Severity.HIGH,
                contribution=contrib,
                explanation=(
                    f"Detected {features.missing_env_var_count} environment variable(s) with empty defaults "
                    "or missing cross-references between .env.example and deployment config."
                ),
                file_path=".env.example",
            )
        )
        recommendations.append(
            Remediation(
                check_id="CFG-MISSING-ENV",
                priority=1,
                action=f"Ensure all required environment variables are configured for {config.scan.target.value}.",
                rationale="Missing required environment variables commonly cause immediate startup crashes.",
                category=FailureCategory.CONFIGURATION,
            )
        )

    insecure_envs = [e for e in parsed.env_vars if e.is_insecure_default]
    if insecure_envs and config.scan.target != TargetEnvironment.DEVELOPMENT:
        factors.append(
            RiskFactor(
                check_id="CFG-INSECURE-DEFAULT",
                title="Insecure default configuration for non-dev target",
                category=FailureCategory.CONFIGURATION,
                severity=Severity.HIGH,
                contribution=15.0,
                explanation="; ".join(e.insecure_reason or e.name for e in insecure_envs),
                file_path=insecure_envs[0].source_file,
                line_number=insecure_envs[0].line_number,
            )
        )
        recommendations.append(
            Remediation(
                check_id="CFG-INSECURE-DEFAULT",
                priority=1,
                action=f"Set DEBUG=false for {config.scan.target.value} deployments.",
                rationale="Debug mode exposes tracebacks and disables production safeguards.",
                category=FailureCategory.CONFIGURATION,
            )
        )

    # 3. Docker risks
    if features.unpinned_base_image:
        factors.append(
            RiskFactor(
                check_id="DOC-UNPINNED-BASE",
                title="Unpinned Docker base image",
                category=FailureCategory.DOCKER,
                severity=Severity.HIGH,
                contribution=12.0,
                explanation="Dockerfile uses an unpinned or ':latest' base image tag.",
                file_path=parsed.dockerfiles[0].file_path if parsed.dockerfiles else "Dockerfile",
            )
        )
        recommendations.append(
            Remediation(
                check_id="DOC-UNPINNED-BASE",
                priority=2,
                action="Pin Dockerfile FROM image to a specific version tag or SHA256 digest.",
                rationale="Prevents silent OS/runtime changes between image rebuilds.",
                category=FailureCategory.DOCKER,
            )
        )

    if features.runs_as_root:
        factors.append(
            RiskFactor(
                check_id="DOC-ROOT-USER",
                title="Container runs as root user",
                category=FailureCategory.DOCKER,
                severity=Severity.MEDIUM,
                contribution=8.0,
                explanation="Dockerfile does not switch to a non-root USER.",
                file_path=parsed.dockerfiles[0].file_path if parsed.dockerfiles else "Dockerfile",
            )
        )
        recommendations.append(
            Remediation(
                check_id="DOC-ROOT-USER",
                priority=3,
                action="Add a dedicated non-root USER in Dockerfile before ENTRYPOINT/CMD.",
                rationale="Reduces container breakout blast radius and satisfies security policies.",
                category=FailureCategory.DOCKER,
            )
        )

    if parsed.dockerfiles and not features.has_healthcheck:
        factors.append(
            RiskFactor(
                check_id="DOC-NO-HEALTHCHECK",
                title="Missing Dockerfile HEALTHCHECK",
                category=FailureCategory.DOCKER,
                severity=Severity.LOW,
                contribution=6.0,
                explanation="Dockerfile lacks a HEALTHCHECK instruction for container orchestrators.",
                file_path=parsed.dockerfiles[0].file_path,
            )
        )
        recommendations.append(
            Remediation(
                check_id="DOC-NO-HEALTHCHECK",
                priority=4,
                action="Add a HEALTHCHECK instruction probing the application's health endpoint.",
                rationale="Enables orchestrators to detect hung or unhealthy containers before routing traffic.",
                category=FailureCategory.DOCKER,
            )
        )

    if parsed.dockerfiles and not features.has_dockerignore:
        factors.append(
            RiskFactor(
                check_id="DOC-NO-DOCKERIGNORE",
                title="Missing .dockerignore file",
                category=FailureCategory.DOCKER,
                severity=Severity.LOW,
                contribution=6.0,
                explanation="Repository has a Dockerfile but no .dockerignore, risking oversized or leaky build contexts.",
            )
        )
        recommendations.append(
            Remediation(
                check_id="DOC-NO-DOCKERIGNORE",
                priority=4,
                action="Add a .dockerignore excluding .git, .venv, tests, and local .env files.",
                rationale="Speeds up Docker builds and prevents leaking local secrets into images.",
                category=FailureCategory.DOCKER,
            )
        )

    # 4. CI workflow risks
    if features.workflow_count > 0 and not features.workflow_has_tests:
        factors.append(
            RiskFactor(
                check_id="CI-NO-TESTS",
                title="CI workflow has no test job",
                category=FailureCategory.CI_WORKFLOW,
                severity=Severity.HIGH,
                contribution=15.0,
                explanation="GitHub Actions workflow(s) do not appear to execute automated tests.",
                file_path=parsed.workflows[0].file_path,
            )
        )
        recommendations.append(
            Remediation(
                check_id="CI-NO-TESTS",
                priority=1,
                action="Add a pytest test job to your CI workflow before any build or deploy step.",
                rationale="Deploying without automated test verification significantly raises regression risk.",
                category=FailureCategory.CI_WORKFLOW,
            )
        )

    if features.workflow_count > 0 and not features.workflow_has_dependency_caching:
        factors.append(
            RiskFactor(
                check_id="CI-NO-CACHE",
                title="CI workflow lacks dependency caching",
                category=FailureCategory.CI_WORKFLOW,
                severity=Severity.LOW,
                contribution=5.0,
                explanation="GitHub Actions workflow does not configure pip/uv/poetry dependency caching.",
                file_path=parsed.workflows[0].file_path,
            )
        )
        recommendations.append(
            Remediation(
                check_id="CI-NO-CACHE",
                priority=4,
                action="Enable dependency caching in actions/setup-python or actions/cache.",
                rationale="Reduces CI flakiness and build times.",
                category=FailureCategory.CI_WORKFLOW,
            )
        )

    # 5. Migration risks
    if features.destructive_migration_count > 0:
        contrib = min(25.0, features.destructive_migration_count * 15.0)
        factors.append(
            RiskFactor(
                check_id="DB-DESTRUCTIVE-MIGRATION",
                title="Potentially destructive database migration detected",
                category=FailureCategory.DATABASE_MIGRATION,
                severity=Severity.CRITICAL,
                contribution=contrib,
                explanation=(
                    f"Found {features.destructive_migration_count} migration(s) performing destructive "
                    "operations (e.g., drop_table, drop_column, or destructive SQL)."
                ),
            )
        )
        recommendations.append(
            Remediation(
                check_id="DB-DESTRUCTIVE-MIGRATION",
                priority=1,
                action="Review destructive migration steps, verify backups, and consider expand-and-contract rollout.",
                rationale="Destructive schema changes can cause irreversible data loss or downtime.",
                category=FailureCategory.DATABASE_MIGRATION,
            )
        )

    if features.unapplied_or_risky_migration_count > 0:
        contrib = min(20.0, features.unapplied_or_risky_migration_count * 12.0)
        factors.append(
            RiskFactor(
                check_id="DB-PENDING-MIGRATION",
                title="Pending or branched database migrations",
                category=FailureCategory.DATABASE_MIGRATION,
                severity=Severity.HIGH,
                contribution=contrib,
                explanation=(
                    f"Detected {features.unapplied_or_risky_migration_count} migration file(s) with "
                    "static revision-chain or rollback risks; database apply status is unknown."
                ),
            )
        )
        recommendations.append(
            Remediation(
                check_id="DB-PENDING-MIGRATION",
                priority=1,
                action="Merge divergent Alembic heads or complete empty migration scripts before deploying.",
                rationale="Unresolved migration heads cause deployment migration failures.",
                category=FailureCategory.DATABASE_MIGRATION,
            )
        )

    factors.sort(key=lambda f: f.contribution, reverse=True)
    recommendations.sort(key=lambda r: r.priority)

    raw_score = min(100.0, sum(f.contribution for f in factors))
    if config.scan.target == TargetEnvironment.DEVELOPMENT:
        raw_score = round(raw_score * 0.75, 2)
    else:
        raw_score = round(raw_score, 2)

    risk_level = config.thresholds.classify(raw_score)

    # Compute category probability distribution from factor contributions
    cat_totals: dict[FailureCategory, float] = {cat: 0.01 for cat in FailureCategory}
    for factor in factors:
        cat_totals[factor.category] += factor.contribution
    total_weight = sum(cat_totals.values())
    cat_probs = sorted(
        [
            CategoryProbability(category=cat, probability=round(w / total_weight, 4))
            for cat, w in cat_totals.items()
        ],
        key=lambda cp: cp.probability,
        reverse=True,
    )
    predicted_cat = cat_probs[0].category if factors else None

    # Data coverage across 5 core signal families: deps, env, docker, ci, migrations
    present_signals = sum(
        [
            1 if (parsed.dependencies or parsed.lockfiles) else 0,
            1 if parsed.env_vars else 0,
            1 if parsed.dockerfiles else 0,
            1 if parsed.workflows else 0,
            1 if (parsed.migrations or parsed.has_alembic_setup) else 0,
        ]
    )
    data_coverage = round(present_signals / 5.0, 2)
    if data_coverage >= 0.6:
        confidence = ConfidenceLevel.HIGH
        confidence_reason = (
            "Multiple deployment signal sources (deps, env, Docker, CI, migrations) were present."
        )
    elif data_coverage >= 0.4:
        confidence = ConfidenceLevel.MEDIUM
        confidence_reason = (
            "Partial deployment signal coverage; some infrastructure files were absent."
        )
    else:
        confidence = ConfidenceLevel.LOW
        confidence_reason = "Limited deployment configuration files found in repository."

    return ScanReport(
        scan_id=f"scan-{uuid.uuid4().hex[:12]}",
        timestamp=datetime.now(UTC),
        repo_path=snapshot.repo_path,
        target=config.scan.target.value,
        risk_score=raw_score,
        risk_level=risk_level,
        predicted_category=predicted_cat,
        category_probabilities=cat_probs,
        top_risk_factors=factors[:5],
        recommendations=recommendations[:5],
        confidence=confidence,
        confidence_reason=confidence_reason,
        data_coverage=data_coverage,
        model_version="rule-baseline-m2",
    )
