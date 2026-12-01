"""Command-line interface for DeployRisk (scaffolded in Milestone 1)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from deployrisk import __version__

app = typer.Typer(
    name="deployrisk",
    help="Probabilistic deployment-failure predictor for Python web applications.",
    no_args_is_help=True,
)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"deployrisk {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version_callback,
        is_eager=True,
        help="Show the DeployRisk version and exit.",
    ),
) -> None:
    """DeployRisk CLI entry point."""


@app.command()
def scan(
    repo_path: Path = typer.Argument(Path("."), help="Path to the repository to scan."),
    target: str = typer.Option("production", "--target", "-t", help="Target environment."),
    output_format: str = typer.Option("rich", "--format", "-f", help="Output format: rich or json."),
) -> None:
    """Scan a local repository for deployment risks (full implementation in Milestone 4)."""
    console.print(
        f"[yellow]Scan command scaffold ready[/yellow] (repo={repo_path}, target={target}, format={output_format})."
    )
