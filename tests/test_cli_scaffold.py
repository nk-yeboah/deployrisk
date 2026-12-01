"""Smoke tests for the DeployRisk CLI entry point."""

from __future__ import annotations

from typer.testing import CliRunner

from deployrisk import __version__
from deployrisk.cli import app

runner = CliRunner()


def test_cli_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_cli_help_lists_scan() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "scan" in result.stdout
