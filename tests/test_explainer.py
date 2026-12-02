"""Unit and integration tests for ExplanationEngine and fixture risk scoring."""

from __future__ import annotations

from pathlib import Path

from deployrisk.checks import CheckResult, CheckRunner
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.explainers import ExplanationEngine
from deployrisk.scanner import RepositoryScanner
from deployrisk.schemas import ConfidenceLevel, FailureCategory, RiskLevel, Severity

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_clean_vs_risky_fixture_scores_and_determinism() -> None:
    scanner = RepositoryScanner()
    runner = CheckRunner()
    engine = ExplanationEngine()
    cfg = DeployRiskConfig()

    clean_snap = scanner.scan(FIXTURES_DIR / "clean_fastapi")
    clean_checks = runner.run(clean_snap, cfg)
    clean_report_1 = engine.explain(clean_checks, clean_snap, cfg, scan_id="fixed-1")
    clean_report_2 = engine.explain(clean_checks, clean_snap, cfg, scan_id="fixed-1")

    assert clean_report_1.risk_score == clean_report_2.risk_score == 0.0
    assert clean_report_1.risk_level == RiskLevel.LOW
    assert clean_report_1.top_risk_factors == []
    assert clean_report_1.predicted_category is None
    assert all(cp.probability == 0.0 for cp in clean_report_1.category_probabilities)
    assert clean_report_1.category_evidence_note == "No deployment-failure category evidence detected."
    assert clean_report_1.confidence == ConfidenceLevel.MEDIUM
    assert "static analysis cannot verify runtime behavior" in clean_report_1.confidence_reason.lower()
    assert "does not guarantee" in clean_report_1.disclaimer.lower()

    risky_snap = scanner.scan(FIXTURES_DIR / "risky_app")
    risky_checks = runner.run(risky_snap, cfg)
    risky_report = engine.explain(risky_checks, risky_snap, cfg)

    assert risky_report.risk_score <= 95.0
    assert risky_report.risk_score > clean_report_1.risk_score + 40.0
    assert risky_report.risk_level == RiskLevel.CRITICAL
    assert len(risky_report.top_risk_factors) == 5
    assert len(risky_report.recommendations) == 5
    assert risky_report.predicted_category is not None
    assert "not ml probabilities" in risky_report.category_evidence_note.lower()
    assert any(f.file_path is not None for f in risky_report.top_risk_factors)
    assert any(f.line_number is not None for f in risky_report.top_risk_factors)


def test_maximum_rule_based_score_is_capped_at_95() -> None:
    engine = ExplanationEngine()
    cfg = DeployRiskConfig()
    snap = RepositoryScanner().scan(FIXTURES_DIR / "risky_app")

    huge_checks = [
        CheckResult(
            id=f"TEST-{i}",
            title=f"Check {i}",
            category=FailureCategory.DEPENDENCY,
            severity=Severity.CRITICAL,
            description="High weight check.",
            evidence=["file.txt:1"],
            remediation=f"Fix issue {i}",
            weight=40.0,
        )
        for i in range(4)
    ]
    report = engine.explain(huge_checks, snap, cfg)
    assert report.risk_score == 95.0
    assert report.risk_level == RiskLevel.CRITICAL


def test_deduplicates_identical_recommendations() -> None:
    engine = ExplanationEngine()
    cfg = DeployRiskConfig()
    snap = RepositoryScanner().scan(FIXTURES_DIR / "clean_fastapi")

    duplicate_checks = [
        CheckResult(
            id="DEP-001",
            title="Unpinned dep A",
            category=FailureCategory.DEPENDENCY,
            severity=Severity.MEDIUM,
            description="Missing pin.",
            remediation="Pin dependencies in requirements.txt.",
            weight=10.0,
        ),
        CheckResult(
            id="DEP-001",
            title="Unpinned dep B",
            category=FailureCategory.DEPENDENCY,
            severity=Severity.MEDIUM,
            description="Missing pin.",
            remediation="Pin dependencies in requirements.txt.",
            weight=8.0,
        ),
    ]
    report = engine.explain(duplicate_checks, snap, cfg)
    assert len(report.recommendations) == 1


def test_staging_target_adjusts_risk_score(tmp_path: Path) -> None:
    (tmp_path / ".env.example").write_text("DEBUG=true\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("fastapi==0.115.0\n", encoding="utf-8")

    scanner = RepositoryScanner()
    runner = CheckRunner()
    engine = ExplanationEngine()

    prod_cfg = DeployRiskConfig()
    staging_cfg = prod_cfg.model_copy(
        update={"scan": prod_cfg.scan.model_copy(update={"target": TargetEnvironment.STAGING})}
    )

    snap = scanner.scan(tmp_path)
    prod_report = engine.explain(runner.run(snap, prod_cfg), snap, prod_cfg)
    staging_report = engine.explain(runner.run(snap, staging_cfg), snap, staging_cfg)

    assert staging_report.target == "staging"
    assert prod_report.target == "production"
    assert staging_report.risk_score < prod_report.risk_score


def test_empty_repo_has_low_confidence(tmp_path: Path) -> None:
    snap = RepositoryScanner().scan(tmp_path)
    cfg = DeployRiskConfig()
    checks = CheckRunner().run(snap, cfg)
    report = ExplanationEngine().explain(checks, snap, cfg)

    assert report.risk_score == 0.0
    assert report.risk_level == RiskLevel.LOW
    assert report.confidence == ConfidenceLevel.LOW
    assert report.data_coverage == 0.0
