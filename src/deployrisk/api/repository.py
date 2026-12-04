"""Restricted remote repository URL validation and shallow cloning."""

from __future__ import annotations

import ipaddress
import os
import socket
import subprocess
from pathlib import Path
from urllib.parse import urlsplit


class RepositoryCloneError(ValueError):
    """Raised when a remote repository cannot be safely cloned."""


def remove_repository_links(repository_path: Path) -> None:
    """Remove cloned symbolic links and junctions before the scanner reads files."""
    for current, directories, filenames in os.walk(repository_path, followlinks=False):
        current_path = Path(current)
        safe_directories: list[str] = []
        for name in directories:
            path = current_path / name
            is_junction = getattr(path, "is_junction", lambda: False)()
            if path.is_symlink() or is_junction:
                path.rmdir() if is_junction and not path.is_symlink() else path.unlink()
            elif name == ".git":
                continue
            else:
                safe_directories.append(name)
        directories[:] = safe_directories

        for name in filenames:
            path = current_path / name
            is_junction = getattr(path, "is_junction", lambda: False)()
            if path.is_symlink() or is_junction:
                path.rmdir() if is_junction and not path.is_symlink() else path.unlink()


def _validate_public_host(hostname: str) -> None:
    """Reject repository URLs resolving to local, private, or reserved networks."""
    try:
        addresses = {
            ipaddress.ip_address(result[4][0])
            for result in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        }
    except (OSError, ValueError) as exc:
        raise RepositoryCloneError("The repository host could not be resolved.") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise RepositoryCloneError("Repository URLs must resolve only to public IP addresses.")


def clone_repository(repository_url: str, destination: Path, timeout_seconds: int) -> Path:
    """Clone a public HTTPS repository into a fresh temporary workspace."""
    parsed = urlsplit(repository_url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.port not in {None, 443}
        or parsed.query
        or parsed.fragment
    ):
        raise RepositoryCloneError(
            "Only public HTTPS repository URLs without credentials are allowed."
        )
    _validate_public_host(parsed.hostname)

    home = destination.parent / "git-home"
    home.mkdir(mode=0o700)
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(home),
        "USERPROFILE": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
    }
    for variable in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
        if variable in os.environ:
            env[variable] = os.environ[variable]

    try:
        subprocess.run(
            [
                "git",
                "-c",
                "protocol.file.allow=never",
                "-c",
                f"core.hooksPath={os.devnull}",
                "-c",
                "http.followRedirects=false",
                "clone",
                "--depth=1",
                "--single-branch",
                "--no-recurse-submodules",
                "--",
                repository_url,
                str(destination),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout_seconds,
            check=True,
            shell=False,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise RepositoryCloneError(
            "Repository cloning exceeded the configured time limit."
        ) from exc
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RepositoryCloneError("The repository could not be cloned.") from exc
    return destination
