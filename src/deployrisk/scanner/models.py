"""Pydantic data models for repository snapshots and parsed file metadata."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class FileType(str, Enum):
    """Recognized deployment-relevant file categories."""

    REQUIREMENTS = "requirements"
    PYPROJECT = "pyproject"
    POETRY_LOCK = "poetry_lock"
    UV_LOCK = "uv_lock"
    ENV_EXAMPLE = "env_example"
    ENV_CONFIG = "env_config"
    DOCKERFILE = "dockerfile"
    DOCKER_COMPOSE = "docker_compose"
    DOCKERIGNORE = "dockerignore"
    GITHUB_WORKFLOW = "github_workflow"
    ALEMBIC_MIGRATION = "alembic_migration"
    ALEMBIC_INI = "alembic_ini"
    PYTHON_SOURCE = "python_source"
    OTHER = "other"


class ScannedFile(BaseModel):
    """Safe metadata for a single file discovered during repository scanning."""

    relative_path: str
    file_type: FileType = FileType.OTHER
    size_bytes: int = Field(ge=0)
    is_truncated: bool = False


class DependencySpec(BaseModel):
    """Parsed dependency requirement from requirements.txt or pyproject.toml."""

    name: str
    specifier: str = ""
    source_file: str
    line_number: int | None = None
    is_unpinned: bool = False
    is_broad_constraint: bool = False
    is_optional: bool = False


class LockfileInfo(BaseModel):
    """Parsed metadata from poetry.lock or uv.lock."""

    file_path: str
    lock_type: str  # "poetry" or "uv"
    package_count: int = 0
    packages: dict[str, str] = Field(default_factory=dict)
    is_valid: bool = True


class EnvVarSpec(BaseModel):
    """Environment variable declaration parsed from .env.example or config files."""

    name: str
    has_default: bool = False
    is_empty_default: bool = True
    is_insecure_default: bool = False
    insecure_reason: str | None = None
    source_file: str
    line_number: int | None = None


class DockerfileInfo(BaseModel):
    """Static analysis summary of a Dockerfile."""

    file_path: str
    base_images: list[str] = Field(default_factory=list)
    unpinned_base_images: list[str] = Field(default_factory=list)
    unpinned_line: int | None = None
    has_user_directive: bool = False
    runs_as_root: bool = True
    has_healthcheck: bool = False
    copy_all_detected: bool = False
    copy_all_line: int | None = None
    risk_count: int = 0


class ComposeInfo(BaseModel):
    """Static analysis summary of a docker-compose.yml file."""

    file_path: str
    services: list[str] = Field(default_factory=list)
    unpinned_images: list[str] = Field(default_factory=list)
    referenced_env_vars: list[str] = Field(default_factory=list)
    insecure_env_vars: list[str] = Field(default_factory=list)
    is_valid: bool = True


class WorkflowInfo(BaseModel):
    """Static analysis summary of a GitHub Actions workflow YAML file."""

    file_path: str
    name: str | None = None
    triggers: list[str] = Field(default_factory=list)
    job_names: list[str] = Field(default_factory=list)
    has_test_job: bool = False
    has_dependency_caching: bool = False
    has_python_version_pin: bool = False
    has_deploy_without_environment: bool = False
    is_valid: bool = True


class MigrationInfo(BaseModel):
    """Static AST analysis summary of an Alembic migration file."""

    file_path: str
    revision: str | None = None
    down_revision: str | None = None
    has_upgrade: bool = False
    is_empty_upgrade: bool = False
    has_downgrade: bool = False
    is_empty_downgrade: bool = False
    destructive_operations: list[str] = Field(default_factory=list)
    is_valid: bool = True


class GitMetadata(BaseModel):
    """Safe Git commit and changed-file metadata."""

    is_git_repo: bool = False
    recent_commit_count: int = 0
    recent_changed_files: list[str] = Field(default_factory=list)
    infra_file_changes: list[str] = Field(default_factory=list)


class ParsedRepoData(BaseModel):
    """Aggregated parsed structures from all supported files in a repository."""

    dependencies: list[DependencySpec] = Field(default_factory=list)
    lockfiles: list[LockfileInfo] = Field(default_factory=list)
    env_vars: list[EnvVarSpec] = Field(default_factory=list)
    compose_env_vars: list[str] = Field(default_factory=list)
    dockerfiles: list[DockerfileInfo] = Field(default_factory=list)
    compose_files: list[ComposeInfo] = Field(default_factory=list)
    workflows: list[WorkflowInfo] = Field(default_factory=list)
    migrations: list[MigrationInfo] = Field(default_factory=list)
    risky_migration_file_count: int = 0
    has_alembic_setup: bool = False
    has_dockerignore: bool = False


class RepositorySnapshot(BaseModel):
    """Complete snapshot of a scanned repository and its parsed signals."""

    repo_path: str
    files: list[ScannedFile] = Field(default_factory=list)
    total_files_scanned: int = 0
    skipped_files: int = 0
    has_git_dir: bool = False
    has_dockerignore: bool = False
    git_metadata: GitMetadata = Field(default_factory=GitMetadata)
    parsed: ParsedRepoData = Field(default_factory=ParsedRepoData)
    warnings: list[str] = Field(default_factory=list)
