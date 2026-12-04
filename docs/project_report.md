# DeployRisk project report template

> This template includes values available from the committed evaluation artifacts and local verification. Replace bracketed submission details; do not present synthetic metrics as real-world results.

**Author(s):** [Name(s)]

**Course / organization:** [If applicable]

**Submission date:** [Date]

## Abstract

DeployRisk statically analyzes application repositories for signals associated with deployment and CI failure. It combines rule-based checks and evidence with an optional ML baseline, a FastAPI service, Docker configuration, and a GitHub Action. The model pipeline is reproducible and group-aware, but its training and evaluation data are entirely synthetic; reported model metrics do not demonstrate real-world performance.

## Problem statement

[Describe the repository/deployment risk problem, intended users, and context for this submission.]

## Objectives

- Identify inspectable repository-level risk signals before deployment.
- Explain the rule-based score with evidence and recommendations.
- Provide an optional, separate ML estimate and reproducible evaluation.
- Expose scanning through CLI/API and a pull-request workflow.
- Preserve security boundaries for untrusted repository content.

## System architecture

The system scans repository snapshots, extracts static signals, runs checks, and creates a transparent rule-based report. Optional ML prediction consumes a schema-validated feature vector and adds separate `ml_` fields. The CLI and API return reports; the API persists scan history in SQLite. An example composite action runs the scan and summarizes it on pull requests.

See [architecture.md](architecture.md) for the module and data-flow diagram.

## Implementation

Summarize the scanner, checks, explanation engine, CLI, FastAPI routes, safe archive handling, local persistence, Docker definition, and GitHub Action. Document any changes or deviations made for this submission:

- [Implementation notes]

## Machine-learning approach

The committed model uses schema version 1.1 with 20 numeric repository features and the categorical deployment target. Training uses a DummyClassifier, balanced logistic regression, and histogram gradient boosting, plus calibration comparisons. Repository IDs are isolated across train, validation, and test partitions.

The 5,000 synthetic snapshots cover 2,000 repository groups. Split sizes are 1,200/400/400 repositories and 3,033/1,002/965 rows. The selected binary model is `sigmoid_calibrated_logistic_regression` (`deployrisk-baseline-1.2`). Synthetic labels are sampled from feature-linked probabilities with controlled noise; they are not observed CI or deployment outcomes.

## Evaluation

On the held-out synthetic test set, the selected model has accuracy 0.780, failure precision 0.725, failure recall 0.560, failure F1 0.632, ROC-AUC 0.833, PR-AUC 0.733, and Brier score 0.153. Confusion matrix (actual rows, predicted columns; success then failure) is `[[571, 69], [143, 182]]`. Category prediction has macro F1 0.188 and weighted F1 0.194.

**These are synthetic-only results and do not represent expected real-world performance.** See [model_evaluation.md](model_evaluation.md) for calibration, class-specific metrics, and feature importance.

## Security and privacy

Describe static-only scanning, API archive and clone controls, API-key digest handling, CORS defaults, temporary workspace cleanup, report retention, GitHub token permissions, and the trust boundary around pickle-based model files.

Reference: [security.md](security.md).

## Testing

Most recent local verification for this submission:

- `pytest -q`: 79 passed.
- `python -m compileall -q src tests`: passed.
- Requested Ruff checks: passed.
- Clean, risky, and ML-enabled fixture CLI scans: passed.
- Dockerfile, `.dockerignore`, and `docker-compose.yml` are configured; Docker Compose configuration was validated.
- Docker Hub access and retrieval of the pinned Python base image were verified.
- The Docker build reached dependency installation; PyPI downloads encountered unstable network conditions and the build timed out after 900 seconds.
- Full Docker image build and container runtime `/health` check: **not verified**. The [smoke-test script](../scripts/docker_smoke_test.py) performs both when a stable network is available.
- GitHub-hosted workflow: **not executed**.

If PyPI access is unreliable, an optional local wheelhouse can be used with pip's `--no-index` and `--find-links` options; no wheelhouse is committed. Update these lines if a later verification run changes the results. Static tests of Docker and workflow configuration are not runtime verification.

## Demo instructions

Follow the 5–10 minute [demo script](demo_script.md), including the clean/risky fixture scans, opt-in ML scan, local archive API scan, and explanation of expected-but-unverified GitHub workflow behavior.

## Limitations

- Synthetic labels encode known static-signal assumptions and are not real deployment outcomes.
- Group splitting does not establish temporal, organization, framework, or production generalization.
- Category prediction is weak in the reported synthetic evaluation.
- Static analysis cannot verify runtime state, deployed configuration, or service health.
- Full Docker image build and container runtime health remain unverified due to PyPI network timeouts; GitHub-hosted workflow execution has not been verified.

## Future work

[Describe independently sourced outcome data, external validation, temporal evaluation, reviewer feedback, and runtime verification plans. Any data collection should address consent, privacy, licenses, and label quality.]

## Conclusion

[Summarize what the project demonstrates, what the evidence supports, and what remains unvalidated. Keep conclusions proportional to the synthetic-only evaluation.]
