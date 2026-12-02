"""Static risk checks for recent Git history and infrastructure churn."""

from __future__ import annotations

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity


class RiskyRecentChangesCheck:
    """Detect large recent change sets or concentrated infrastructure file edits."""

    check_id = "GIT-001"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        git_meta = snapshot.git_metadata
        if not git_meta.is_git_repo:
            return []

        total_changed = len(git_meta.recent_changed_files)
        infra_changed = len(git_meta.infra_file_changes)
        if total_changed < 10 and infra_changed < 3:
            return []

        evidence: list[str] = []
        if infra_changed >= 3:
            evidence.append(
                f"{infra_changed} infrastructure/config files changed recently: "
                f"{', '.join(git_meta.infra_file_changes[:5])}"
            )
        if total_changed >= 10:
            evidence.append(f"{total_changed} total files modified across recent commits")

        weight = min(15.0, 6.0 + infra_changed * 2.0 + (2.0 if total_changed >= 10 else 0.0))
        return [
            CheckResult(
                id=self.check_id,
                title="High recent change volume in deployment-critical files",
                category=FailureCategory.CONFIGURATION,
                severity=Severity.MEDIUM,
                description=(
                    "Recent commits touch multiple deployment, dependency, migration, or CI "
                    "files, increasing change-induced failure probability."
                ),
                evidence=evidence,
                remediation="Run full staging smoke tests and review infrastructure diffs before promoting.",
                weight=weight,
            )
        ]
