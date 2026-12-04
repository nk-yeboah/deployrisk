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

Rule-based scans do not load a model by default. To opt in to a separate ML assessment
in JSON or human-readable output (using `models/` by default):

```bash
deployrisk scan . --format json --ml
deployrisk scan . --format json --ml --model-dir models/
```

The ML failure threshold is 0.5. Its `ml_` fields and human-readable assessment remain
separate from the existing rule-based `risk_score`, evidence, and recommendations.
Human-readable ML confidence is based on `max(failure_probability, 1 - failure_probability)`:
HIGH at 0.85 or above, MEDIUM at 0.65 or above, and LOW otherwise.
The ML estimate is based on synthetic training data, is not a guarantee, and must not
be treated as real-world performance. Model paths and schema metadata are validated
before loading. Model files use joblib's pickle-based format; **only opt in with a
trusted model directory**, because loading an untrusted artifact can execute arbitrary
code.
