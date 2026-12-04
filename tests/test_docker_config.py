"""Static checks for secure Docker packaging defaults."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).parents[1]


def test_dockerfile_uses_non_root_user_and_healthcheck() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12.12-slim-bookworm" in dockerfile
    image_refs = [
        line.split("FROM ", 1)[1].split(" AS ", 1)[0]
        for line in dockerfile.splitlines()
        if line.startswith("FROM ")
    ]
    assert len(image_refs) == 2
    assert image_refs[0] == image_refs[1]
    assert all(
        re.fullmatch(r"python:3\.12\.12-slim-bookworm@sha256:[0-9a-f]{64}", image_ref)
        for image_ref in image_refs
    )
    assert "\nUSER deployrisk:deployrisk\n" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "uvicorn" in dockerfile
    assert "COPY --from=builder /wheels /wheels" in dockerfile
    assert "chown deployrisk:deployrisk /var/lib/deployrisk" in dockerfile
    assert "DEPLOYRISK_API_DB_PATH=/var/lib/deployrisk/api_history.db" in dockerfile


def test_docker_builder_retries_slow_pypi_connections() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "PIP_DEFAULT_TIMEOUT=120" in dockerfile
    assert "PIP_RETRIES=10" in dockerfile

    normalized = dockerfile.replace("\\\n", " ")
    assert re.search(
        r"RUN python -m pip wheel\s+--no-cache-dir\s+--retries 10\s+"
        r"--timeout 120\s+--wheel-dir=/wheels\s+\.",
        normalized,
    )


def test_dockerignore_excludes_local_and_development_content() -> None:
    ignored = set((ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines())
    assert {
        ".git",
        ".venv",
        "__pycache__",
        "tests",
        "data",
        "models",
        "docs",
        "examples",
    } <= ignored
    assert "*_report.json" in ignored
    assert "*.db" in ignored
    assert ".env" in ignored


def test_compose_has_only_api_port_and_no_hardcoded_secrets() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert set(compose["services"]) == {"api"}
    api = compose["services"]["api"]
    assert api["build"]["context"] == "."
    assert len(api["ports"]) == 1
    assert api["ports"][0] == "127.0.0.1:${DEPLOYRISK_API_PORT:-8000}:8000"
    assert "privileged" not in api
    assert all("/var/run/docker.sock" not in volume for volume in api.get("volumes", []))
    environment = api["environment"]
    assert {
        "DEPLOYRISK_API_DB_PATH",
        "DEPLOYRISK_MODEL_DIR",
        "DEPLOYRISK_API_ALLOWED_ORIGINS",
        "DEPLOYRISK_API_KEY_SHA256",
        "DEPLOYRISK_API_MAX_UPLOAD_BYTES",
        "DEPLOYRISK_API_MAX_EXTRACTED_BYTES",
        "DEPLOYRISK_API_MAX_ARCHIVE_FILES",
        "DEPLOYRISK_API_CLONE_TIMEOUT",
    } <= set(environment)
    assert environment["DEPLOYRISK_API_KEY_SHA256"] == "${DEPLOYRISK_API_KEY_SHA256:-}"
    assert environment["DEPLOYRISK_API_ALLOWED_ORIGINS"] == ("${DEPLOYRISK_API_ALLOWED_ORIGINS:-}")
    assert all(
        "$" in value or key not in {"DEPLOYRISK_API_KEY_SHA256"}
        for key, value in environment.items()
    )
    assert any(volume.endswith(":/app/models:ro") for volume in api["volumes"])


def test_docker_smoke_script_documents_skip_code_and_returns_it_without_docker(
    monkeypatch,
    capsys,
) -> None:
    script_path = ROOT / "scripts" / "docker_smoke_test.py"
    spec = importlib.util.spec_from_file_location("docker_smoke_test", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.shutil, "which", lambda _name: None)

    assert module.main() == 77
    assert "exit code 77" in capsys.readouterr().out
