"""Integration tests for `deployrisk scan` and `deployrisk explain` CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from deployrisk.cli import app
from deployrisk.schemas import RiskLevel, ScanReport

runner = CliRunner()
FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_cli_scan_json_and_output_file(tmp_path: Path) -> None:
    out_file = tmp_path / "report.json"
    db_file = tmp_path / "history.db"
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
            "--db-path",
            str(db_file),
        ],
    )
    assert result.exit_code == 0
    assert out_file.exists()

    report = ScanReport.model_validate_json(result.stdout)
    assert report.target == "staging"
    assert report.risk_score >= 50.0
    assert report.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    assert len(report.top_risk_factors) == 5
    assert len(report.recommendations) == 5

    saved = ScanReport.model_validate_json(out_file.read_text(encoding="utf-8"))
    assert saved.scan_id == report.scan_id


def test_cli_scan_clean_fixture_rich_output(tmp_path: Path) -> None:
    db_file = tmp_path / "history.db"
    result = runner.invoke(
        app,
        ["scan", str(FIXTURES_DIR / "clean_fastapi"), "--db-path", str(db_file)],
    )
    assert result.exit_code == 0
    assert "LOW" in result.stdout


def test_cli_scan_missing_repo_exits_nonzero(tmp_path: Path) -> None:
    result = runner.invoke(app, ["scan", str(tmp_path / "missing_repo")])
    assert result.exit_code == 1


def test_cli_scan_each_fixture_path_succeeds(tmp_path: Path) -> None:
    db_file = tmp_path / "history.db"
    fixture_dirs = sorted(p for p in FIXTURES_DIR.iterdir() if p.is_dir())
    assert [p.name for p in fixture_dirs] == ["clean_fastapi", "risky_app"]

    for fixture_dir in fixture_dirs:
        result = runner.invoke(
            app,
            ["scan", str(fixture_dir), "--format", "json", "--db-path", str(db_file)],
        )
        assert result.exit_code == 0, f"Failed scanning {fixture_dir}: {result.stdout}"
        report = ScanReport.model_validate_json(result.stdout)
        assert report.repo_path == fixture_dir.resolve().relative_to(Path.cwd()).as_posix()
        payload = json.loads(result.stdout)
        assert not any(key.startswith("ml_") for key in payload)
        assert "C:\\\\" not in result.stdout
        assert "C:/" not in result.stdout
        assert str(Path.home()) not in result.stdout


def test_cli_scan_debug_explanation_has_clean_punctuation(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "scan",
            str(FIXTURES_DIR / "risky_app"),
            "--format",
            "json",
            "--db-path",
            str(tmp_path / "history.db"),
        ],
    )
    assert result.exit_code == 0
    report = ScanReport.model_validate_json(result.stdout)
    debug_factor = next(
        factor for factor in report.top_risk_factors if factor.check_id == "CFG-002"
    )
    assert "DEBUG defaults to enabled (true) in .env.example." in debug_factor.explanation
    assert ".env.example.." not in debug_factor.explanation


def test_cli_explain_saved_scan_and_missing_id(tmp_path: Path) -> None:
    db_file = tmp_path / "history.db"
    scan_res = runner.invoke(
        app,
        ["scan", str(FIXTURES_DIR / "risky_app"), "--format", "json", "--db-path", str(db_file)],
    )
    assert scan_res.exit_code == 0
    report = ScanReport.model_validate_json(scan_res.stdout)

    explain_json = runner.invoke(
        app,
        ["explain", report.scan_id, "--format", "json", "--db-path", str(db_file)],
    )
    assert explain_json.exit_code == 0
    restored = ScanReport.model_validate_json(explain_json.stdout)
    assert restored.scan_id == report.scan_id
    assert restored.risk_score == report.risk_score

    explain_rich = runner.invoke(
        app,
        ["explain", report.scan_id, "--db-path", str(db_file)],
    )
    assert explain_rich.exit_code == 0
    assert report.scan_id in explain_rich.stdout

    missing_res = runner.invoke(
        app,
        ["explain", "scan-does-not-exist", "--db-path", str(db_file)],
    )
    assert missing_res.exit_code == 1
