FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip wheel \
    --no-cache-dir \
    --retries 10 \
    --timeout 120 \
    --wheel-dir=/wheels \
    .

FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c AS runtime

ENV DEPLOYRISK_API_DB_PATH=/var/lib/deployrisk/api_history.db \
    DEPLOYRISK_MODEL_DIR=/app/models \
    DEPLOYRISK_API_ALLOWED_ORIGINS="" \
    DEPLOYRISK_API_MAX_UPLOAD_BYTES=52428800 \
    DEPLOYRISK_API_MAX_EXTRACTED_BYTES=209715200 \
    DEPLOYRISK_API_MAX_ARCHIVE_FILES=10000 \
    DEPLOYRISK_API_CLONE_TIMEOUT=60 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system --gid 10001 deployrisk \
    && useradd --system --uid 10001 --gid deployrisk \
        --home-dir /nonexistent --shell /usr/sbin/nologin deployrisk \
    && mkdir -p /var/lib/deployrisk \
    && chown deployrisk:deployrisk /var/lib/deployrisk

WORKDIR /app
COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels deployrisk \
    && rm -rf /wheels

USER deployrisk:deployrisk
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).read()"]

ENTRYPOINT ["python", "-m", "uvicorn"]
CMD ["deployrisk.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
