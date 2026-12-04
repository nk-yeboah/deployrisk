# DeployRisk

DeployRisk statically scans Python application repositories for signals associated with deployment or CI failures. Its transparent rule-based assessment reports a 0–100 risk score, evidence, and remediation guidance; an optional, separately labeled machine-learning estimate is available for experimentation. The included baseline model is trained only on synthetic data, so its metrics and predictions are not evidence of real-world performance.

## Why DeployRisk?

Deployment failures can arise from preventable repository issues: missing configuration, unpinned dependencies, unsafe container defaults, incomplete CI checks, or risky migrations. DeployRisk brings these signals together in a repeatable local scan and makes the evidence visible instead of hiding it behind a single opaque prediction.

## Features

- Static checks for dependencies, configuration, Dockerfiles, CI workflows, Git changes, and database migrations.
- Rule-based risk score, category evidence, confidence, top contributing factors, and recommendations.
- Opt-in ML failure and category estimates that do not replace rule-based results.
- Reproducible, clearly labeled synthetic data generation and repository-grouped model evaluation.
- FastAPI endpoints for archive or public HTTPS repository scans, health, and SQLite-backed scan history.
- Non-root Docker image, local Compose configuration, and a pull-request GitHub Action.

## Architecture

```mermaid
flowchart LR
    Repo[Repository snapshot] --> Scanner[Scanner and parsers]
    Archive[ZIP or tar.gz upload] --> API[FastAPI service]
    URL[Public HTTPS repository URL] --> API
    API --> Scanner
    Scanner --> Checks[Static checks]
    Scanner --> Features[Feature extractor]
    Checks --> Explain[Rule-based explanation]
    Features --> ML[Optional synthetic-trained model]
    Explain --> CLI[CLI report]
    ML --> CLI
    Explain --> APIReport[API report and SQLite history]
    ML --> APIReport
    PR[Pull request workflow] --> Action[GitHub Action]
    Action --> Scanner
    Action --> Comment[Summary comment and JSON artifact]
```

See [docs/architecture.md](docs/architecture.md) for component responsibilities, data flows, and security boundaries.

## Example output

Example excerpts from scans of the committed fixtures:

```text
$ deployrisk scan tests/fixtures/clean_fastapi --format rich
Risk Score: 0.0/100 (LOW)
Target: production | Confidence: MEDIUM (coverage 100%)
No static deployment risk factors detected.

$ deployrisk scan tests/fixtures/risky_app --format rich
Risk Score: 95.0/100 (CRITICAL)
Target: production | Confidence: HIGH (coverage 100%)
Top factors include missing environment variables, risky migrations,
DEBUG=true, and unpinned dependencies.
```

Rule-based values above are from the repository fixtures. ML output is an additional estimate, not a replacement for these results.

## Prerequisites

- Python 3.11 or newer (the project supports Python 3.11+).
- Git for repository metadata and URL scans.
- Docker and the Docker Compose plugin only if using the container configuration.

## Installation

From the repository root, create and activate a virtual environment:

```bash
python -m venv .venv
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Windows Command Prompt:

```bat
.venv\Scripts\activate.bat
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the package and development tools:

```bash
pip install -e ".[dev]"
pytest -q
```

## Quick start

Run the rule-based scans first. They do not load an ML model:

```bash
deployrisk scan tests/fixtures/clean_fastapi --format json
deployrisk scan tests/fixtures/risky_app --format json
```

Opt in to the separate ML assessment:

```bash
deployrisk scan tests/fixtures/risky_app --format json --ml
```

The ML assessment requires trusted model artifacts under `models/` by default. Change the directory with `--model-dir`. The rule-based `risk_score`, category evidence, factors, and recommendations remain separate from the ML fields. The ML failure classification threshold is 0.5.

## CLI reference

| Command | Purpose |
|---|---|
| `deployrisk scan [PATH]` | Scan a local repository; the path defaults to the current directory. |
| `deployrisk scan PATH --target development\|staging\|production` | Select a deployment target. |
| `deployrisk scan PATH --format rich\|json` | Select human-readable or JSON output. |
| `deployrisk scan PATH --format json --output report.json` | Write a JSON report to a file as well as standard output. |
| `deployrisk scan PATH --ml --model-dir models` | Add an opt-in assessment from a trusted local model. |
| `deployrisk generate-synthetic-data` | Generate a synthetic CSV and SHA-256 metadata sidecar. |
| `deployrisk train --data CSV --output models` | Train, calibrate, evaluate, and persist the baseline model. |
| `deployrisk explain SCAN_ID` | Retrieve a saved CLI scan report from SQLite. |

Important scan defaults: production target, Rich output, and ML disabled. Run `deployrisk --help` or `deployrisk scan --help` for the installed CLI's full options.

## API reference

Start the API from the repository root after installing the package:

```bash
uvicorn deployrisk.api.app:app --reload
```

The service listens on `http://127.0.0.1:8000` by default in Uvicorn's reload mode.

| Endpoint | Description |
|---|---|
| `GET /health` | Service version and rule-engine/model availability; no paths or secrets. |
| `POST /api/scan` | Scan a multipart archive or a JSON public HTTPS repository URL. |
| `GET /api/scans/{scan_id}` | Retrieve a stored report by scan ID. |
| `GET /api/scans?limit=20&offset=0` | Return paginated scan-history summaries. |

The archive endpoint accepts `.zip` and `.tar.gz` uploads. It enforces upload, expanded-size, and archive-member limits, rejects unsafe paths and archive links, extracts in a temporary directory, and returns the structured scan report including a `scan_id`. Example using curl:

```bash
curl -F "archive=@repository.zip" \
  -F "target=production" \
  -F "include_ml=true" \
  http://127.0.0.1:8000/api/scan
```

Example JSON URL scan:

```bash
curl -H "Content-Type: application/json" \
  -d '{"repository_url":"https://github.com/OWNER/REPOSITORY","target":"staging","include_ml":true}' \
  http://127.0.0.1:8000/api/scan
```

URL scans are restricted to credential-free public HTTPS repository URLs that resolve to public addresses; cloning is shallow, time-bounded, and does not recurse into submodules. If `DEPLOYRISK_API_KEY_SHA256` is configured, send the original key in the `X-API-Key` header. The API stores reports in SQLite. See [docs/security.md](docs/security.md) for limits and operational cautions.

## Docker

Build and run locally:

```bash
docker compose up --build
```

The API is bound to loopback port 8000 by default. Set `DEPLOYRISK_API_PORT` to choose another host port. Compose persists SQLite history in a named volume and mounts `./models` read-only; model artifacts are not copied into the image. Configure settings using a local `.env` file or environment variables. Do not commit secrets.

The `Dockerfile`, `.dockerignore`, and `docker-compose.yml` are configured, and the Docker Compose configuration was validated. Docker Hub access and retrieval of the pinned Python base image were verified. The Docker build reached dependency installation, but downloads from PyPI encountered unstable network conditions (including transient SSL/DNS errors) and the build timed out after 900 seconds. The full image build and container runtime `/health` check remain **unverified**; do not infer that the image was built or the health check passed.

```bash
python scripts/docker_smoke_test.py
```

The smoke-test script is available and performs the full image build, starts a temporary container, and checks `/health` when a stable network is available. It exits with code 77 when Docker or its daemon is unavailable.

### Offline Docker build (optional)

If PyPI access is unreliable, prepare a local wheelhouse containing the project dependencies and use pip's `--no-index` and `--find-links` options to install/build from those local wheels. The wheelhouse must be compatible with the image's Python version and platform. This is an operator-side workaround; this repository does not include or commit a wheelhouse, and the Dockerfile is unchanged for this option.

## GitHub Action

The reusable composite action is at `.github/actions/deployrisk`. A minimal use from a workflow in this repository:

```yaml
permissions:
  contents: read
  pull-requests: write

steps:
  - uses: actions/checkout@v4
    with:
      persist-credentials: false
  - uses: ./.github/actions/deployrisk
    with:
      target: production
      fail-on-risk-level: high
      model-dir: models
      upload-artifact: "true"
```

The action installs the checked-out project, scans with ML enabled, uploads the JSON report when requested, posts a concise pull-request comment, and can fail based on the **rule-based** risk level. The sample workflow at `.github/workflows/deployrisk.yml` runs tests first and grants pull-request write permission only to its scan/comment job. It uses `pull_request`, not `pull_request_target`, and does not deploy infrastructure.

The optional `api-key` input is not used by local scans; there is no external DeployRisk API integration in this action. The action and workflow have static configuration tests, but **GitHub Actions execution has not been verified**. Review the permission model and fork-PR behavior in your repository before enabling it.

## Model training

Regenerate the reproducible synthetic dataset and train the baselines:

```bash
deployrisk generate-synthetic-data --samples 5000 --seed 42 --output data/synthetic_dataset.csv
deployrisk train --data data/synthetic_dataset.csv --output models
```

Generation writes a metadata sidecar containing the synthetic-data label, configuration, schema version, and SHA-256 hash. Training writes `model.joblib`, `feature_schema.json`, `training_metadata.json`, and JSON/Markdown evaluation reports. The committed model and dataset were generated synthetically; their recorded dataset hash is `f1503e36f4cc6e4cf853134bce5018dcc85bb877a04065b7e84fb3ca64b853eb`. These artifacts are provided for reproducibility and demonstrations, not as validated production models.

## Dataset provenance and disclosure

The included 5,000 snapshots are generated from the same feature-extraction and static-check logic used by scans. Labels are sampled from modeled risk signals with controlled noise; they are not observed CI or deployment outcomes. Dataset and evaluation metadata explicitly label them synthetic. **Metrics do not represent real-world performance.** See [docs/data.md](docs/data.md) and [docs/model_evaluation.md](docs/model_evaluation.md).

## Security and privacy

- Scans inspect repository files; they do not execute repository code.
- The API treats uploaded archive members as untrusted and uses temporary workspaces and configured limits.
- URL scans clone public HTTPS repositories only, with a timeout. Deploy behind suitable network egress controls.
- API keys are compared using a configured SHA-256 digest; provide the digest through environment configuration, not source control.
- CORS allows no origins by default. Configure explicit origins only when browser access is needed.
- Reports and local scan history may contain repository-relative file paths and findings. Review them before sharing.
- `joblib` model artifacts are pickle-based. Only load models from trusted sources.

## Testing

```bash
pytest -q
python -m compileall -q src tests
ruff check src/deployrisk/api tests/test_api.py scripts/docker_smoke_test.py tests/test_docker_config.py tests/test_github_action.py

deployrisk scan tests/fixtures/clean_fastapi --format json
deployrisk scan tests/fixtures/risky_app --format json
deployrisk scan tests/fixtures/risky_app --format json --ml
```

The automated suite includes API, archive-safety, CLI, model, Docker-configuration, and GitHub Action configuration tests. Those tests do not constitute a Docker image run or a GitHub-hosted workflow run.

## Project structure

```text
src/deployrisk/       Scanner, checks, explanations, CLI, API, and model pipeline
tests/                Unit/integration tests and clean/risky repository fixtures
data/                 Synthetic CSV and its provenance metadata
models/               Trained baseline, schema, metadata, and evaluation reports
docs/                 Architecture, data, evaluation, security, and demo documentation
.github/actions/      Reusable DeployRisk composite action
.github/workflows/    Pull-request example workflow
Dockerfile            Non-root API image definition
docker-compose.yml    Local API and SQLite volume configuration
```

## Limitations

- Static checks cannot establish runtime behavior, deployment environment state, or actual incident outcomes.
- The ML model is trained and evaluated only on synthetic data whose labels encode the same signal assumptions being evaluated.
- Repository-group splits reduce snapshot leakage but do not measure temporal or organization-level generalization.
- Category prediction is substantially weaker than binary failure prediction in the current synthetic evaluation.
- URL scans require network access; archive size limits and timeouts do not replace service-level rate limiting or network isolation.
- Docker runtime and GitHub-hosted workflow execution have not been verified.

## Roadmap

Near-term work should focus on independent review and deployment-like evaluation: validate the rule checks on real repositories, obtain governed real CI/deployment labels, assess calibration and drift, and verify Docker and GitHub Actions in controlled environments. No production deployment integration is included.

## License

DeployRisk is licensed under the MIT License. See [LICENSE](LICENSE).
