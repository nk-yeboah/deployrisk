"""Environment-backed settings for the DeployRisk API."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApiSettings(BaseModel):
    """Validated API limits and trusted local configuration."""

    model_config = ConfigDict(frozen=True)

    db_path: Path = Path("deployrisk_api_history.db")
    model_dir: Path = Path("models")
    api_key_sha256: str | None = None
    allowed_origins: tuple[str, ...] = ()
    max_upload_bytes: int = Field(default=50 * 1024 * 1024, ge=1)
    max_extracted_bytes: int = Field(default=200 * 1024 * 1024, ge=1)
    max_archive_files: int = Field(default=10_000, ge=1)
    clone_timeout_seconds: int = Field(default=60, ge=1, le=300)

    @model_validator(mode="after")
    def validate_settings(self) -> ApiSettings:
        """Reject unsafe API key hashes and permissive CORS origins."""
        if self.api_key_sha256 is not None:
            if not re.fullmatch(r"[a-fA-F0-9]{64}", self.api_key_sha256):
                raise ValueError("api_key_sha256 must be a 64-character SHA-256 hex digest.")
            object.__setattr__(self, "api_key_sha256", self.api_key_sha256.lower())

        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if (
                origin == "*"
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError("allowed_origins must contain explicit HTTP(S) origins only.")
        return self

    @classmethod
    def from_environment(cls) -> ApiSettings:
        """Create settings from documented environment variables."""
        raw_origins = os.environ.get("DEPLOYRISK_API_ALLOWED_ORIGINS", "")
        return cls(
            db_path=Path(os.environ.get("DEPLOYRISK_API_DB_PATH", "deployrisk_api_history.db")),
            model_dir=Path(os.environ.get("DEPLOYRISK_MODEL_DIR", "models")),
            api_key_sha256=os.environ.get("DEPLOYRISK_API_KEY_SHA256") or None,
            allowed_origins=tuple(
                origin.strip() for origin in raw_origins.split(",") if origin.strip()
            ),
            max_upload_bytes=int(
                os.environ.get("DEPLOYRISK_API_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))
            ),
            max_extracted_bytes=int(
                os.environ.get("DEPLOYRISK_API_MAX_EXTRACTED_BYTES", str(200 * 1024 * 1024))
            ),
            max_archive_files=int(os.environ.get("DEPLOYRISK_API_MAX_ARCHIVE_FILES", "10000")),
            clone_timeout_seconds=int(os.environ.get("DEPLOYRISK_API_CLONE_TIMEOUT", "60")),
        )
