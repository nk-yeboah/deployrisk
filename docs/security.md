# Security and privacy

## Repository scanning

DeployRisk statically inspects repository files and does not execute repository code. File counts and per-file size are bounded by scanner configuration. Findings can include repository-relative file names, line numbers, dependency names, variable names, and configuration descriptions. Reports do not need environment-variable values; review generated reports before sharing them.

The local CLI saves scan history in SQLite by default (`deployrisk_history.db`). Treat that database and JSON reports as repository-analysis data and protect them according to your retention requirements.

## Uploaded archive handling

`POST /api/scan` accepts `.zip` and `.tar.gz` archives as multipart form uploads. The filename extension and, when provided, MIME type are checked, but MIME type is not treated as proof of archive contents. The service validates the actual archive format before extraction.

Archive members are validated individually. Absolute paths, drive-qualified paths, parent traversal, duplicate or conflicting file paths, symbolic links, hard links, and special files are rejected. The extraction target is a server-generated path inside a temporary workspace; the client filename is never used as a destination path. Extraction enforces the configured member count and expanded byte limit, including while copying decompressed data. Upload bytes are separately limited. The API closes uploads and temporary workspaces are removed after the request finishes.

Defaults:

| Environment variable | Default | Purpose |
|---|---:|---|
| `DEPLOYRISK_API_MAX_UPLOAD_BYTES` | 52,428,800 (50 MiB) | Maximum uploaded request archive size. |
| `DEPLOYRISK_API_MAX_EXTRACTED_BYTES` | 209,715,200 (200 MiB) | Maximum total expanded file bytes. |
| `DEPLOYRISK_API_MAX_ARCHIVE_FILES` | 10,000 | Maximum archive members. |

Reverse proxies should enforce request-body limits as well. These controls do not replace CPU, memory, concurrency, or rate limits at the service boundary.

## Repository URL scans

JSON URL scans require HTTPS, no embedded credentials, no query/fragment, and the default HTTPS port. The service resolves the host and rejects addresses that are not public; it clones shallowly into a temporary directory, disables Git hooks, redirects, file protocol access, LFS smudging, and submodules, and applies a timeout. Clone output is suppressed. Symbolic links and junctions in the resulting repository are removed before scanning.

These checks reduce risk but are not a complete network sandbox; DNS behavior can change between validation and connection. Run the API with restrictive outbound network policy and do not expose URL scanning to untrusted callers without appropriate abuse controls.

## API authentication and request handling

Authentication is optional. To enable it, configure `DEPLOYRISK_API_KEY_SHA256` with the lowercase or uppercase 64-character SHA-256 hex digest of the client key. The server hashes the supplied `X-API-Key` and compares digests in constant time; it does not store or log the raw key. Deliver keys through a secret manager or environment configuration, never commit them.

The API emits or accepts a bounded `X-Request-ID` for traceability and returns structured errors. It does not expose model directories, local filesystem paths, or key values in health responses.

## CORS and configuration

`DEPLOYRISK_API_ALLOWED_ORIGINS` is empty by default, so browser origins are not allowed unless explicitly listed. Configure a comma-separated set of explicit HTTP(S) origins. Wildcard origins are rejected, and credentials are disabled.

Relevant API environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `DEPLOYRISK_API_DB_PATH` | `deployrisk_api_history.db` | SQLite report-history path. |
| `DEPLOYRISK_MODEL_DIR` | `models` | Trusted model artifact directory. |
| `DEPLOYRISK_API_ALLOWED_ORIGINS` | empty | Explicit CORS allow-list. |
| `DEPLOYRISK_API_KEY_SHA256` | unset | Optional API key digest. |
| `DEPLOYRISK_API_MAX_UPLOAD_BYTES` | 52,428,800 | Archive upload cap. |
| `DEPLOYRISK_API_MAX_EXTRACTED_BYTES` | 209,715,200 | Expanded archive cap. |
| `DEPLOYRISK_API_MAX_ARCHIVE_FILES` | 10,000 | Archive member cap. |
| `DEPLOYRISK_API_CLONE_TIMEOUT` | 60 seconds | Public repository clone timeout (maximum 300). |

## Model-loading risks

Model persistence uses `joblib`, a pickle-based format. Loading a malicious model can execute arbitrary code. Load artifacts only from trusted sources, verify provenance and hashes through a trusted channel, and do not use model files from a scanned repository. The CLI's `--model-dir` and API's model directory are local operator configuration, not input to trust from API callers.

## GitHub Actions

The example workflow uses `pull_request`, not `pull_request_target`. Workflow-level permission is `read-all`; the test job receives `contents: read`, while only the scan/comment job receives `pull-requests: write`. PR source is checked out separately from the trusted base revision used for the scanner, action, and model, and checkout credentials are not persisted. The GitHub token is passed to the comment action, not the repository scan command. The action does not approve PRs or deploy infrastructure.

The action uploads a JSON report with a seven-day retention when enabled. The report can contain findings and repository-relative paths; treat artifacts as potentially sensitive. Fork pull requests may receive restricted tokens under GitHub policy, so commenting may not work in all repository settings.

Action and workflow configuration have local tests but have not been executed on GitHub Actions. Review pinned action versions and permissions against current organizational policy before enabling the workflow.

## Docker and temporary-file cleanup

The `Dockerfile`, `.dockerignore`, and `docker-compose.yml` are configured, and Docker Compose configuration was validated. Docker Hub access and retrieval of the pinned Python base image were verified. The Docker build reached dependency installation, but PyPI downloads timed out under unstable network conditions, including transient SSL/DNS errors; the smoke-test build command timed out after 900 seconds. The full image build and container runtime `/health` check remain unverified; do not claim a successful build or health check. Compose drops capabilities, uses a read-only root filesystem, and mounts persistent SQLite storage separately. Model artifacts are mounted read-only and are not baked into the image.

The [README's optional offline-build guidance](../README.md#offline-docker-build-optional) describes using a local wheelhouse with pip's `--no-index` and `--find-links` options. No wheelhouse is included.

Archive uploads and cloned repositories are processed in temporary workspaces that are removed after request handling. SQLite history is intentionally persistent until an operator removes or rotates the configured database/volume.

## Known limitations

- No application-level rate limiting or authentication-by-default is provided; enable the API key and place the service behind appropriate ingress controls when exposed.
- Public-host validation is not a substitute for network egress filtering or a hardened isolation boundary.
- Archive and clone byte/time limits do not bound every possible CPU or memory cost.
- Reports and SQLite history persist findings and must be managed as sensitive operational data.
- Synthetic model artifacts are not validated against real deployment outcomes.
- The full Docker image build and container runtime health check remain unverified because dependency downloads from PyPI timed out under unstable network conditions.
- GitHub-hosted workflow execution has not been verified.
