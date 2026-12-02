"""Static risk checks for environment variables and application configuration."""

from __future__ import annotations

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity


class MissingEnvVarsCheck:
    """Detect environment variables with empty defaults or missing cross-references."""

    check_id = "CFG-001"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        parsed = snapshot.parsed
        env_names = {e.name for e in parsed.env_vars}
        compose_env_names = set(parsed.compose_env_vars)

        missing_empty = [
            e.name
            for e in parsed.env_vars
            if e.is_empty_default and e.name not in compose_env_names
        ]
        undocumented = (
            sorted(compose_env_names - env_names)
            if parsed.env_vars and compose_env_names
            else []
        )

        if not missing_empty and not undocumented:
            return []

        evidence: list[str] = []
        if missing_empty:
            evidence.append(
                f"Empty required variables in .env.example not mapped in deployment config: {', '.join(missing_empty[:5])}"
            )
        if undocumented:
            evidence.append(
                f"Variables in docker-compose.yml missing from .env.example: {', '.join(undocumented[:5])}"
            )

        total_missing = len(missing_empty) + len(undocumented)
        weight = min(24.0, 10.0 + total_missing * 5.0)
        example_var = missing_empty[0] if missing_empty else undocumented[0]

        return [
            CheckResult(
                id=self.check_id,
                title="Missing or unmapped environment variables",
                category=FailureCategory.CONFIGURATION,
                severity=Severity.HIGH,
                description=(
                    f"Detected {total_missing} environment variable(s) that are empty in .env.example "
                    "or missing between .env.example and deployment configuration."
                ),
                evidence=evidence,
                remediation=(
                    f"Add {example_var} (and any other missing variables) to the "
                    f"{config.scan.target.value} environment configuration."
                ),
                weight=weight,
                file_path=".env.example",
            )
        ]


class InsecureDefaultsCheck:
    """Detect insecure defaults such as DEBUG=true for staging/production targets."""

    check_id = "CFG-002"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        if config.scan.target == TargetEnvironment.DEVELOPMENT:
            return []

        evidence: list[str] = []
        file_path: str | None = None
        line_number: int | None = None

        for env in snapshot.parsed.env_vars:
            if env.is_insecure_default:
                evidence.append(env.insecure_reason or f"{env.name} has an insecure default")
                if file_path is None:
                    file_path = env.source_file
                    line_number = env.line_number

        for comp in snapshot.parsed.compose_files:
            for var_name in comp.insecure_env_vars:
                evidence.append(f"{var_name} enabled in {comp.file_path}")
                if file_path is None:
                    file_path = comp.file_path

        if not evidence:
            return []

        severity = (
            Severity.CRITICAL
            if config.scan.target == TargetEnvironment.PRODUCTION
            else Severity.HIGH
        )
        weight = 18.0 if config.scan.target == TargetEnvironment.PRODUCTION else 14.0

        return [
            CheckResult(
                id=self.check_id,
                title="Insecure configuration defaults for non-dev target",
                category=FailureCategory.CONFIGURATION,
                severity=severity,
                description=(
                    f"Debug or insecure flags are enabled in configuration defaults while "
                    f"targeting '{config.scan.target.value}'."
                ),
                evidence=evidence[:5],
                remediation=(
                    f"Set DEBUG=false (and disable debug flags) in {config.scan.target.value} "
                    "deployment configuration."
                ),
                weight=weight,
                file_path=file_path,
                line_number=line_number,
            )
        ]
