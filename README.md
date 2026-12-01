# DeployRisk

Probabilistic deployment-failure predictor for Python web applications.

> **Status:** Milestone 2 — Repository scanner, file parsers, feature extraction, and baseline `scan` CLI.

## Test Fixtures

Sample repositories used for unit and integration testing live under `tests/fixtures/`:

- `tests/fixtures/clean_fastapi` — Low-risk FastAPI repository with pinned dependencies, `uv.lock`, hardened `Dockerfile`, `.dockerignore`, CI tests/caching, and linear Alembic migration.
- `tests/fixtures/risky_app` — High-risk repository with unpinned dependencies, missing environment variables, `DEBUG=true`, insecure `Dockerfile`, CI workflow without tests, and destructive/stub Alembic migrations.

## Smoke Test

Run from the `deployrisk/` directory:

```bash
deployrisk scan tests/fixtures/clean_fastapi --format json
deployrisk scan tests/fixtures/risky_app --format json
```
