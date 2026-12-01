"""Safe Git metadata extraction using read-only git CLI commands."""

from __future__ import annotations

import subprocess
from pathlib import Path

from deployrisk.scanner.models import GitMetadata

_INFRA_FILENAMES = {
    "dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "requirements.txt",
    "pyproject.toml",
    "poetry.lock",
    "uv.lock",
    ".env.example",
    "alembic.ini",
}


def _is_infra_file(rel_path: str) -> bool:
    normalized = rel_path.replace("\\", "/").lower()
    name = normalized.rsplit("/", 1)[-1]
    if name in _INFRA_FILENAMES:
        return True
    if normalized.startswith(".github/workflows/"):
        return True
    if "/versions/" in normalized and ("alembic" in normalized or "migrations" in normalized):
        return True
    return False


def extract_git_metadata(repo_root: Path, max_commits: int = 20) -> GitMetadata:
    """Inspect recent commit count and changed files in a local Git repository.

    Never executes hooks or repository code. Returns empty metadata if `.git` is
    absent, `git` is unavailable, or the repository has no commits yet.
    """
    git_dir = repo_root / ".git"
    if not git_dir.exists():
        return GitMetadata(is_git_repo=False)

    try:
        count_proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-list", "--count", f"-n{max_commits}", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        if count_proc.returncode != 0:
            return GitMetadata(is_git_repo=True)
        commit_count = int(count_proc.stdout.strip() or "0")

        diff_proc = subprocess.run(
            [
                "git",
                "-C",
                str(repo_root),
                "log",
                f"-n{min(max_commits, 5)}",
                "--name-only",
                "--pretty=format:",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
        changed_files: list[str] = []
        if diff_proc.returncode == 0:
            seen: set[str] = set()
            for line in diff_proc.stdout.splitlines():
                cleaned = line.strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    changed_files.append(cleaned)

        infra_changes = [f for f in changed_files if _is_infra_file(f)]
        return GitMetadata(
            is_git_repo=True,
            recent_commit_count=commit_count,
            recent_changed_files=changed_files,
            infra_file_changes=infra_changes,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return GitMetadata(is_git_repo=True)
