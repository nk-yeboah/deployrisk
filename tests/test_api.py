"""Security and behavior tests for the DeployRisk HTTP API."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from deployrisk.api.app import create_app
from deployrisk.api.config import ApiSettings

FIXTURES = Path(__file__).parent / "fixtures"


def _zip_repository(root: Path, *, traversal: str | None = None) -> bytes:
    """Create an in-memory archive from fixture files or one malicious path."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        if traversal is not None:
            archive.writestr(traversal, "outside")
        else:
            for path in root.rglob("*"):
                if path.is_file() and ".git" not in path.parts:
                    archive.write(path, path.relative_to(root).as_posix())
    return buffer.getvalue()


def _client(tmp_path: Path, **setting_overrides: object) -> TestClient:
    settings = ApiSettings(db_path=tmp_path / "api.db", **setting_overrides)
    return TestClient(create_app(settings))


def _upload(
    client: TestClient,
    data: bytes,
    filename: str = "repository.zip",
    content_type: str = "application/zip",
    headers: dict[str, str] | None = None,
):
    return client.post(
        "/api/scan",
        files={"archive": (filename, data, content_type)},
        headers=headers,
    )


def test_health_endpoint_is_non_sensitive_and_reports_capabilities(tmp_path: Path) -> None:
    with _client(tmp_path, model_dir=tmp_path / "missing-model") as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-request-id"]
    assert response.json() == {
        "status": "ok",
        "app_version": "0.1.0",
        "model_available": False,
        "rule_engine_available": True,
    }


def test_successful_archive_scan_is_persisted_and_path_is_private(tmp_path: Path) -> None:
    archive = _zip_repository(FIXTURES / "risky_app")
    with _client(tmp_path) as client:
        response = _upload(client, archive, headers={"x-request-id": "api-test-123"})
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["scan_id"]
        assert report["repo_path"] == "repository"
        assert report["risk_score"] == 95.0
        assert response.headers["x-request-id"] == "api-test-123"
        assert str(tmp_path) not in response.text

        restored = client.get(f"/api/scans/{report['scan_id']}")
        assert restored.status_code == 200
        assert restored.json() == report


def test_repository_url_scan_uses_temporary_clone_and_validated_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import deployrisk.api.app as api_app

    calls: list[tuple[str, Path, int]] = []

    def fake_clone(url: str, destination: Path, timeout: int) -> Path:
        calls.append((url, destination, timeout))
        return FIXTURES / "clean_fastapi"

    monkeypatch.setattr(api_app, "clone_repository", fake_clone)
    with _client(tmp_path, clone_timeout_seconds=17) as client:
        response = client.post(
            "/api/scan",
            json={
                "repository_url": "https://github.com/example/project.git",
                "target": "staging",
                "include_ml": False,
            },
        )
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["target"] == "staging"
    assert report["ml_enabled"] is False
    assert calls[0][0] == "https://github.com/example/project.git"
    assert calls[0][1].name == "repository"
    assert calls[0][2] == 17
    assert not calls[0][1].exists()


def test_repository_url_scan_removes_symlinks_before_scanning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import deployrisk.api.app as api_app

    repository = tmp_path / "repo"
    repository.mkdir()
    (repository / "requirements.txt").write_text("fastapi==0.1.0\n", encoding="utf-8")
    outside = tmp_path / "outside.env"
    outside.write_text("DEBUG=true\nSECRET_KEY=never-read\n", encoding="utf-8")
    link_path = repository / ".env.example"
    try:
        link_path.symlink_to(outside)
    except OSError:
        link_path.write_text(outside.read_text(encoding="utf-8"), encoding="utf-8")
        original_is_symlink = Path.is_symlink

        def is_test_symlink(path: Path) -> bool:
            return path == link_path or original_is_symlink(path)

        monkeypatch.setattr(Path, "is_symlink", is_test_symlink)
    monkeypatch.setattr(api_app, "clone_repository", lambda _url, _path, _timeout: repository)

    with _client(tmp_path / "api") as client:
        response = client.post(
            "/api/scan",
            json={"repository_url": "https://github.com/example/project.git"},
        )
    assert response.status_code == 200
    assert not (repository / ".env.example").exists()
    assert "SECRET_KEY" not in response.text
    assert "DEBUG defaults" not in response.text


def test_rejects_invalid_archive_type_and_mime_mismatch(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        unsupported = _upload(
            client, b"not an archive", "repository.rar", "application/octet-stream"
        )
        mismatch = _upload(client, b"not an archive", "repository.zip", "application/pdf")
    assert unsupported.status_code == 415
    assert unsupported.json()["error"]["code"] == "invalid_archive"
    assert mismatch.status_code == 415


def test_rejects_oversized_archive(tmp_path: Path) -> None:
    payload = _zip_repository(FIXTURES / "clean_fastapi")
    with _client(tmp_path, max_upload_bytes=100) as client:
        response = _upload(client, payload)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "archive_too_large"


def test_streamed_request_body_limit_without_content_length(tmp_path: Path) -> None:
    limit = 100 + 1024 * 1024
    with _client(tmp_path, max_upload_bytes=100) as client:
        response = client.post(
            "/api/scan",
            content=iter([b"x" * (limit + 1)]),
            headers={"content-type": "multipart/form-data; boundary=unused"},
        )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_rejects_excessive_extracted_size(tmp_path: Path) -> None:
    payload = _zip_repository(FIXTURES / "clean_fastapi")
    with _client(tmp_path, max_extracted_bytes=10) as client:
        response = _upload(client, payload)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "archive_too_large"


def test_rejects_path_traversal_archive_member(tmp_path: Path) -> None:
    archive = _zip_repository(FIXTURES / "clean_fastapi", traversal="../escape.txt")
    escaped_path = tmp_path.parent / "escape.txt"
    with _client(tmp_path) as client:
        response = _upload(client, archive)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_archive"
    assert not escaped_path.exists()


def test_unknown_scan_id_returns_structured_not_found(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.get("/api/scans/scan-does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_scan_history_is_paginated_without_repository_paths(tmp_path: Path) -> None:
    archive = _zip_repository(FIXTURES / "clean_fastapi")
    with _client(tmp_path) as client:
        first = _upload(client, archive)
        second = _upload(client, archive)
        assert first.status_code == second.status_code == 200
        page = client.get("/api/scans?limit=1&offset=0")
        assert page.status_code == 200
        result = page.json()
        assert result["total"] == 2
        assert result["limit"] == 1
        assert result["offset"] == 0
        assert len(result["scans"]) == 1
        assert "repo_path" not in page.text
        next_page = client.get("/api/scans?limit=1&offset=1")
    assert next_page.status_code == 200
    assert next_page.json()["scans"][0]["scan_id"] != result["scans"][0]["scan_id"]


def test_optional_api_key_authentication(tmp_path: Path) -> None:
    key = "test-api-key"
    key_hash = hashlib.sha256(key.encode()).hexdigest()
    with _client(tmp_path, api_key_sha256=key_hash) as client:
        unauthorized = client.get("/api/scans")
        wrong_key = client.get("/api/scans", headers={"X-API-Key": "wrong"})
        authorized = client.get("/api/scans", headers={"X-API-Key": key})
    assert unauthorized.status_code == 401
    assert wrong_key.status_code == 401
    assert authorized.status_code == 200
    assert key not in authorized.text


def test_ml_model_unavailable_falls_back_to_rule_engine(tmp_path: Path) -> None:
    archive = _zip_repository(FIXTURES / "risky_app")
    with _client(tmp_path, model_dir=tmp_path / "missing-model") as client:
        response = _upload(client, archive)
    assert response.status_code == 200
    report = response.json()
    assert report["ml_enabled"] is False
    assert report["ml_model_available"] is False
    assert report["risk_score"] == 95.0
    assert report["top_risk_factors"]
    assert "unavailable" in report["ml_assessment_note"]


def test_tar_gz_archive_scan_and_symlink_rejection(tmp_path: Path) -> None:
    import tarfile

    archive_buffer = io.BytesIO()
    with tarfile.open(fileobj=archive_buffer, mode="w:gz") as archive:
        source = FIXTURES / "clean_fastapi" / "requirements.txt"
        archive.add(source, arcname="repository/requirements.txt")
    with _client(tmp_path) as client:
        response = _upload(
            client,
            archive_buffer.getvalue(),
            "repository.tar.gz",
            "application/gzip",
        )
    assert response.status_code == 200, response.text

    malicious_buffer = io.BytesIO()
    with tarfile.open(fileobj=malicious_buffer, mode="w:gz") as archive:
        link = tarfile.TarInfo("../outside")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        archive.addfile(link)
    with _client(tmp_path / "second") as client:
        rejected = _upload(
            client,
            malicious_buffer.getvalue(),
            "repository.tar.gz",
            "application/gzip",
        )
    assert rejected.status_code == 400


def test_api_json_errors_are_structured(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post("/api/scan", json={"repository_url": "http://127.0.0.1/repo"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_request"
    assert body["request_id"]
    assert "http://127.0.0.1" not in json.dumps(body)


def test_cors_rejects_wildcard_configuration(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="explicit HTTP"):
        ApiSettings(db_path=tmp_path / "api.db", allowed_origins=("*",))
