"""Registry and runner for DeployRisk static checks."""

from __future__ import annotations

from collections.abc import Sequence

from deployrisk.checks.base import CheckResult, RiskCheck
from deployrisk.checks.ci_checks import (
    MissingDependencyCacheCheck,
    MissingTestJobCheck,
    UnpinnedPythonVersionCheck,
    UnprotectedDeployJobCheck,
)
from deployrisk.checks.config_checks import InsecureDefaultsCheck, MissingEnvVarsCheck
from deployrisk.checks.dependency_checks import (
    BroadVersionConstraintCheck,
    ConflictingDependenciesCheck,
    MissingLockfileCheck,
    UnpinnedDependenciesCheck,
)
from deployrisk.checks.docker_checks import (
    MissingDockerignoreCheck,
    MissingHealthcheckCheck,
    RootUserCheck,
    UnpinnedBaseImageCheck,
)
from deployrisk.checks.git_checks import RiskyRecentChangesCheck
from deployrisk.checks.migration_checks import (
    DestructiveMigrationCheck,
    PendingMigrationCheck,
)
from deployrisk.config import DeployRiskConfig
from deployrisk.scanner.models import RepositorySnapshot


def default_checks() -> list[RiskCheck]:
    """Return the default ordered list of independent static risk checks."""
    return [
        UnpinnedDependenciesCheck(),
        BroadVersionConstraintCheck(),
        ConflictingDependenciesCheck(),
        MissingLockfileCheck(),
        MissingEnvVarsCheck(),
        InsecureDefaultsCheck(),
        UnpinnedBaseImageCheck(),
        RootUserCheck(),
        MissingHealthcheckCheck(),
        MissingDockerignoreCheck(),
        MissingTestJobCheck(),
        MissingDependencyCacheCheck(),
        UnpinnedPythonVersionCheck(),
        UnprotectedDeployJobCheck(),
        DestructiveMigrationCheck(),
        PendingMigrationCheck(),
        RiskyRecentChangesCheck(),
    ]


class CheckRunner:
    """Executes a configured sequence of static checks against a RepositorySnapshot."""

    def __init__(self, checks: Sequence[RiskCheck] | None = None) -> None:
        self.checks: list[RiskCheck] = list(checks) if checks is not None else default_checks()

    def run(
        self,
        snapshot: RepositorySnapshot,
        config: DeployRiskConfig | None = None,
    ) -> list[CheckResult]:
        """Run all registered checks and return all triggered CheckResult findings."""
        cfg = config or DeployRiskConfig()
        results: list[CheckResult] = []
        for check in self.checks:
            results.extend(check.evaluate(snapshot, cfg))
        return results
