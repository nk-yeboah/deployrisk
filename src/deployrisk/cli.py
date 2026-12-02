"""Command-line interface for DeployRisk."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from deployrisk import __version__
from deployrisk.checks import CheckRunner
from deployrisk.config import TargetEnvironment, load_config
from deployrisk.explainers import ExplanationEngine
from deployrisk.features.extractor import FeatureExtractor
from deployrisk.scanner.repository import RepositoryScanner
from deployrisk.schemas import RiskLevel, ScanReport
from deployrisk.storage import ScanHistoryStore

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


def _render_rich_report(report: ScanReport, feature_dict: dict[str, int] | None = None) -> None:
    color_map = {
        RiskLevel.LOW: "green",
        RiskLevel.MEDIUM: "yellow",
        RiskLevel.HIGH: "red",
        RiskLevel.CRITICAL: "bold red",
    }
    color = color_map[report.risk_level]

    summary = (
        f"[{color}]Risk Score: {report.risk_score:.1f}/100 ({report.risk_level.value})[/{color}]\n"
        f"Target: [bold]{report.target}[/bold] | "
        f"Confidence: [bold]{report.confidence.value}[/bold] (coverage {report.data_coverage:.0%})\n"
        f"Confidence Reason: {report.confidence_reason}\n"
        f"Predicted Category: [bold]{report.predicted_category.value if report.predicted_category else 'none'}[/bold]\n"
        f"[dim]{report.disclaimer}[/dim]"
    )
    console.print(Panel(summary, title=f"DeployRisk Scan ({report.scan_id})", expand=False))

    if report.top_risk_factors:
        table = Table(title="Top Contributing Risk Factors")
        table.add_column("ID", style="cyan", no_wrap=True)
        table.add_column("Severity", style="magenta", no_wrap=True)
        table.add_column("Impact", justify="right", no_wrap=True)
        table.add_column("Explanation")
        for factor in report.top_risk_factors:
            table.add_row(
                factor.check_id,
                factor.severity.value.upper(),
                f"+{factor.contribution:.1f}",
                factor.explanation,
            )
        console.print(table)
    else:
        console.print("[green]No static deployment risk factors detected.[/green]")

    if report.recommendations:
        rec_table = Table(title="Recommended Remediations")
        rec_table.add_column("Priority", justify="center", no_wrap=True)
        rec_table.add_column("Action")
        for rec in report.recommendations:
            rec_table.add_row(f"P{rec.priority}", rec.action)
        console.print(rec_table)

    if feature_dict is not None:
        console.print(
            f"[dim]Extracted {len(feature_dict)} features | "
            f"deps={feature_dict['dependency_count']}, "
            f"unpinned={feature_dict['unpinned_dependency_count']}, "
            f"workflows={feature_dict['workflow_count']}, "
            f"migrations={feature_dict['migration_count']}[/dim]"
        )


@app.command()
def scan(
    repo_path: Path = typer.Argument(Path("."), help="Path to the repository to scan."),
    target: TargetEnvironment = typer.Option(
        TargetEnvironment.PRODUCTION,
        "--target",
        "-t",
        case_sensitive=False,
        help="Target deployment environment (development, staging, production).",
    ),
    output_format: str = typer.Option(
        "rich",
        "--format",
        "-f",
        help="Output format: rich or json.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Optional file path to write the JSON scan report.",
    ),
    db_path: Path | None = typer.Option(
        None,
        "--db-path",
        help="Optional SQLite path for storing scan history.",
    ),
) -> None:
    """Scan a local repository for probabilistic deployment risks.

    Example: deployrisk scan tests/fixtures/clean_fastapi --format json
    """
    fmt = output_format.lower().strip()
    if fmt not in {"rich", "json"}:
        console.print(f"[red]Unsupported format '{output_format}'. Use 'rich' or 'json'.[/red]")
        raise typer.Exit(code=2)

    config = load_config()
    if db_path is not None:
        config = config.model_copy(
            update={"storage": config.storage.model_copy(update={"db_path": db_path})}
        )
    config = config.model_copy(
        update={"scan": config.scan.model_copy(update={"target": target})}
    )

    scanner = RepositoryScanner(config=config.scan)
    try:
        snapshot = scanner.scan(repo_path)
    except (FileNotFoundError, NotADirectoryError) as exc:
        console.print(f"[red]Scan error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    features = FeatureExtractor().extract(snapshot)
    check_results = CheckRunner().run(snapshot, config)
    report = ExplanationEngine().explain(check_results, snapshot, config)

    ScanHistoryStore(config.storage.db_path).save(report)
    json_payload = report.model_dump_json(indent=2)

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json_payload, encoding="utf-8")

    if fmt == "json":
        typer.echo(json_payload)
    else:
        _render_rich_report(report, features.to_dict())
        if output is not None:
            console.print(f"[green]JSON report saved to {output}[/green]")


@app.command()
def explain(
    scan_id: str = typer.Argument(..., help="Scan ID to retrieve and explain."),
    output_format: str = typer.Option(
        "rich",
        "--format",
        "-f",
        help="Output format: rich or json.",
    ),
    db_path: Path | None = typer.Option(
        None,
        "--db-path",
        help="Optional SQLite path for reading scan history.",
    ),
) -> None:
    """Retrieve and display the full explanation for a saved scan ID."""
    fmt = output_format.lower().strip()
    if fmt not in {"rich", "json"}:
        console.print(f"[red]Unsupported format '{output_format}'. Use 'rich' or 'json'.[/red]")
        raise typer.Exit(code=2)

    config = load_config()
    resolved_db = db_path if db_path is not None else config.storage.db_path
    report = ScanHistoryStore(resolved_db).get(scan_id)
    if report is None:
        console.print(f"[red]Scan ID '{scan_id}' not found in {resolved_db}.[/red]")
        raise typer.Exit(code=1)

    if fmt == "json":
        typer.echo(report.model_dump_json(indent=2))
    else:
        _render_rich_report(report)
