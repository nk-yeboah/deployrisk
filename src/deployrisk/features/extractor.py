"""Feature extraction converting a RepositorySnapshot into a stable ML feature dictionary."""

from __future__ import annotations

from pydantic import BaseModel, Field

from deployrisk.scanner.models import RepositorySnapshot

FEATURE_NAMES: tuple[str, ...] = (
    "dependency_count",
    "unpinned_dependency_count",
    "broad_version_constraint_count",
    "has_lockfile",
    "env_var_count",
    "missing_env_var_count",
    "dockerfile_risk_count",
    "unpinned_base_image",
    "runs_as_root",
    "has_healthcheck",
    "has_dockerignore",
    "workflow_count",
    "workflow_has_tests",
    "workflow_has_dependency_caching",
    "migration_count",
    "unapplied_or_risky_migration_count",
    "destructive_migration_count",
    "recent_changed_file_count",
    "infra_file_change_count",
    "recent_commit_count",
)


class FeatureSet(BaseModel):
    """Stable, numeric feature vector extracted from a RepositorySnapshot."""

    dependency_count: int = Field(default=0, ge=0)
    unpinned_dependency_count: int = Field(default=0, ge=0)
    broad_version_constraint_count: int = Field(default=0, ge=0)
    has_lockfile: int = Field(default=0, ge=0, le=1)
    env_var_count: int = Field(default=0, ge=0)
    missing_env_var_count: int = Field(default=0, ge=0)
    dockerfile_risk_count: int = Field(default=0, ge=0)
    unpinned_base_image: int = Field(default=0, ge=0, le=1)
    runs_as_root: int = Field(default=0, ge=0, le=1)
    has_healthcheck: int = Field(default=0, ge=0, le=1)
    has_dockerignore: int = Field(default=0, ge=0, le=1)
    workflow_count: int = Field(default=0, ge=0)
    workflow_has_tests: int = Field(default=0, ge=0, le=1)
    workflow_has_dependency_caching: int = Field(default=0, ge=0, le=1)
    migration_count: int = Field(default=0, ge=0)
    unapplied_or_risky_migration_count: int = Field(
        default=0,
        ge=0,
        description=(
            "Distinct migration files with static chain/rollback risks. Actual unapplied "
            "status cannot be known without database state."
        ),
    )
    destructive_migration_count: int = Field(default=0, ge=0)
    recent_changed_file_count: int = Field(default=0, ge=0)
    infra_file_change_count: int = Field(default=0, ge=0)
    recent_commit_count: int = Field(default=0, ge=0)

    def to_dict(self) -> dict[str, int]:
        """Return features in the canonical `FEATURE_NAMES` order."""
        data = self.model_dump()
        return {name: int(data[name]) for name in FEATURE_NAMES}


class FeatureExtractor:
    """Extracts a stable `FeatureSet` from a `RepositorySnapshot`."""

    def extract(self, snapshot: RepositorySnapshot) -> FeatureSet:
        """Compute all 20 deployment-risk features from `snapshot`."""
        parsed = snapshot.parsed

        dep_count = len(parsed.dependencies)
        unpinned_dep_count = sum(1 for d in parsed.dependencies if d.is_unpinned)
        broad_dep_count = sum(1 for d in parsed.dependencies if d.is_broad_constraint)
        has_lockfile = 1 if any(lf.is_valid for lf in parsed.lockfiles) else 0

        env_names = {e.name for e in parsed.env_vars}
        compose_env_names = set(parsed.compose_env_vars)
        all_env_names = env_names | compose_env_names
        env_var_count = len(all_env_names)

        # Variables declared in .env.example with empty defaults not supplied by compose
        missing_from_env_example = sum(
            1 for e in parsed.env_vars if e.is_empty_default and e.name not in compose_env_names
        )
        # Compose variables undocumented by an existing .env.example
        undocumented_in_example = (
            len(compose_env_names - env_names) if parsed.env_vars and compose_env_names else 0
        )
        missing_env_var_count = missing_from_env_example + undocumented_in_example

        dockerfiles = parsed.dockerfiles
        dockerfile_risk_count = sum(df.risk_count for df in dockerfiles)
        unpinned_base_image = 1 if any(df.unpinned_base_images for df in dockerfiles) else 0
        runs_as_root = 1 if any(df.runs_as_root and df.base_images for df in dockerfiles) else 0
        has_healthcheck = (
            1 if (dockerfiles and all(df.has_healthcheck for df in dockerfiles)) else 0
        )
        has_dockerignore = 1 if snapshot.has_dockerignore else 0

        valid_workflows = [wf for wf in parsed.workflows if wf.is_valid]
        workflow_count = len(parsed.workflows)
        workflow_has_tests = 1 if any(wf.has_test_job for wf in valid_workflows) else 0
        workflow_has_caching = 1 if any(wf.has_dependency_caching for wf in valid_workflows) else 0

        migration_count = len({migration.file_path for migration in parsed.migrations})
        unapplied_or_risky_migration_count = min(migration_count, parsed.risky_migration_file_count)
        destructive_migration_count = len(
            {
                migration.file_path
                for migration in parsed.migrations
                if migration.destructive_operations
            }
        )

        recent_changed_file_count = len(snapshot.git_metadata.recent_changed_files)
        infra_file_change_count = len(snapshot.git_metadata.infra_file_changes)
        recent_commit_count = snapshot.git_metadata.recent_commit_count

        return FeatureSet(
            dependency_count=dep_count,
            unpinned_dependency_count=unpinned_dep_count,
            broad_version_constraint_count=broad_dep_count,
            has_lockfile=has_lockfile,
            env_var_count=env_var_count,
            missing_env_var_count=missing_env_var_count,
            dockerfile_risk_count=dockerfile_risk_count,
            unpinned_base_image=unpinned_base_image,
            runs_as_root=runs_as_root,
            has_healthcheck=has_healthcheck,
            has_dockerignore=has_dockerignore,
            workflow_count=workflow_count,
            workflow_has_tests=workflow_has_tests,
            workflow_has_dependency_caching=workflow_has_caching,
            migration_count=migration_count,
            unapplied_or_risky_migration_count=unapplied_or_risky_migration_count,
            destructive_migration_count=destructive_migration_count,
            recent_changed_file_count=recent_changed_file_count,
            infra_file_change_count=infra_file_change_count,
            recent_commit_count=recent_commit_count,
        )
