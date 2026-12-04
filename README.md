# DeployRisk

Probabilistic deployment-failure predictor for Python web applications.

> **Status:** Milestone 4 — Repository scanner, synthetic baseline ML pipeline, and `scan` CLI.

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

## Synthetic ML baseline

Generate a reproducible synthetic dataset, train group-aware baseline models, and
write their evaluation reports and artifacts:

```bash
deployrisk generate-synthetic-data --samples 5000 --seed 42 \
  --failure-rate 0.35 --repositories 2000 --output data/synthetic_dataset.csv
deployrisk train --data data/synthetic_dataset.csv --output models/
```

The CSV is explicitly synthetic; a companion
`synthetic_dataset.csv.metadata.json` records its generator configuration and SHA-256
hash. The evaluation reports identify the data as synthetic. Their metrics do not
represent real-world deployment or CI performance.
The generator defaults to 5,000 snapshots and 2,000 repositories, and mixes category
sampling with a uniform component to improve category coverage. Category predictions
are marked low-confidence if any category has fewer than 20 failed examples in a
repository-isolated train, validation, or test split.

To add the saved model's separate assessment to a scan's JSON output:

```bash
deployrisk scan . --format json --model-dir models/
```

The existing rule-based `risk_score`, evidence, and recommendations remain unchanged.
ML fields are prefixed with `ml_` and identify their source. Model files use joblib's
pickle-based format; **load model artifacts only from trusted sources**, because
loading an untrusted artifact can execute arbitrary code.
