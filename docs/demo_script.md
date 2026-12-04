# DeployRisk demonstration script (5–10 minutes)

This walkthrough uses the committed clean and risky fixtures, local API, synthetic model artifacts, and example pull-request workflow. It does not deploy to infrastructure. The Docker configuration and Compose file are in place, and Compose configuration was validated. Docker Hub access and retrieval of the pinned Python base image were verified. The build reached dependency installation, where PyPI downloads encountered unstable network conditions and timed out after 900 seconds; the full image build and container `/health` check remain unverified. The GitHub workflow has not been runtime-verified; describe configured behavior rather than claiming a successful remote run.

## 1. Introduce the problem (about 1 minute)

Explain that repository-level deployment risks often appear before a deployment: missing configuration, unpinned dependencies, unsafe containers, incomplete CI, and risky migrations. DeployRisk surfaces these with inspectable static evidence and keeps its rule-based risk score separate from the optional synthetic-trained estimate.

## 2. Scan a clean fixture (about 1 minute)

From the project root:

```bash
deployrisk scan tests/fixtures/clean_fastapi --format rich
```

Expected excerpt:

```text
Risk Score: 0.0/100 (LOW)
Target: production | Confidence: MEDIUM (coverage 100%)
No static deployment risk factors detected.
Extracted 20 features | deps=3, unpinned=0, workflows=1, migrations=1
```

The report still explains limits of static analysis; LOW is not a guarantee of deployment success.

## 3. Scan a risky fixture (about 1 minute)

```bash
deployrisk scan tests/fixtures/risky_app --format rich
```

Expected excerpt:

```text
Risk Score: 95.0/100 (CRITICAL)
Top factors include missing environment variables, destructive/risky migrations,
DEBUG=true, and unpinned dependencies.
```

Point out that findings include paths/evidence and actionable recommendations. The score and category evidence are rule-based.

## 4. Add the optional ML assessment (about 1 minute)

```bash
deployrisk scan tests/fixtures/risky_app --format rich --ml
```

Expected ML section (probability is model-artifact dependent):

```text
ML assessment
Failure probability: about 0.97
Predicted outcome: FAILURE
Predicted category: docker
Model: deployrisk-baseline-1.2
Confidence: MEDIUM
Synthetic training distribution; not a guarantee.
```

The committed model currently yields a high failure estimate for this fixture. Explain that this is a synthetic-distribution estimate, not real-world confidence, and that it does not overwrite the 95/100 rule-based score or recommendations.

## 5. Start the API and submit an archive (about 2 minutes)

Create a ZIP of the clean fixture using Python's standard library. The command works from the repository root on Windows, macOS, and Linux:

```bash
python -c "from pathlib import Path; import zipfile; root=Path('tests/fixtures/clean_fastapi'); z=zipfile.ZipFile('clean_fastapi.zip','w',zipfile.ZIP_DEFLATED); [z.write(p,p.relative_to(root)) for p in root.rglob('*') if p.is_file()]; z.close()"
```

In one terminal, start the API:

```bash
uvicorn deployrisk.api.app:app --reload
```

In another terminal, confirm health and submit the archive. Use `curl.exe` instead of `curl` in Windows PowerShell if `curl` resolves to the PowerShell alias:

```bash
curl http://127.0.0.1:8000/health
curl -F "archive=@clean_fastapi.zip" -F "target=production" -F "include_ml=true" http://127.0.0.1:8000/api/scan
```

Expected health fields include `"status":"ok"`, an app version, `"rule_engine_available":true`, and model availability. The scan returns a structured report with a generated `scan_id`; the clean fixture should have a LOW rule-based score. Use that returned ID to retrieve it:

```bash
curl http://127.0.0.1:8000/api/scans/SCAN_ID_FROM_RESPONSE
```

The archive endpoint accepts `.zip` and `.tar.gz`; it enforces request/upload and extracted-data limits, validates every member path, rejects links/special entries, uses a temporary extraction directory, and returns a structured report. Remove `clean_fastapi.zip` after the demo if it should not remain in the working tree.

## 6. Show the pull-request workflow (about 1 minute)

Open [the example workflow](../.github/workflows/deployrisk.yml) and [the reusable action](../.github/actions/deployrisk/action.yml). Explain that tests run first; then the scan job checks out PR source separately from the trusted base revision, runs the scan, optionally uploads the full JSON artifact, posts/updates a concise comment, and can fail on the configured rule-based threshold.

Expected comment content includes the rule-based score/level, ML probability/category/confidence, top factors, recommendations, synthetic-data caveat, and artifact reference. The workflow has not been run on GitHub Actions, so present this as intended behavior rather than a verified comment.

For Docker, show the configured `Dockerfile`, `.dockerignore`, and `docker-compose.yml`, and note that Compose configuration was validated. Docker Hub and retrieval of the pinned Python base image worked, but the build stopped at dependency downloads from PyPI after repeated network errors and a 900-second timeout. The image build and container health check remain unverified. The [smoke-test script](../scripts/docker_smoke_test.py) will perform the full build and `/health` check when a stable network is available. If PyPI remains unavailable, an optional local wheelhouse can be used with pip's `--no-index` and `--find-links`; no wheelhouse is included.

## 7. Explain evaluation and limitations (about 1 minute)

Open [the evaluation summary](model_evaluation.md). It records a 5,000-row synthetic dataset split by repository into 1,200/400/400 train/validation/test groups. The selected sigmoid-calibrated logistic model has held-out synthetic ROC-AUC 0.833 and PR-AUC 0.733; failure recall is 0.560. Category macro F1 is 0.188. These metrics do not represent real-world performance because the generated labels are based on the same static signal assumptions.

## 8. Close with future work (about 30 seconds)

Describe validation against independently collected, governed CI/deployment outcomes, temporal and organization-level evaluation, external review of static checks, and controlled Docker/GitHub Actions runtime verification. No cloud or real deployment integration is part of this project.
