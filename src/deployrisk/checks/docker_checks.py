"""Static risk checks for Dockerfile and docker-compose.yml configurations."""

from __future__ import annotations

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity


class UnpinnedBaseImageCheck:
    """Detect unpinned or ':latest' Docker base images."""

    check_id = "DOC-001"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        evidence: list[str] = []
        file_path: str | None = None
        line_number: int | None = None

        for df in snapshot.parsed.dockerfiles:
            for img in df.unpinned_base_images:
                evidence.append(f"FROM {img} in {df.file_path}")
                if file_path is None:
                    file_path = df.file_path
                    line_number = df.unpinned_line

        for comp in snapshot.parsed.compose_files:
            for img in comp.unpinned_images:
                evidence.append(f"image: {img} in {comp.file_path}")
                file_path = file_path or comp.file_path

        if not evidence:
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="Unpinned Docker base or service image",
                category=FailureCategory.DOCKER,
                severity=Severity.HIGH,
                description=(
                    "Container image uses ':latest' or omits an explicit version tag, "
                    "causing non-deterministic builds and unexpected runtime changes."
                ),
                evidence=evidence[:5],
                remediation="Pin container images to an explicit version tag (e.g., python:3.12.7-slim) or SHA256 digest.",
                weight=14.0,
                file_path=file_path,
                line_number=line_number,
            )
        ]


class RootUserCheck:
    """Detect Dockerfiles that run containers as the root user."""

    check_id = "DOC-002"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        root_dfs = [
            df for df in snapshot.parsed.dockerfiles if df.base_images and df.runs_as_root
        ]
        if not root_dfs:
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="Container configured to run as root",
                category=FailureCategory.DOCKER,
                severity=Severity.MEDIUM,
                description=(
                    "Dockerfile does not switch to a non-root USER, increasing container "
                    "escape impact and risking rejection by hardened Kubernetes/ECS policies."
                ),
                evidence=[f"{df.file_path} runs as root" for df in root_dfs],
                remediation="Create and switch to a dedicated non-root USER in Dockerfile before CMD/ENTRYPOINT.",
                weight=10.0,
                file_path=root_dfs[0].file_path,
            )
        ]


class MissingHealthcheckCheck:
    """Detect Dockerfiles without a HEALTHCHECK instruction."""

    check_id = "DOC-003"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        missing = [
            df for df in snapshot.parsed.dockerfiles if df.base_images and not df.has_healthcheck
        ]
        if not missing:
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="Missing Dockerfile HEALTHCHECK",
                category=FailureCategory.DOCKER,
                severity=Severity.LOW,
                description=(
                    "Dockerfile omits a HEALTHCHECK instruction, making it harder for "
                    "orchestrators to detect hung or failing containers."
                ),
                evidence=[f"{df.file_path} has no HEALTHCHECK" for df in missing],
                remediation="Add a HEALTHCHECK instruction probing the service's HTTP or process health endpoint.",
                weight=6.0,
                file_path=missing[0].file_path,
            )
        ]


class MissingDockerignoreCheck:
    """Detect repositories with a Dockerfile but no .dockerignore file."""

    check_id = "DOC-004"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        if not snapshot.parsed.dockerfiles or snapshot.has_dockerignore:
            return []

        copy_all = any(df.copy_all_detected for df in snapshot.parsed.dockerfiles)
        copy_line = next(
            (df.copy_all_line for df in snapshot.parsed.dockerfiles if df.copy_all_line is not None),
            None,
        )
        severity = Severity.MEDIUM if copy_all else Severity.LOW
        weight = 8.0 if copy_all else 5.0

        return [
            CheckResult(
                id=self.check_id,
                title="Missing .dockerignore file",
                category=FailureCategory.DOCKER,
                severity=severity,
                description=(
                    "Dockerfile exists without a .dockerignore, risking bloated build contexts "
                    "or accidentally copying .env, .git, or local caches into the image."
                ),
                evidence=[
                    "COPY . . detected without .dockerignore"
                    if copy_all
                    else "Dockerfile present without .dockerignore"
                ],
                remediation="Add a .dockerignore excluding .git, .venv, __pycache__, tests, and .env* files.",
                weight=weight,
                file_path=snapshot.parsed.dockerfiles[0].file_path,
                line_number=copy_line,
            )
        ]
