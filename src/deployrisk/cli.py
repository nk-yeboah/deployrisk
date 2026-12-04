"""Command-line interface for DeployRisk."""

from __future__ import annotations

import json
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
from deployrisk.models import generate_synthetic_dataset, predict_features, train_models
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


def _safe_report_repo_path(repo_path: str) -> str:
    """Keep local scan output paths relative and free of workstation directories."""
    resolved_repo = Path(repo_path).resolve()
    resolved_cwd = Path.cwd().resolve()
    try:
        return resolved_repo.relative_to(resolved_cwd).as_posix() or "."
    except ValueError:
        return resolved_repo.name or "repository"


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


def _render_rich_report(
    report: ScanReport,
    feature_dict: dict[str, int] | None = None,
    ml_assessment: dict | None = None,
) -> None:
    color_map = {
        RiskLevel.LOW: "green",
        RiskLevel.MEDIUM: "yellow",
        RiskLevel.HIGH: "red",
        RiskLevel.CRITICAL: "bold red",
    }
    color = color_map[report.risk_level]
    predicted_category = report.predicted_category.value if report.predicted_category else "none"

    summary = (
        f"[{color}]Risk Score: {report.risk_score:.1f}/100 ({report.risk_level.value})[/{color}]\n"
        f"Target: [bold]{report.target}[/bold] | "
        f"Confidence: [bold]{report.confidence.value}[/bold] "
        f"(coverage {report.data_coverage:.0%})\n"
        f"Confidence Reason: {report.confidence_reason}\n"
        f"Predicted Category: [bold]{predicted_category}[/bold]\n"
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

    if ml_assessment is not None:
        predicted_category = ml_assessment["ml_predicted_category"] or "none"
        outcome = "FAILURE" if ml_assessment["ml_predicted_failure"] else "SUCCESS"
        console.print(
            Panel(
                "\n".join(
                    [
                        f"Failure probability: {ml_assessment['ml_failure_probability']:.2f}",
                        f"Predicted outcome: {outcome}",
                        f"Predicted category: {predicted_category}",
                        f"Model: {ml_assessment['ml_model_version']}",
                        f"Confidence: {ml_assessment['ml_confidence']}",
                        ml_assessment["ml_confidence_reason"],
                        "[dim]Synthetic training distribution; not a guarantee.[/dim]",
                    ]
                ),
                title="ML assessment",
                expand=False,
            )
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
    ml: bool = typer.Option(
        False,
        "--ml",
        help="Add an opt-in ML assessment (loads a trusted local model).",
    ),
    model_dir: Path = typer.Option(
        Path("models"),
        "--model-dir",
        help=("Directory containing trusted model and feature metadata (default: models)."),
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
    config = config.model_copy(update={"scan": config.scan.model_copy(update={"target": target})})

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
    report_payload = report.model_dump(mode="json")
    ml_assessment = None
    if ml:
        try:
            ml_assessment = predict_features(
                {**features.to_dict(), "deployment_target": target.value},
                model_dir,
                report.data_coverage,
            )
        except (FileNotFoundError, ValueError, OSError) as exc:
            typer.echo(f"ML assessment error: {exc}", err=True)
            raise typer.Exit(code=1) from exc
        report_payload = ScanReport.model_validate({**report_payload, **ml_assessment}).model_dump(
            mode="json"
        )
        report_payload["repo_path"] = _safe_report_repo_path(report.repo_path)
    else:
        for field in (
            "ml_enabled",
            "ml_model_version",
            "ml_failure_probability",
            "ml_predicted_failure",
            "ml_predicted_category",
            "ml_category_probabilities",
            "ml_confidence",
            "ml_confidence_reason",
            "ml_feature_values",
            "ml_model_available",
            "ml_assessment_note",
        ):
            report_payload.pop(field, None)
        report_payload["repo_path"] = _safe_report_repo_path(report.repo_path)
    json_payload = json.dumps(report_payload, indent=2)

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json_payload, encoding="utf-8")

    if fmt == "json":
        typer.echo(json_payload)
    else:
        _render_rich_report(report, features.to_dict(), ml_assessment)
        if output is not None:
            console.print(f"[green]JSON report saved to {output}[/green]")


@app.command("generate-synthetic-data")
def generate_synthetic_data(
    output: Path = typer.Option(
        Path("data/synthetic_dataset.csv"),
        "--output",
        help="Path for the generated CSV dataset.",
    ),
    samples: int = typer.Option(5000, "--samples", min=1, help="Number of snapshots to generate."),
    seed: int = typer.Option(42, "--seed", help="Random seed for reproducible generation."),
    failure_rate: float = typer.Option(
        0.35,
        "--failure-rate",
        min=0.001,
        max=0.999,
        help="Requested expected fraction of failed snapshots.",
    ),
    repositories: int = typer.Option(
        2000,
        "--repositories",
        min=1,
        help="Number of distinct synthetic repositories.",
    ),
) -> None:
    """Generate an explicitly synthetic dataset and reproducibility metadata."""
    try:
        frame, metadata_path = generate_synthetic_dataset(
            output, samples, seed, failure_rate, repositories
        )
    except ValueError as exc:
        console.print(f"[red]Dataset generation error:[/red] {exc}")
        raise typer.Exit(code=2) from exc
    console.print(
        f"Generated {len(frame)} synthetic snapshots across "
        f"{frame['repository_id'].nunique()} repositories: {output}"
    )
    console.print(f"Reproducibility metadata: {metadata_path}")


@app.command()
def train(
    data: Path = typer.Option(
        Path("data/synthetic_dataset.csv"), "--data", help="Training CSV path."
    ),
    output: Path = typer.Option(Path("models"), "--output", help="Model artifact directory."),
) -> None:
    """Train and evaluate group-aware baseline deployment-failure models."""
    try:
        report = train_models(data, output)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Training error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    console.print(
        f"Training complete. Selected model: {report['selected_model']}. "
        f"Evaluation report: {output / 'evaluation_report.md'}"
    )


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
