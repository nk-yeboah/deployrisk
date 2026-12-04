"""FastAPI application for secure, temporary repository scans."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from deployrisk import __version__
from deployrisk.api.archives import InvalidArchive, archive_format, extract_archive, save_upload
from deployrisk.api.config import ApiSettings
from deployrisk.api.models import (
    ErrorResponse,
    HealthResponse,
    RepositoryURLRequest,
    ScanHistoryPage,
    ScanResponse,
)
from deployrisk.api.repository import (
    RepositoryCloneError,
    clone_repository,
    remove_repository_links,
)
from deployrisk.api.storage import ApiScanStore
from deployrisk.checks import CheckRunner
from deployrisk.config import DeployRiskConfig, ScanConfig, TargetEnvironment
from deployrisk.explainers import ExplanationEngine
from deployrisk.features import FeatureExtractor
from deployrisk.models import predict_features
from deployrisk.scanner import RepositoryScanner
from deployrisk.schemas import ScanReport

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MULTIPART_OVERHEAD_BYTES = 1024 * 1024
_JSON_BODY_MAX_BYTES = 16 * 1024


class ApiError(Exception):
    """Expected client-facing API failure with a safe message."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class RequestContextMiddleware:
    """Assign request IDs and enforce a streaming request-body limit."""

    def __init__(self, app: Any, settings: ApiSettings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        supplied_id = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        request_id = supplied_id if _REQUEST_ID_RE.fullmatch(supplied_id) else str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        response_started = False

        async def send_with_request_id(message: dict) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                response_headers = list(message.get("headers", []))
                response_headers.append((b"x-request-id", request_id.encode("ascii")))
                message["headers"] = response_headers
            await send(message)

        content_length = headers.get(b"content-length", b"")
        content_type = headers.get(b"content-type", b"").split(b";", 1)[0].lower()
        if scope.get("path") == "/api/scan":
            max_body = (
                self.settings.max_upload_bytes + _MULTIPART_OVERHEAD_BYTES
                if content_type == b"multipart/form-data"
                else _JSON_BODY_MAX_BYTES
            )
            try:
                declared_length = int(content_length) if content_length else 0
            except ValueError:
                declared_length = max_body + 1
            if declared_length > max_body:
                await self._send_too_large(send_with_request_id, request_id)
                return
        else:
            max_body = 0

        body_size = 0

        async def limited_receive() -> dict:
            nonlocal body_size
            message = await receive()
            if message["type"] == "http.request":
                body_size += len(message.get("body", b""))
                if scope.get("path") == "/api/scan" and body_size > max_body:
                    raise _RequestTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send_with_request_id)
        except _RequestTooLarge:
            if not response_started:
                await self._send_too_large(send_with_request_id, request_id)

    @staticmethod
    async def _send_too_large(send: Any, request_id: str) -> None:
        body = json.dumps(
            {
                "error": {
                    "code": "request_too_large",
                    "message": "The request body exceeds the configured size limit.",
                },
                "request_id": request_id,
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class _RequestTooLarge(Exception):
    """Internal sentinel raised when a streamed request exceeds its limit."""


def _model_available(model_dir: Path) -> bool:
    """Check trusted artifact presence without loading pickle-based model data."""
    try:
        if model_dir.is_symlink():
            return False
        directory = model_dir.expanduser().resolve(strict=True)
        if not directory.is_dir():
            return False
        names = ("model.joblib", "feature_schema.json", "training_metadata.json")
        return all(
            not (directory / name).is_symlink() and (directory / name).is_file() for name in names
        )
    except OSError:
        return False


def _scan_repository(
    repository_path: Path,
    target: TargetEnvironment,
    include_ml: bool,
    settings: ApiSettings,
    request_id: str,
    store: ApiScanStore,
) -> ScanReport:
    """Run the existing scanner, checks, explanation engine, and optional predictor."""
    remove_repository_links(repository_path)
    config = DeployRiskConfig(scan=ScanConfig(target=target, offline=True))
    snapshot = RepositoryScanner(config=config.scan).scan(repository_path)
    features = FeatureExtractor().extract(snapshot)
    check_results = CheckRunner().run(snapshot, config)
    report = ExplanationEngine().explain(check_results, snapshot, config)
    report_data = report.model_dump(mode="python")
    report_data["repo_path"] = "repository"

    available = _model_available(settings.model_dir)
    if include_ml and available:
        try:
            assessment = predict_features(
                {**features.to_dict(), "deployment_target": target.value},
                settings.model_dir,
                report.data_coverage,
            )
        except (FileNotFoundError, ImportError, OSError, ValueError):
            report_data.update(
                {
                    "ml_enabled": False,
                    "ml_model_available": False,
                    "ml_assessment_note": (
                        "Optional ML assessment is unavailable; rule-based results are unchanged."
                    ),
                }
            )
        else:
            report_data.update(assessment)
    else:
        report_data.update(
            {
                "ml_enabled": False,
                "ml_model_available": available,
                "ml_assessment_note": (
                    "Optional ML assessment was not requested."
                    if not include_ml
                    else "Optional ML assessment is unavailable; rule-based results are unchanged."
                ),
            }
        )

    completed_report = ScanReport.model_validate(report_data)
    store.save(completed_report, request_id)
    return completed_report


def _parse_form_target(value: Any) -> TargetEnvironment:
    """Parse a multipart deployment target without echoing submitted data."""
    try:
        return TargetEnvironment(value or TargetEnvironment.PRODUCTION.value)
    except ValueError as exc:
        raise ApiError(
            422, "invalid_target", "target must be development, staging, or production."
        ) from exc


def _parse_form_bool(value: Any, field_name: str, default: bool) -> bool:
    """Parse the optional multipart include_ml field."""
    if value is None:
        return default
    if value.lower() in {"true", "1"}:
        return True
    if value.lower() in {"false", "0"}:
        return False
    raise ApiError(422, "invalid_request", f"{field_name} must be true or false.")


def create_app(
    settings: ApiSettings | None = None,
    store: ApiScanStore | None = None,
) -> FastAPI:
    """Create an API instance with injectable settings and SQLite storage."""
    api_settings = settings or ApiSettings.from_environment()
    scan_store = store or ApiScanStore(api_settings.db_path)
    application = FastAPI(
        title="DeployRisk API",
        version=__version__,
        description="Static repository deployment-risk assessments.",
    )
    application.state.settings = api_settings
    application.state.store = scan_store
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(api_settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
    )
    application.add_middleware(RequestContextMiddleware, settings=api_settings)

    @application.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {"code": exc.code, "message": exc.message},
                "request_id": request.state.request_id,
            },
        )

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_request",
                    "message": "The request does not match the expected schema.",
                },
                "request_id": request.state.request_id,
            },
        )

    @application.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        message = (
            "The requested resource was not found."
            if exc.status_code == 404
            else "The request could not be completed."
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {"code": code, "message": message},
                "request_id": request.state.request_id,
            },
        )

    def authenticate(request: Request, api_key: str | None) -> None:
        """Check the optional API key without retaining or logging its value."""
        expected_hash = request.app.state.settings.api_key_sha256
        if expected_hash is None:
            return
        if api_key is None:
            raise ApiError(401, "unauthorized", "A valid API key is required.")
        supplied_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(supplied_hash, expected_hash):
            raise ApiError(401, "unauthorized", "A valid API key is required.")

    @application.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        """Report non-sensitive service health and component availability."""
        return HealthResponse(
            status="ok",
            app_version=__version__,
            model_available=_model_available(application.state.settings.model_dir),
            rule_engine_available=True,
        )

    @application.post(
        "/api/scan",
        response_model=ScanResponse,
        responses={400: {"model": ErrorResponse}, 401: {"model": ErrorResponse}},
    )
    async def scan(request: Request, x_api_key: str | None = Header(default=None)) -> ScanReport:
        """Scan one uploaded archive or public HTTPS repository URL."""
        authenticate(request, x_api_key)
        content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
        request_id = request.state.request_id
        settings = request.app.state.settings
        stored_scans = request.app.state.store

        with tempfile.TemporaryDirectory(prefix="deployrisk-api-") as workdir:
            work_path = Path(workdir)
            if content_type == "application/json":
                try:
                    payload = RepositoryURLRequest.model_validate_json(await request.body())
                except (ValueError, TypeError) as exc:
                    raise ApiError(
                        422,
                        "invalid_request",
                        "Provide a valid HTTPS repository_url and optional target.",
                    ) from exc
                clone_path = work_path / "repository"
                try:
                    repository_path = await run_in_threadpool(
                        clone_repository,
                        str(payload.repository_url),
                        clone_path,
                        settings.clone_timeout_seconds,
                    )
                except RepositoryCloneError as exc:
                    status_code = 504 if "time limit" in str(exc) else 400
                    code = "clone_timeout" if status_code == 504 else "repository_unavailable"
                    raise ApiError(status_code, code, str(exc)) from exc
                return await run_in_threadpool(
                    _scan_repository,
                    repository_path,
                    payload.target,
                    payload.include_ml,
                    settings,
                    request_id,
                    stored_scans,
                )

            if content_type != "multipart/form-data":
                raise ApiError(
                    415,
                    "unsupported_media_type",
                    "Use application/json or multipart/form-data with an archive field.",
                )

            try:
                form = await request.form(max_files=1, max_fields=2, max_part_size=4096)
            except (ValueError, StarletteHTTPException) as exc:
                raise ApiError(
                    400, "invalid_multipart", "The multipart request is invalid."
                ) from exc
            if set(form.keys()) - {"archive", "target", "include_ml"}:
                raise ApiError(
                    400, "invalid_multipart", "Unexpected multipart fields were provided."
                )
            upload = form.get("archive")
            if not isinstance(upload, StarletteUploadFile):
                raise ApiError(
                    400, "missing_archive", "Provide one uploaded file in the archive field."
                )
            if not upload.filename:
                raise ApiError(400, "invalid_archive", "The uploaded archive filename is required.")
            try:
                format_name = archive_format(upload.filename, upload.content_type)
            except InvalidArchive as exc:
                raise ApiError(415, "invalid_archive", str(exc)) from exc
            target = _parse_form_target(form.get("target"))
            include_ml = _parse_form_bool(form.get("include_ml"), "include_ml", True)
            archive_path = work_path / ("upload.zip" if format_name == "zip" else "upload.tar.gz")
            try:
                await run_in_threadpool(
                    save_upload,
                    upload.file,
                    archive_path,
                    settings.max_upload_bytes,
                )
                repository_path = await run_in_threadpool(
                    extract_archive,
                    archive_path,
                    format_name,
                    work_path / "extracted",
                    settings.max_extracted_bytes,
                    settings.max_archive_files,
                )
            except InvalidArchive as exc:
                status_code = 413 if "size limit" in str(exc) else 400
                code = "archive_too_large" if status_code == 413 else "invalid_archive"
                raise ApiError(status_code, code, str(exc)) from exc
            finally:
                await upload.close()
            return await run_in_threadpool(
                _scan_repository,
                repository_path,
                target,
                include_ml,
                settings,
                request_id,
                stored_scans,
            )

    @application.get("/api/scans/{scan_id}", response_model=ScanResponse)
    async def get_scan(
        scan_id: str,
        request: Request,
        x_api_key: str | None = Header(default=None),
    ) -> ScanReport:
        """Retrieve one stored report by scan ID."""
        authenticate(request, x_api_key)
        report = await run_in_threadpool(request.app.state.store.get, scan_id)
        if report is None:
            raise ApiError(404, "not_found", "No scan report exists for that scan ID.")
        return report

    @application.get("/api/scans", response_model=ScanHistoryPage)
    async def list_scans(
        request: Request,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        x_api_key: str | None = Header(default=None),
    ) -> ScanHistoryPage:
        """Return paginated, secret-free scan-history summaries."""
        authenticate(request, x_api_key)
        items, total = await run_in_threadpool(request.app.state.store.list_page, limit, offset)
        return ScanHistoryPage(scans=items, total=total, limit=limit, offset=offset)

    return application


app = create_app()
