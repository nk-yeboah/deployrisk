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
            f"{m.file_path} (revision={m.revision or 'unknown'}): {', '.join(m.destructive_operations)}"
            for m in destructive[:5]
        ]
        weight = min(25.0, 15.0 + len(destructive) * 5.0)
        first = destructive[0]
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
                    f"Verify backups and review {first.file_path} (revision={first.revision or 'unknown'}) "
                    "using an expand-and-contract rollout before dropping tables or columns."
                ),
                weight=weight,
                file_path=first.file_path,
            )
        ]


class PendingMigrationCheck:
    """Detect broken revision chains, branched Alembic heads, or missing downgrade paths."""

    check_id = "DB-002"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        risky_file_count = snapshot.parsed.risky_migration_file_count
        if risky_file_count <= 0:
            return []

        valid = [m for m in snapshot.parsed.migrations if m.is_valid]
        with_rev = [m for m in valid if m.revision]
        all_revisions = {m.revision for m in with_rev}
        referenced_parents = {m.down_revision for m in with_rev if m.down_revision}

        evidence: list[str] = []
        primary_file: str | None = None

        if len(with_rev) >= 2:
            heads = [m for m in with_rev if m.revision not in referenced_parents]
            if len(heads) > 1:
                head_desc = ", ".join(f"{h.file_path} (revision={h.revision})" for h in heads[:3])
                evidence.append(f"Multiple Alembic heads detected: {head_desc}")
                primary_file = heads[0].file_path

            for m in with_rev:
                if m.down_revision is not None and m.down_revision not in all_revisions:
                    evidence.append(
                        f"Broken revision link in {m.file_path} (revision={m.revision}): "
                        f"down_revision='{m.down_revision}' not found"
                    )
                    primary_file = primary_file or m.file_path

        for m in valid:
            if (
                m.has_upgrade
                and not m.is_empty_upgrade
                and (not m.has_downgrade or m.is_empty_downgrade)
            ):
                evidence.append(
                    f"Missing or empty downgrade() rollback in {m.file_path} "
                    f"(revision={m.revision or 'unknown'})"
                )
                primary_file = primary_file or m.file_path

        if not evidence:
            return []

        weight = min(20.0, 10.0 + risky_file_count * 4.0)
        return [
            CheckResult(
                id=self.check_id,
                title="Migration chain or rollback risk",
                category=FailureCategory.DATABASE_MIGRATION,
                severity=Severity.HIGH,
                description=(
                    "Detected broken revision links, branched Alembic heads, or migrations "
                    "without a downgrade() rollback path."
                ),
                evidence=evidence[:5],
                remediation=(
                    "Resolve branched Alembic heads ('alembic merge heads'), fix broken "
                    "down_revision links, and implement downgrade() rollback steps."
                ),
                weight=weight,
                file_path=primary_file,
            )
        ]
