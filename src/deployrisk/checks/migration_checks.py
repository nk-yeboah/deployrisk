"""Static risk checks for Alembic database migrations."""

from __future__ import annotations

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig
from deployrisk.scanner.models import RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity


class DestructiveMigrationCheck:
    """Detect potentially destructive schema or data operations in migrations."""

    check_id = "DB-001"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        destructive = [
            m for m in snapshot.parsed.migrations if m.is_valid and m.destructive_operations
        ]
        if not destructive:
            return []

        evidence = [
            f"{m.file_path}: {', '.join(m.destructive_operations)}"
            for m in destructive[:5]
        ]
        weight = min(25.0, 15.0 + len(destructive) * 5.0)
        return [
            CheckResult(
                id=self.check_id,
                title="Potentially destructive database migration",
                category=FailureCategory.DATABASE_MIGRATION,
                severity=Severity.CRITICAL,
                description=(
                    f"Detected {len(destructive)} migration(s) containing destructive operations "
                    "(drop_table, drop_column, or destructive SQL) that can cause data loss or downtime."
                ),
                evidence=evidence,
                remediation=(
                    "Verify database backups and consider an expand-and-contract migration "
                    "before dropping tables or columns."
                ),
                weight=weight,
                file_path=destructive[0].file_path,
            )
        ]


class PendingMigrationCheck:
    """Detect empty migration stubs or divergent Alembic revision heads."""

    check_id = "DB-002"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        pending_count = snapshot.parsed.pending_migration_count
        if pending_count <= 0:
            return []

        empty_files = [
            m.file_path for m in snapshot.parsed.migrations if m.is_valid and m.is_empty_upgrade
        ]
        evidence = [f"Empty upgrade() stub in {fp}" for fp in empty_files[:4]]
        if not evidence:
            evidence.append(f"Detected {pending_count} branched/unmerged Alembic head(s).")

        weight = min(20.0, 10.0 + pending_count * 4.0)
        return [
            CheckResult(
                id=self.check_id,
                title="Pending or branched database migrations",
                category=FailureCategory.DATABASE_MIGRATION,
                severity=Severity.HIGH,
                description=(
                    f"Detected {pending_count} incomplete migration stub(s) or divergent "
                    "Alembic revision head(s) that may fail 'alembic upgrade head'."
                ),
                evidence=evidence,
                remediation="Complete empty migration scripts or run 'alembic merge heads' before deploying.",
                weight=weight,
                file_path=empty_files[0] if empty_files else None,
            )
        ]
