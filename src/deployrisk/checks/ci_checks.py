"""Static risk checks for GitHub Actions CI/CD workflows."""

from __future__ import annotations

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity


class MissingTestJobCheck:
    """Detect CI workflows that do not execute automated tests."""

    check_id = "CI-001"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        valid = [wf for wf in snapshot.parsed.workflows if wf.is_valid]
        if not valid:
            return []
        if any(wf.has_test_job for wf in valid):
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="CI workflow lacks an automated test job",
                category=FailureCategory.CI_WORKFLOW,
                severity=Severity.HIGH,
                description=(
                    "None of the detected GitHub Actions workflows appear to run pytest, "
                    "unittest, tox, or nox before packaging or deployment."
                ),
                evidence=[f"No test step found in {wf.file_path}" for wf in valid[:3]],
                remediation="Add an automated test job (e.g. pytest) to CI before any build or deploy job.",
                weight=15.0,
                file_path=valid[0].file_path,
            )
        ]


class MissingDependencyCacheCheck:
    """Detect CI workflows that omit dependency caching."""

    check_id = "CI-002"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        valid = [wf for wf in snapshot.parsed.workflows if wf.is_valid]
        if not valid:
            return []
        if any(wf.has_dependency_caching for wf in valid):
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="CI workflow lacks dependency caching",
                category=FailureCategory.CI_WORKFLOW,
                severity=Severity.LOW,
                description=(
                    "GitHub Actions workflows do not configure pip/uv/poetry caching, "
                    "increasing build duration and transient registry failure exposure."
                ),
                evidence=[f"No cache configuration in {wf.file_path}" for wf in valid[:3]],
                remediation="Enable caching in actions/setup-python (cache: 'pip') or actions/cache.",
                weight=5.0,
                file_path=valid[0].file_path,
            )
        ]


class UnpinnedPythonVersionCheck:
    """Detect CI workflows without an explicit Python version pin."""

    check_id = "CI-003"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        valid = [wf for wf in snapshot.parsed.workflows if wf.is_valid]
        if not valid:
            return []
        if any(wf.has_python_version_pin for wf in valid):
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="CI workflow missing explicit Python version pin",
                category=FailureCategory.CI_WORKFLOW,
                severity=Severity.MEDIUM,
                description=(
                    "Workflow does not pin a specific Python version via actions/setup-python, "
                    "risking unexpected interpreter upgrades on hosted runners."
                ),
                evidence=[f"No pinned python-version in {wf.file_path}" for wf in valid[:3]],
                remediation="Pin python-version (e.g. '3.12') in actions/setup-python.",
                weight=6.0,
                file_path=valid[0].file_path,
            )
        ]


class UnprotectedDeployJobCheck:
    """Detect CI deployment jobs without GitHub environment protection."""

    check_id = "CI-004"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        if config.scan.target == TargetEnvironment.DEVELOPMENT:
            return []

        flagged = [
            wf
            for wf in snapshot.parsed.workflows
            if wf.is_valid and wf.has_deploy_without_environment
        ]
        if not flagged:
            return []

        weight = 14.0 if config.scan.target == TargetEnvironment.PRODUCTION else 10.0
        return [
            CheckResult(
                id=self.check_id,
                title="CI deployment job lacks environment protection",
                category=FailureCategory.CI_WORKFLOW,
                severity=Severity.HIGH,
                description=(
                    f"Deployment workflow runs without a GitHub 'environment:' gate while "
                    f"targeting '{config.scan.target.value}'."
                ),
                evidence=[f"Unprotected deploy job in {wf.file_path}" for wf in flagged],
                remediation=(
                    f"Add 'environment: {config.scan.target.value}' with required reviewers "
                    "to the deploy job."
                ),
                weight=weight,
                file_path=flagged[0].file_path,
            )
        ]
