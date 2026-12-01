"""Integration tests for the `deployrisk scan` CLI command."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from deployrisk.cli import app
from deployrisk.schemas import RiskLevel, ScanReport

runner = CliRunner()
FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_cli_scan_json_and_output_file(tmp_path: Path) -> None:
    out_file = tmp_path / "report.json"
    result = runner.invoke(
        app,
        [
            "scan",
            str(FIXTURES_DIR / "risky_app"),
            "--format",
            "json",
            "--target",
            "staging",
            "--output",
            str(out_file),
        ],
    )
    assert result.exit_code == 0
    assert out_file.exists()

    report = ScanReport.model_validate_json(result.stdout)
    assert report.target == "staging"
    assert report.risk_score >= 50.0
    assert report.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    assert len(report.top_risk_factors) > 0
    assert len(report.recommendations) > 0

    saved = ScanReport.model_validate_json(out_file.read_text(encoding="utf-8"))
    assert saved.scan_id == report.scan_id


def test_cli_scan_clean_fixture_rich_output() -> None:
    result = runner.invoke(app, ["scan", str(FIXTURES_DIR / "clean_fastapi")])
    assert result.exit_code == 0
    assert "LOW" in result.stdout


def test_cli_scan_missing_repo_exits_nonzero(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path / "missing_repo")])
    assert result.exit_code == 1


def test_cli_scan_each_fixture_path_succeeds() -> None:
    fixture_dirs = sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir())
    assert [p.name for p in fixture_dirs] == ["clean_fastapi", "risky_app"]

    for fixture_dir in fixture_dirs:
        result = runner.invoke(app, ["scan", str(fixture_dir), "--format", "json"])
        assert result.exit_code == 0, f"Failed scanning {fixture_dir}: {result.stdout}"
        report = ScanReport.model_validate_json(result.stdout)
        assert report.repo_path == str(fixture_dir.resolve())

