"""Unit and integration tests for ExplanationEngine and fixture risk scoring."""

from __future__ import annotations

from pathlib import Path

from deployrisk.checks import CheckRunner
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.explainers import ExplanationEngine
from deployrisk.scanner import RepositoryScanner
from deployrisk.schemas import ConfidenceLevel, RiskLevel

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

    assert clean_report_1.risk_score == clean_report_2.risk_score
    assert clean_report_1.risk_level == RiskLevel.LOW
    assert clean_report_1.confidence == ConfidenceLevel.HIGH
    assert "does not guarantee" in clean_report_1.disclaimer.lower()

    risky_snap = scanner.scan(FIXTURES_DIR / "risky_app")
    risky_checks = runner.run(risky_snap, cfg)
    risky_report = engine.explain(risky_checks, risky_snap, cfg)

    assert risky_report.risk_score > clean_report_1.risk_score + 40.0
    assert risky_report.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    assert len(risky_report.top_risk_factors) == 5
    assert len(risky_report.recommendations) == 5
    assert risky_report.predicted_category is not None


def test_staging_target_adjusts_risk_score() -> None:
    scanner = RepositoryScanner()
    runner = CheckRunner()
    engine = ExplanationEngine()

    prod_cfg = DeployRiskConfig()
    staging_cfg = prod_cfg.model_copy(
        update={"scan": prod_cfg.scan.model_copy(update={"target": TargetEnvironment.STAGING})}
    )

    snap = scanner.scan(FIXTURES_DIR / "risky_app")
    prod_report = engine.explain(runner.run(snap, prod_cfg), snap, prod_cfg)
    staging_report = engine.explain(runner.run(snap, staging_cfg), snap, staging_cfg)

    assert staging_report.target == "staging"
    assert staging_report.risk_score <= prod_report.risk_score


def test_empty_repo_has_low_confidence(tmp_path: Path) -> None:
    snap = RepositoryScanner().scan(tmp_path)
    cfg = DeployRiskConfig()
    checks = CheckRunner().run(snap, cfg)
    report = ExplanationEngine().explain(checks, snap, cfg)

    assert report.risk_score == 0.0
    assert report.risk_level == RiskLevel.LOW
    assert report.confidence == ConfidenceLevel.LOW
    assert report.data_coverage == 0.0
