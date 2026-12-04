"""Build and smoke-test DeployRisk's Docker image.

Exit code 77 means Docker or its daemon is unavailable and the test was skipped.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

SKIP_EXIT_CODE = 77
IMAGE_TAG = "deployrisk:local"
CONTAINER_PREFIX = "deployrisk-smoke-"
HEALTH_TIMEOUT_SECONDS = 90


def _docker_ready() -> bool:
    """Return whether both the Docker CLI and daemon are usable."""
    if shutil.which("docker") is None:
        return False
    try:
        result = subprocess.run(
            ["docker", "info"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _build_image(repository_root: Path) -> None:
    """Build the local verification image."""
    subprocess.run(
        ["docker", "build", "--tag", IMAGE_TAG, "."],
        cwd=repository_root,
        check=True,
        timeout=900,
    )


def _start_container(container_name: str) -> int:
    """Start a temporary container and return its loopback host port."""
    subprocess.run(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--name",
            container_name,
            "--publish",
            "127.0.0.1::8000",
            "--env",
            "DEPLOYRISK_API_DB_PATH=/tmp/deployrisk-smoke.db",
            "--env",
            "DEPLOYRISK_MODEL_DIR=/app/models",
            IMAGE_TAG,
        ],
        check=True,
        timeout=60,
    )
    try:
        port_result = subprocess.run(
            ["docker", "port", container_name, "8000/tcp"],
            capture_output=True,
            check=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        subprocess.run(
            ["docker", "stop", "--time", "5", container_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=15,
        )
        subprocess.run(
            ["docker", "rm", "--force", container_name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=15,
        )
        raise
    address = port_result.stdout.strip().splitlines()[0]
    return int(address.rsplit(":", 1)[1])


def _wait_for_health(port: int) -> dict[str, object]:
    """Wait for an HTTP 200 response from the container's health endpoint."""
    url = f"http://127.0.0.1:{port}/health"
    deadline = time.monotonic() + HEALTH_TIMEOUT_SECONDS
    last_error: OSError | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status != 200:
                    raise RuntimeError(f"Health endpoint returned HTTP {response.status}.")
                payload = json.loads(response.read())
                if payload.get("status") != "ok":
                    raise RuntimeError("Health endpoint returned an unexpected response.")
                return payload
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            time.sleep(2)
    raise RuntimeError(f"Container did not become healthy within the timeout: {last_error}")


def main() -> int:
    """Run the Docker build/runtime smoke test or return the documented skip code."""
    if not _docker_ready():
        print(
            "SKIP: Docker CLI or daemon is unavailable; Docker smoke test skipped "
            f"(exit code {SKIP_EXIT_CODE})."
        )
        return SKIP_EXIT_CODE

    repository_root = Path(__file__).resolve().parents[1]
    container_name = f"{CONTAINER_PREFIX}{uuid.uuid4().hex[:12]}"
    container_started = False
    try:
        print(f"Building {IMAGE_TAG}...")
        _build_image(repository_root)
        port = _start_container(container_name)
        container_started = True
        health = _wait_for_health(port)
        print(f"Health check passed: {json.dumps(health, sort_keys=True)}")
        return 0
    finally:
        if container_started:
            subprocess.run(
                ["docker", "stop", "--time", "5", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=15,
            )
            subprocess.run(
                ["docker", "rm", "--force", container_name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=15,
            )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        print(f"Docker smoke test failed: {exc}", file=sys.stderr)
        sys.exit(1)
