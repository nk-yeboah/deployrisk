"""RepositoryScanner: safely walks and parses a local Python web-app repository."""

from __future__ import annotations

import os
from pathlib import Path

from deployrisk.config import ScanConfig
from deployrisk.scanner.git_info import extract_git_metadata
from deployrisk.scanner.models import (
    FileType,
    ParsedRepoData,
    RepositorySnapshot,
    ScannedFile,
)
from deployrisk.scanner.parsers import (
    compute_risky_migration_file_count,
    is_alembic_migration_path,
    parse_alembic_migration,
    parse_docker_compose,
    parse_dockerfile,
    parse_env_example,
    parse_poetry_lock,
    parse_pyproject_toml,
    parse_requirements_txt,
    parse_uv_lock,
    parse_workflow_yml,
)

DEFAULT_IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
    }
)


def classify_file(rel_path: Path) -> FileType:
    """Classify a repository file path into a recognized FileType."""
    name = rel_path.name
    lower_name = name.lower()
    norm = rel_path.as_posix().lower()

    if lower_name == ".dockerignore":
        return FileType.DOCKERIGNORE
    if lower_name == ".env.example" or lower_name.startswith(".env.example."):
        return FileType.ENV_EXAMPLE
    if lower_name == "pyproject.toml":
        return FileType.PYPROJECT
    if lower_name == "poetry.lock":
        return FileType.POETRY_LOCK
    if lower_name == "uv.lock":
        return FileType.UV_LOCK
    if lower_name == "requirements.txt" or (
        lower_name.startswith("requirements") and lower_name.endswith(".txt")
    ):
        return FileType.REQUIREMENTS
    if lower_name == "dockerfile" or lower_name.startswith("dockerfile."):
        return FileType.DOCKERFILE
    if lower_name in {"docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}:
        return FileType.DOCKER_COMPOSE
    if norm.startswith(".github/workflows/") and rel_path.suffix.lower() in {".yml", ".yaml"}:
        return FileType.GITHUB_WORKFLOW
    if lower_name == "alembic.ini":
        return FileType.ALEMBIC_INI
    if is_alembic_migration_path(rel_path):
        return FileType.ALEMBIC_MIGRATION
    if rel_path.suffix.lower() == ".py":
        return FileType.PYTHON_SOURCE
    return FileType.OTHER


class RepositoryScanner:
    """Safely walks a local repository and extracts parsed deployment signals."""

    def __init__(
        self,
        config: ScanConfig | None = None,
        ignored_dirs: frozenset[str] = DEFAULT_IGNORED_DIRS,
    ) -> None:
        """Initialize the scanner with injected ScanConfig."""
        self.config = config or ScanConfig()
        self.ignored_dirs = ignored_dirs

    def scan(self, repo_path: Path) -> RepositorySnapshot:
        """Scan `repo_path` and return a structured `RepositorySnapshot`."""
        root = repo_path.resolve()
        if not root.exists():
            raise FileNotFoundError(f"Repository path does not exist: {repo_path}")
        if not root.is_dir():
            raise NotADirectoryError(f"Repository path is not a directory: {repo_path}")

        warnings: list[str] = []
        scanned_files: list[ScannedFile] = []
        skipped_files = 0
        raw_dockerfiles: list[tuple[str, str]] = []
        parsed = ParsedRepoData()

        has_git_dir = (root / ".git").exists()
        has_dockerignore = False

        for current_dir, dirs, filenames in os.walk(root):
            # Prune ignored directories in-place so os.walk never descends into them
            dirs[:] = sorted(d for d in dirs if d not in self.ignored_dirs)
            for filename in sorted(filenames):
                if len(scanned_files) >= self.config.max_files:
                    skipped_files += 1
                    continue

                full_path = Path(current_dir) / filename
                rel_path = full_path.relative_to(root)
                rel_str = rel_path.as_posix()

                try:
                    size_bytes = full_path.stat().st_size
                except OSError as exc:
                    warnings.append(f"{rel_str}: unable to stat file ({exc}).")
                    skipped_files += 1
                    continue

                file_type = classify_file(rel_path)
                is_oversized = size_bytes > self.config.max_file_size_bytes

                scanned_files.append(
                    ScannedFile(
                        relative_path=rel_str,
                        file_type=file_type,
                        size_bytes=size_bytes,
                        is_truncated=is_oversized,
                    )
                )

                if file_type == FileType.DOCKERIGNORE:
                    has_dockerignore = True
                    continue

                if is_oversized:
                    warnings.append(
                        f"{rel_str}: skipped parsing ({size_bytes} bytes exceeds "
                        f"limit of {self.config.max_file_size_bytes} bytes)."
                    )
                    continue

                if file_type in {FileType.OTHER, FileType.PYTHON_SOURCE}:
                    continue

                if file_type == FileType.ALEMBIC_INI:
                    parsed.has_alembic_setup = True
                    continue

                content = self._safe_read_text(full_path, rel_str, warnings)
                if content is None:
                    continue

                if file_type == FileType.REQUIREMENTS:
                    parsed.dependencies.extend(parse_requirements_txt(content, rel_str, warnings))
                elif file_type == FileType.PYPROJECT:
                    parsed.dependencies.extend(parse_pyproject_toml(content, rel_str, warnings))
                elif file_type == FileType.POETRY_LOCK:
                    parsed.lockfiles.append(parse_poetry_lock(content, rel_str, warnings))
                elif file_type == FileType.UV_LOCK:
                    parsed.lockfiles.append(parse_uv_lock(content, rel_str, warnings))
                elif file_type == FileType.ENV_EXAMPLE:
                    parsed.env_vars.extend(parse_env_example(content, rel_str, warnings))
                elif file_type == FileType.DOCKERFILE:
                    raw_dockerfiles.append((rel_str, content))
                elif file_type == FileType.DOCKER_COMPOSE:
                    compose_info = parse_docker_compose(content, rel_str, warnings)
                    parsed.compose_files.append(compose_info)
                    parsed.compose_env_vars.extend(compose_info.referenced_env_vars)
                elif file_type == FileType.GITHUB_WORKFLOW:
                    parsed.workflows.append(parse_workflow_yml(content, rel_str, warnings))
                elif file_type == FileType.ALEMBIC_MIGRATION:
                    parsed.has_alembic_setup = True
                    parsed.migrations.append(parse_alembic_migration(content, rel_str, warnings))

        if len(scanned_files) >= self.config.max_files and skipped_files > 0:
            warnings.append(
                f"Reached max_files limit ({self.config.max_files}); "
                f"{skipped_files} additional file(s) were skipped."
            )

        for df_path, df_content in raw_dockerfiles:
            parsed.dockerfiles.append(
                parse_dockerfile(df_content, df_path, has_dockerignore=has_dockerignore)
            )

        parsed.has_dockerignore = has_dockerignore
        parsed.compose_env_vars = sorted(set(parsed.compose_env_vars))
        parsed.risky_migration_file_count = compute_risky_migration_file_count(parsed.migrations)

        git_metadata = extract_git_metadata(root, max_commits=self.config.max_commits)

        return RepositorySnapshot(
            repo_path=str(root),
            files=scanned_files,
            total_files_scanned=len(scanned_files),
            skipped_files=skipped_files,
            has_git_dir=has_git_dir,
            has_dockerignore=has_dockerignore,
            git_metadata=git_metadata,
            parsed=parsed,
            warnings=warnings,
        )

    @staticmethod
    def _safe_read_text(path: Path, rel_str: str, warnings: list[str]) -> str | None:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            warnings.append(f"{rel_str}: unable to read file ({exc}).")
            return None
