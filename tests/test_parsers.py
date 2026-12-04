"""Unit tests for all repository file parsers (valid, malformed, empty, missing)."""

from __future__ import annotations

from deployrisk.scanner.parsers import (
    compute_risky_migration_file_count,
    parse_alembic_migration,
    parse_docker_compose,
    parse_dockerfile,
    parse_env_example,
    parse_poetry_lock,
    parse_pyproject_toml,
    parse_requirements_txt,
    parse_uv_lock,
    parse_workflow_yml,
)


def test_parse_requirements_txt_valid_and_malformed() -> None:
    content = """
    # Comment line
    fastapi==0.115.0
    uvicorn>=0.30
    requests
    -r base.txt
    ???invalid-line
    """
    warnings: list[str] = []
    deps = parse_requirements_txt(content, "requirements.txt", warnings)
    names = {d.name: d for d in deps}

    assert (
        "fastapi" in names
        and not names["fastapi"].is_unpinned
        and not names["fastapi"].is_broad_constraint
    )
    assert "uvicorn" in names and names["uvicorn"].is_broad_constraint
    assert "requests" in names and names["requests"].is_unpinned
    assert len(warnings) == 1


def test_parse_requirements_txt_empty() -> None:
    assert parse_requirements_txt("", "requirements.txt") == []


def test_parse_pyproject_toml_valid_empty_and_malformed() -> None:
    valid = """
    [project]
    name = "demo"
    dependencies = ["fastapi>=0.111,<1.0", "httpx"]

    [project.optional-dependencies]
    dev = ["pytest>=8.0"]
    """
    deps = parse_pyproject_toml(valid)
    assert len(deps) == 3
    assert any(d.name == "httpx" and d.is_unpinned for d in deps)
    assert any(d.name == "pytest" and d.is_optional and d.is_broad_constraint for d in deps)

    assert parse_pyproject_toml("") == []

    warnings: list[str] = []
    assert parse_pyproject_toml("not = [valid toml", warnings=warnings) == []
    assert len(warnings) == 1


def test_parse_lockfiles_valid_empty_and_malformed() -> None:
    poetry = """
    [[package]]
    name = "fastapi"
    version = "0.115.0"
    """
    p_info = parse_poetry_lock(poetry)
    assert p_info.is_valid and p_info.package_count == 1
    assert p_info.packages["fastapi"] == "0.115.0"

    uv = """
    version = 1
    [[package]]
    name = "pydantic"
    version = "2.9.0"
    """
    u_info = parse_uv_lock(uv)
    assert u_info.is_valid and u_info.package_count == 1

    assert not parse_poetry_lock("").is_valid
    warnings: list[str] = []
    assert not parse_uv_lock("[[broken", warnings=warnings).is_valid
    assert len(warnings) == 1


def test_parse_env_example_masks_secrets_and_flags_debug() -> None:
    content = """
    # App config
    SECRET_KEY=super_secret_do_not_expose
    DATABASE_URL=
    DEBUG=true
    BAD_LINE_WITHOUT_EQUALS
    """
    warnings: list[str] = []
    envs = parse_env_example(content, ".env.example", warnings)
    by_name = {e.name: e for e in envs}

    assert by_name["SECRET_KEY"].has_default is True
    assert "super_secret_do_not_expose" not in repr(by_name["SECRET_KEY"])
    assert by_name["DATABASE_URL"].is_empty_default is True
    assert by_name["DEBUG"].is_insecure_default is True
    assert by_name["DEBUG"].insecure_reason == "DEBUG defaults to enabled (true) in .env.example"
    assert len(warnings) == 1
    assert parse_env_example("") == []


def test_parse_dockerfile_risky_vs_hardened() -> None:
    risky = "FROM python:latest\nCOPY . .\nCMD ['python', 'app.py']\n"
    r_info = parse_dockerfile(risky, has_dockerignore=False)
    assert r_info.unpinned_base_images == ["python:latest"]
    assert r_info.runs_as_root is True
    assert r_info.has_healthcheck is False
    assert r_info.copy_all_detected is True
    assert r_info.risk_count >= 4

    hardened = "FROM python:3.12.7-slim\nUSER appuser\nHEALTHCHECK CMD exit 0\nCOPY src/ ./src/\n"
    h_info = parse_dockerfile(hardened, has_dockerignore=True)
    assert h_info.unpinned_base_images == []
    assert h_info.runs_as_root is False
    assert h_info.has_healthcheck is True
    assert h_info.risk_count == 0
    assert parse_dockerfile("").risk_count == 0


def test_parse_docker_compose_valid_empty_and_malformed() -> None:
    valid = """
    services:
      web:
        image: myapp:latest
        environment:
          DEBUG: "true"
          DATABASE_URL: "postgres://db/app"
    """
    info = parse_docker_compose(valid)
    assert info.is_valid
    assert info.services == ["web"]
    assert info.unpinned_images == ["myapp:latest"]
    assert "DATABASE_URL" in info.referenced_env_vars
    assert "DEBUG" in info.insecure_env_vars

    assert not parse_docker_compose("").is_valid
    warnings: list[str] = []
    assert not parse_docker_compose(":\n  - [unclosed", warnings=warnings).is_valid
    assert len(warnings) == 1


def test_parse_workflow_yml_valid_and_malformed() -> None:
    valid = """
    name: CI
    on: [push, pull_request]
    jobs:
      test:
        runs-on: ubuntu-latest
        steps:
          - uses: actions/setup-python@v5
            with:
              python-version: "3.12"
              cache: "pip"
          - run: pytest
      deploy:
        runs-on: ubuntu-latest
        steps:
          - run: echo deploy
    """
    wf = parse_workflow_yml(valid)
    assert wf.is_valid
    assert wf.has_test_job is True
    assert wf.has_dependency_caching is True
    assert wf.has_python_version_pin is True
    assert wf.has_deploy_without_environment is True

    assert not parse_workflow_yml("").is_valid
    warnings: list[str] = []
    assert not parse_workflow_yml("jobs: [unclosed", warnings=warnings).is_valid
    assert len(warnings) == 1


def test_parse_alembic_migration_ast_never_executes_and_detects_destructive() -> None:
    content = """
raise RuntimeError("Should never execute during static scan!")
revision = "abc123"
down_revision = "0001"

def upgrade():
    op.drop_table("old_users")
    op.execute("TRUNCATE TABLE audit_log")
"""
    mig = parse_alembic_migration(content, "alembic/versions/abc123.py")
    assert mig.is_valid
    assert mig.revision == "abc123"
    assert mig.down_revision == "0001"
    assert "op.drop_table" in mig.destructive_operations
    assert "op.execute(destructive SQL)" in mig.destructive_operations

    stub = 'revision = "def456"\ndown_revision = "0001"\ndef upgrade():\n    pass\n'
    stub_mig = parse_alembic_migration(stub, "alembic/versions/def456.py")
    assert stub_mig.is_empty_upgrade is True
    # Empty migration file alone must not trigger a pending-migration finding
    assert compute_risky_migration_file_count([stub_mig]) == 0

    clean_with_downgrade = (
        'revision = "0001"\ndown_revision = None\n'
        'def upgrade():\n    op.create_table("users")\n'
        'def downgrade():\n    op.drop_table("users")\n'
    )
    clean_mig = parse_alembic_migration(clean_with_downgrade, "alembic/versions/0001.py")
    assert clean_mig.destructive_operations == []
    assert compute_risky_migration_file_count([clean_mig]) == 0

    warnings: list[str] = []
    assert not parse_alembic_migration("def broken(:", "bad.py", warnings).is_valid
    assert len(warnings) == 1


def test_risky_migration_count_is_distinct_files_not_issue_count() -> None:
    migration = parse_alembic_migration(
        'revision = "0002"\ndown_revision = "missing"\n'
        "def upgrade():\n    op.drop_table('old')\n",
        "alembic/versions/0002.py",
    )
    assert compute_risky_migration_file_count([migration, migration]) == 1
