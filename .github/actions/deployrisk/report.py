"""Generate a safe PR summary and enforce an optional rule-based risk threshold."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

_RISK_LEVELS = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_MARKDOWN_SPECIALS = re.compile(r"([\\`*_{}\[\]()#+\-.!|>~])")


def risk_level_meets_threshold(actual: str, threshold: str) -> bool:
    """Return whether an actual risk level meets a configured minimum threshold."""
    normalized_threshold = threshold.strip().lower()
    if normalized_threshold == "none":
        return False
    if normalized_threshold not in _RISK_LEVELS:
        raise ValueError("Risk threshold must be none, low, medium, high, or critical.")
    normalized_actual = actual.strip().lower()
    if normalized_actual not in _RISK_LEVELS:
        raise ValueError("Report contains an unknown rule-based risk level.")
    return _RISK_LEVELS[normalized_actual] >= _RISK_LEVELS[normalized_threshold]


def _safe_markdown(value: Any, limit: int = 240) -> str:
    """Escape repository-derived text before placing it in a Markdown comment."""
    text = str(value).replace("\r", " ").replace("\n", " ")
    text = "".join(character for character in text if character.isprintable() or character == "\t")
    text = html.escape(text, quote=False)
    text = _MARKDOWN_SPECIALS.sub(r"\\\1", text)
    if len(text) > limit:
        text = f"{text[: limit - 3]}..."
    return text or "Not available"


def render_comment(report: dict[str, Any], artifact_uploaded: bool) -> str:
    """Render a concise PR comment without dumping the full JSON report."""
    risk_score = float(report["risk_score"])
    risk_level = _safe_markdown(report["risk_level"])
    probability = report.get("ml_failure_probability")
    probability_text = (
        f"{float(probability):.1%}" if isinstance(probability, (int, float)) else "Unavailable"
    )
    category = _safe_markdown(report.get("ml_predicted_category") or "none")
    confidence = _safe_markdown(report.get("ml_confidence") or "Unavailable")

    lines = [
        "<!-- deployrisk-report -->",
        "## DeployRisk assessment",
        f"- **Rule-based risk:** {risk_score:.1f}/100 ({risk_level})",
        (
            "- **ML assessment:** "
            f"failure probability {probability_text}; category {category}; confidence {confidence}"
        ),
        "- ML results reflect a synthetic training distribution and are not a guarantee.",
        "",
        "### Top risk factors",
    ]
    risk_factors = report.get("top_risk_factors", [])
    if risk_factors:
        for factor in risk_factors[:3]:
            title = _safe_markdown(factor.get("title", "Risk factor"))
            explanation = _safe_markdown(factor.get("explanation", ""))
            lines.append(f"- **{title}:** {explanation}")
    else:
        lines.append("- No rule-based risk factors detected.")

    lines.extend(["", "### Key recommendations"])
    recommendations = report.get("recommendations", [])
    if recommendations:
        for recommendation in recommendations[:3]:
            lines.append(f"- {_safe_markdown(recommendation.get('action', 'Review finding'))}")
    else:
        lines.append("- No recommendations were generated.")

    lines.extend(
        [
            "",
            (
                "Full JSON report: workflow artifact **deployrisk-report**."
                if artifact_uploaded
                else "Full JSON report artifact upload was disabled for this run."
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def _load_report(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Unable to read the DeployRisk JSON report.") from exc
    if not isinstance(value, dict):
        raise ValueError("The DeployRisk JSON report must be an object.")
    return value


def main(argv: list[str] | None = None) -> int:
    """Run comment rendering or risk-threshold enforcement."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    render_parser = commands.add_parser("render")
    render_parser.add_argument("--report", type=Path, required=True)
    render_parser.add_argument("--output", type=Path, required=True)
    render_parser.add_argument("--upload-artifact", choices=("true", "false"), required=True)

    enforce_parser = commands.add_parser("enforce")
    enforce_parser.add_argument("--report", type=Path, required=True)
    enforce_parser.add_argument(
        "--threshold",
        choices=("none", "low", "medium", "high", "critical"),
        required=True,
    )

    args = parser.parse_args(argv)
    try:
        report = _load_report(args.report)
        if args.command == "render":
            args.output.write_text(
                render_comment(report, args.upload_artifact == "true"),
                encoding="utf-8",
            )
            return 0
        if risk_level_meets_threshold(str(report.get("risk_level", "")), args.threshold):
            print(
                "::error::Rule-based risk level "
                f"{str(report['risk_level']).upper()} meets or exceeds the configured threshold."
            )
            return 1
        return 0
    except (OSError, ValueError) as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
