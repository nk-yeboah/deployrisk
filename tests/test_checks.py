"""Unit tests for all static deployment-risk checks (triggering and non-triggering)."""

from __future__ import annotations

from pathlib import Path

from deployrisk.checks import (
    BroadVersionConstraintCheck,
    CheckRunner,
    ConflictingDependenciesCheck,
    DestructiveMigrationCheck,
    InsecureDefaultsCheck,
    MissingDependencyCacheCheck,
    MissingDockerignoreCheck,
    MissingEnvVarsCheck,
    MissingHealthcheckCheck,
    MissingLockfileCheck,
    MissingTestJobCheck,
    PendingMigrationCheck,
    RiskyRecentChangesCheck,
    RootUserCheck,
    UnpinnedBaseImageCheck,
    UnpinnedDependenciesCheck,
    UnpinnedPythonVersionCheck,
    UnprotectedDeployJobCheck,
)
from deployrisk.config import DeployRiskConfig, TargetEnvironment
from deployrisk.scanner import (
    ComposeInfo,
    DependencySpec,
    DockerfileInfo,
    EnvVarSpec,
    GitMetadata,
    LockfileInfo,
    MigrationInfo,
    ParsedRepoData,
    RepositoryScanner,
    RepositorySnapshot,
    WorkflowInfo,
)


def _cfg(target: TargetEnvironment = TargetEnvironment.PRODUCTION) -> DeployRiskConfig:
    base = DeployRiskConfig()
    return base.model_copy(update={"scan": base.scan.model_copy(update={"target": target})})


def test_dependency_checks_trigger_and_pass() -> None:
    cfg = _cfg()
    risky_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            dependencies=[
                DependencySpec(
                    name="requests", specifier="", source_file="requirements.txt", is_unpinned=True
                ),
                DependencySpec(
                    name="fastapi",
                    specifier=">=0.111",
                    source_file="requirements.txt",
                    is_broad_constraint=True,
                ),
                DependencySpec(name="pydantic", specifier="<2.0", source_file="requirements.txt"),
            ],
            lockfiles=[],
        ),
    )
    assert UnpinnedDependenciesCheck().evaluate(risky_snap, cfg)
    assert BroadVersionConstraintCheck().evaluate(risky_snap, cfg)
    assert ConflictingDependenciesCheck().evaluate(risky_snap, cfg)
    assert MissingLockfileCheck().evaluate(risky_snap, cfg)

    clean_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            dependencies=[
                DependencySpec(
                    name="fastapi", specifier=">=0.111,<1.0", source_file="requirements.txt"
                ),
                DependencySpec(
                    name="pydantic", specifier=">=2.7,<3.0", source_file="requirements.txt"
                ),
            ],
            lockfiles=[
                LockfileInfo(file_path="uv.lock", lock_type="uv", package_count=2, is_valid=True)
            ],
        ),
    )
    assert UnpinnedDependenciesCheck().evaluate(clean_snap, cfg) == []
    assert BroadVersionConstraintCheck().evaluate(clean_snap, cfg) == []
    assert ConflictingDependenciesCheck().evaluate(clean_snap, cfg) == []
    assert MissingLockfileCheck().evaluate(clean_snap, cfg) == []


def test_config_checks_trigger_pass_and_mask_secrets(tmp_path: Path) -> None:
    (tmp_path / ".env.example").write_text(
        "SECRET_KEY=super_secret_token_999\nDATABASE_URL=\nDEBUG=true\n",
        encoding="utf-8",
    )
    snapshot = RepositoryScanner().scan(tmp_path)

    prod_cfg = _cfg(TargetEnvironment.PRODUCTION)
    dev_cfg = _cfg(TargetEnvironment.DEVELOPMENT)

    missing_res = MissingEnvVarsCheck().evaluate(snapshot, prod_cfg)
    assert len(missing_res) == 1
    assert "DATABASE_URL" in missing_res[0].evidence[0]
    assert "super_secret_token_999" not in missing_res[0].model_dump_json()

    insecure_prod = InsecureDefaultsCheck().evaluate(snapshot, prod_cfg)
    assert len(insecure_prod) == 1
    assert InsecureDefaultsCheck().evaluate(snapshot, dev_cfg) == []

    clean_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            env_vars=[
                EnvVarSpec(
                    name="APP_ENV",
                    has_default=True,
                    is_empty_default=False,
                    source_file=".env.example",
                )
            ]
        ),
    )
    assert MissingEnvVarsCheck().evaluate(clean_snap, prod_cfg) == []
    assert InsecureDefaultsCheck().evaluate(clean_snap, prod_cfg) == []


def test_docker_checks_trigger_and_pass() -> None:
    cfg = _cfg()
    risky_snap = RepositorySnapshot(
        repo_path=".",
        has_dockerignore=False,
        parsed=ParsedRepoData(
            dockerfiles=[
                DockerfileInfo(
                    file_path="Dockerfile",
                    base_images=["python:latest"],
                    unpinned_base_images=["python:latest"],
                    runs_as_root=True,
                    has_healthcheck=False,
                    copy_all_detected=True,
                )
            ],
            compose_files=[
                ComposeInfo(file_path="docker-compose.yml", unpinned_images=["redis:latest"])
            ],
        ),
    )
    assert UnpinnedBaseImageCheck().evaluate(risky_snap, cfg)
    assert RootUserCheck().evaluate(risky_snap, cfg)
    assert MissingHealthcheckCheck().evaluate(risky_snap, cfg)
    assert MissingDockerignoreCheck().evaluate(risky_snap, cfg)

    clean_snap = RepositorySnapshot(
        repo_path=".",
        has_dockerignore=True,
        parsed=ParsedRepoData(
            dockerfiles=[
                DockerfileInfo(
                    file_path="Dockerfile",
                    base_images=["python:3.12.7-slim"],
                    unpinned_base_images=[],
                    has_user_directive=True,
                    runs_as_root=False,
                    has_healthcheck=True,
                )
            ]
        ),
    )
    assert UnpinnedBaseImageCheck().evaluate(clean_snap, cfg) == []
    assert RootUserCheck().evaluate(clean_snap, cfg) == []
    assert MissingHealthcheckCheck().evaluate(clean_snap, cfg) == []
    assert MissingDockerignoreCheck().evaluate(clean_snap, cfg) == []


def test_ci_checks_trigger_and_pass() -> None:
    prod_cfg = _cfg(TargetEnvironment.PRODUCTION)
    dev_cfg = _cfg(TargetEnvironment.DEVELOPMENT)

    risky_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            workflows=[
                WorkflowInfo(
                    file_path=".github/workflows/deploy.yml",
                    has_test_job=False,
                    has_dependency_caching=False,
                    has_python_version_pin=False,
                    has_deploy_without_environment=True,
                    is_valid=True,
                )
            ]
        ),
    )
    assert MissingTestJobCheck().evaluate(risky_snap, prod_cfg)
    assert MissingDependencyCacheCheck().evaluate(risky_snap, prod_cfg)
    assert UnpinnedPythonVersionCheck().evaluate(risky_snap, prod_cfg)
    assert UnprotectedDeployJobCheck().evaluate(risky_snap, prod_cfg)
    assert UnprotectedDeployJobCheck().evaluate(risky_snap, dev_cfg) == []

    clean_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            workflows=[
                WorkflowInfo(
                    file_path=".github/workflows/ci.yml",
                    has_test_job=True,
                    has_dependency_caching=True,
                    has_python_version_pin=True,
                    has_deploy_without_environment=False,
                    is_valid=True,
                )
            ]
        ),
    )
    assert MissingTestJobCheck().evaluate(clean_snap, prod_cfg) == []
    assert MissingDependencyCacheCheck().evaluate(clean_snap, prod_cfg) == []
    assert UnpinnedPythonVersionCheck().evaluate(clean_snap, prod_cfg) == []
    assert UnprotectedDeployJobCheck().evaluate(clean_snap, prod_cfg) == []


def test_migration_and_git_checks_trigger_and_pass() -> None:
    cfg = _cfg()
    risky_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            migrations=[
                MigrationInfo(
                    file_path="alembic/versions/0002.py",
                    revision="0002",
                    down_revision="missing_rev",
                    has_upgrade=True,
                    is_empty_upgrade=False,
                    has_downgrade=False,
                    destructive_operations=["op.drop_table"],
                    is_valid=True,
                )
            ],
            risky_migration_file_count=1,
        ),
        git_metadata=GitMetadata(
            is_git_repo=True,
            recent_commit_count=5,
            recent_changed_files=[f"f{i}.py" for i in range(12)],
            infra_file_changes=["Dockerfile", "requirements.txt", ".github/workflows/ci.yml"],
        ),
    )
    assert DestructiveMigrationCheck().evaluate(risky_snap, cfg)
    assert PendingMigrationCheck().evaluate(risky_snap, cfg)
    assert RiskyRecentChangesCheck().evaluate(risky_snap, cfg)

    clean_snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            migrations=[
                MigrationInfo(
                    file_path="alembic/versions/0001.py",
                    has_upgrade=True,
                    is_empty_upgrade=False,
                    has_downgrade=True,
                    is_empty_downgrade=False,
                    is_valid=True,
                )
            ],
            risky_migration_file_count=0,
        ),
        git_metadata=GitMetadata(
            is_git_repo=True,
            recent_commit_count=1,
            recent_changed_files=["src/app.py"],
            infra_file_changes=[],
        ),
    )
    assert DestructiveMigrationCheck().evaluate(clean_snap, cfg) == []
    assert PendingMigrationCheck().evaluate(clean_snap, cfg) == []
    assert RiskyRecentChangesCheck().evaluate(clean_snap, cfg) == []


def test_staging_vs_production_produce_different_findings() -> None:
    snap = RepositorySnapshot(
        repo_path=".",
        parsed=ParsedRepoData(
            env_vars=[
                EnvVarSpec(
                    name="DEBUG",
                    has_default=True,
                    is_empty_default=False,
                    is_insecure_default=True,
                    insecure_reason="DEBUG=true",
                    source_file=".env.example",
                    line_number=1,
                )
            ],
            workflows=[
                WorkflowInfo(
                    file_path=".github/workflows/deploy.yml",
                    has_test_job=True,
                    has_dependency_caching=True,
                    has_python_version_pin=True,
                    has_deploy_without_environment=True,
                    is_valid=True,
                )
            ],
        ),
    )
    prod_cfg = _cfg(TargetEnvironment.PRODUCTION)
    staging_cfg = _cfg(TargetEnvironment.STAGING)

    prod_cfg_res = InsecureDefaultsCheck().evaluate(snap, prod_cfg)[0]
    staging_cfg_res = InsecureDefaultsCheck().evaluate(snap, staging_cfg)[0]
    assert prod_cfg_res.severity != staging_cfg_res.severity
    assert prod_cfg_res.weight > staging_cfg_res.weight

    prod_ci_res = UnprotectedDeployJobCheck().evaluate(snap, prod_cfg)[0]
    staging_ci_res = UnprotectedDeployJobCheck().evaluate(snap, staging_cfg)[0]
    assert prod_ci_res.weight > staging_ci_res.weight


def test_malformed_and_empty_repo_handled_gracefully(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("broken = [toml", encoding="utf-8")
    (tmp_path / "docker-compose.yml").write_text(":\n  - [bad", encoding="utf-8")

    snapshot = RepositoryScanner().scan(tmp_path)
    results = CheckRunner().run(snapshot, _cfg())
    assert isinstance(results, list)
    assert len(snapshot.warnings) >= 2
