# Architecture

## System overview

```mermaid
flowchart LR
    Repo[Local repository] --> Scanner[Repository scanner and parsers]
    Zip[ZIP or tar.gz archive] --> API[FastAPI API]
    Remote[Public HTTPS repository URL] --> API
    API --> Temp[Temporary workspace]
    Temp --> Scanner
    Scanner --> Snapshot[Repository snapshot]
    Snapshot --> Checks[Static checks]
    Snapshot --> Features[Feature extractor]
    Checks --> Rules[Explanation engine and rule score]
    Features --> Model[Optional ML predictor]
    Rules --> Report[Structured scan report]
    Model --> Report
    Report --> CLI[CLI output and SQLite history]
    Report --> APIHistory[API response and SQLite history]
    PR[Pull request] --> Workflow[GitHub Actions workflow]
    Workflow --> Action[Trusted composite action]
    Action --> Scanner
    Action --> Artifact[JSON artifact]
    Action --> Comment[Concise PR comment]
```

## Data flow

1. **Input:** The CLI accepts a local repository path. The API accepts a `.zip`/`.tar.gz` archive or a JSON body containing a public HTTPS repository URL and optional target.
2. **Workspace preparation:** The API extracts or shallow-clones inside a temporary directory. Archive paths and entry types are checked before writing. Repository links are removed before scanning.
3. **Snapshot and parsing:** The scanner enumerates bounded files and gathers repository metadata. Parsers inspect dependency, environment, Docker, CI, and migration files; repository code is not executed.
4. **Static checks:** Check implementations produce category, severity, evidence, and weighted findings.
5. **Rule-based report:** The explanation engine derives the transparent risk score, category evidence, confidence, contributing factors, and recommendations.
6. **Optional model estimate:** The stable feature extractor produces the model feature vector. If enabled and trusted artifacts are available, the predictor validates the feature schema and adds separate `ml_` assessment fields. ML output does not replace rule-based fields.
7. **Output and history:** The CLI writes Rich or JSON output and can retrieve saved scans. The API returns a structured report with a scan ID and saves it to SQLite. The GitHub Action generates a concise summary comment and optionally uploads the full JSON report.

## Module responsibilities

| Area | Responsibility |
|---|---|
| `src/deployrisk/scanner/` | File discovery, parsing coordination, repository snapshots, and Git metadata. |
| `src/deployrisk/features/` | Stable, typed feature extraction shared by synthetic data generation and live scans. |
| `src/deployrisk/checks/` | Independent static checks for dependencies, configuration, Docker, CI, Git, and migrations. |
| `src/deployrisk/explainers/` | Rule-based score, confidence, category evidence, factors, and recommendations. |
| `src/deployrisk/models/` | Synthetic data generation, group-aware training/evaluation, trusted persistence, and prediction. |
| `src/deployrisk/api/` | FastAPI routes, Pydantic contracts, archive handling, restricted cloning, request IDs, and SQLite history. |
| `src/deployrisk/cli.py` | Scan, train, generate-data, and explain commands. |
| `.github/actions/deployrisk/` | Composite action and report/comment formatting helper. |
| `.github/workflows/deployrisk.yml` | Example pull-request tests and scan/comment flow. |

## Security boundaries

- The scanner parses files but does not import or execute the scanned project.
- Archive extraction validates each member path, rejects links/special entries and duplicates, and applies compressed-upload, expanded-size, and file-count limits.
- API URL scans require HTTPS, reject embedded credentials and non-public resolved addresses, disable Git hooks and submodules, disable redirects, and enforce a clone timeout. Network egress filtering is still recommended.
- API workspaces are temporary; API report history is persistent SQLite data.
- CORS is disabled by default (empty allow-list, no credentials). Optional API-key verification uses a SHA-256 digest and constant-time comparison.
- ML loading is a trust boundary: `joblib` uses pickle-based serialization. Never load an artifact supplied by an untrusted repository or user.
- The example workflow checks out PR source separately from the trusted base revision used for scanner/action/model code. Tests run in a separate read-only-permission job; the commenting job receives only the permissions it needs.

See [security.md](security.md) for configuration, caveats, and operational guidance.

## Extension points

- Add a static check by implementing the existing check interface and registering it in the check registry.
- Add parsed repository signals and keep their feature meaning stable; update `FEATURE_NAMES`, schema version, generator, and tests together if the model schema changes.
- Add new real-world labels only after documenting provenance, consent/licensing, label definitions, and repository/time grouping. Keep synthetic and observed datasets distinguishable.
- Extend API request/response contracts with explicit Pydantic models and tests. Preserve bounded processing and safe error responses.
- Extend the GitHub Action through its declared inputs and workflow permission boundary; do not make the action execute repository-controlled code.
