"""Validation tests for the reusable DeployRisk GitHub Action."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]
ACTION_PATH = ROOT / ".github" / "actions" / "deployrisk" / "action.yml"
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "deployrisk.yml"
REPORT_HELPER_PATH = ROOT / ".github" / "actions" / "deployrisk" / "report.py"


def _load_report_helper():
    spec = importlib.util.spec_from_file_location("deployrisk_action_report", REPORT_HELPER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_action_yaml_is_valid_composite_with_described_inputs() -> None:
    action_text = ACTION_PATH.read_text(encoding="utf-8")
    action = yaml.safe_load(action_text)
    assert action["runs"]["using"] == "composite"
    for name in (
        "target",
        "fail-on-risk-level",
        "model-dir",
        "api-key",
        "upload-artifact",
        "python-version",
    ):
        assert action["inputs"][name]["description"].strip()
        assert action["inputs"][name]["required"] is False
    assert action["inputs"]["target"]["default"] == "production"
    assert action["inputs"]["fail-on-risk-level"]["default"] == "none"
    assert action["inputs"]["model-dir"]["default"] == "models"
    assert action["inputs"]["api-key"]["default"] == ""
    assert action["inputs"]["upload-artifact"]["default"] == "true"
    assert action["inputs"]["python-version"]["default"] == "3.12"

    run_steps = [step for step in action["runs"]["steps"] if "run" in step]
    assert run_steps
    assert all(step.get("shell") == "bash" for step in run_steps)


def test_action_uses_ml_uploads_report_and_does_not_log_scan_json() -> None:
    action = yaml.safe_load(ACTION_PATH.read_text(encoding="utf-8"))
    steps = action["runs"]["steps"]
    scan_step = next(step for step in steps if step.get("name") == "Scan repository")
    assert "--ml" in scan_step["run"]
    assert "--model-dir \"$DEPLOYRISK_MODEL_DIR\"" in scan_step["run"]
    assert "--target \"$DEPLOYRISK_TARGET\"" in scan_step["run"]
    assert "> /dev/null" in scan_step["run"]

    upload_step = next(step for step in steps if step.get("name") == "Upload full JSON report")
    assert upload_step["if"] == "${{ inputs.upload-artifact == 'true' }}"
    assert upload_step["uses"] == "actions/upload-artifact@v4"
    assert "deployrisk-report.json" in upload_step["with"]["path"]
    assert any(step.get("uses") == "actions/github-script@v7" for step in steps)
    assert all("GITHUB_TOKEN" not in str(step.get("env", {})) for step in steps)


def test_workflow_uses_minimal_permissions_and_no_pull_request_target() -> None:
    workflow_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)
    on_config = workflow.get("on", workflow.get(True))
    assert set(on_config) == {"pull_request"}
    assert workflow["permissions"] == "read-all"
    assert "pull_request_target" not in workflow_text
    assert not re.search(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b", workflow_text)

    tests_permissions = workflow["jobs"]["tests"]["permissions"]
    assert tests_permissions == {"contents": "read"}
    scan_permissions = workflow["jobs"]["deployrisk"]["permissions"]
    assert scan_permissions == {"contents": "read", "pull-requests": "write"}
    scan_steps = workflow["jobs"]["deployrisk"]["steps"]
    action_step = next(
        step
        for step in scan_steps
        if step.get("uses") == "./trusted/.github/actions/deployrisk"
    )
    assert scan_steps.index(action_step) > 0
    assert action_step["with"]["upload-artifact"] == "true"
    assert action_step["with"]["model-dir"].endswith("/trusted/models")
    assert action_step["with"]["tool-path"] == "trusted"
    assert action_step["with"]["repository-path"] == "source/tests/fixtures/clean_fastapi"


def test_risk_threshold_logic_maps_levels_and_none_correctly() -> None:
    helper = _load_report_helper()
    assert helper.risk_level_meets_threshold("LOW", "low")
    assert helper.risk_level_meets_threshold("CRITICAL", "high")
    assert not helper.risk_level_meets_threshold("MEDIUM", "high")
    assert not helper.risk_level_meets_threshold("CRITICAL", "none")


def test_generated_comment_is_concise_escaped_and_mentions_synthetic_model() -> None:
    helper = _load_report_helper()
    body = helper.render_comment(
        {
            "risk_score": 76.0,
            "risk_level": "HIGH",
            "ml_failure_probability": 0.72,
            "ml_predicted_category": "configuration",
            "ml_confidence": "MEDIUM",
            "top_risk_factors": [
                {
                    "title": "Bad [config]",
                    "explanation": "Found `unsafe` input\nnext line <img src=x>",
                }
            ],
            "recommendations": [{"action": "Set DEBUG=false"}],
        },
        artifact_uploaded=True,
    )
    assert "76.0/100 (HIGH)" in body
    assert "72.0%" in body
    assert "synthetic training distribution" in body
    assert "deployrisk-report" in body
    assert "\\[config\\]" in body
    assert "\nnext line" not in body
    assert "&lt;img src=x&gt;" in body
