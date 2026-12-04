"""Safe, static file parsers for Python web application deployment artifacts."""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

import yaml

from deployrisk.scanner.models import (
    ComposeInfo,
    DependencySpec,
    DockerfileInfo,
    EnvVarSpec,
    LockfileInfo,
    MigrationInfo,
    WorkflowInfo,
)

_REQ_NAME_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?\s*(.*)$")
_INSECURE_ENV_TRUE = {"1", "true", "yes", "on"}
_DESTRUCTIVE_SQL_KEYWORDS = ("drop table", "drop column", "truncate ", "delete from", "alter table")
_DESTRUCTIVE_OP_CALLS = {"drop_table", "drop_column", "drop_index", "drop_constraint"}


def _classify_constraint(specifier: str) -> tuple[bool, bool]:
    """Return (is_unpinned, is_broad_constraint) for a PEP 440 / Poetry specifier."""
    cleaned = specifier.strip()
    if not cleaned or cleaned == "*":
        return True, False
    if "==" in cleaned or "===" in cleaned:
        # Check for wildcard pins like ==1.*
        if ".*" in cleaned:
            return False, True
        return False, False
    if "~=" in cleaned or "~" in cleaned or "^" in cleaned:
        return False, False
    has_lower = ">=" in cleaned or ">" in cleaned
    has_upper = "<" in cleaned or "<=" in cleaned
    if has_lower and not has_upper:
        return False, True
    if "!=" in cleaned and not has_upper:
        return False, True
    return False, False


def parse_requirements_txt(
    content: str,
    source_file: str = "requirements.txt",
    warnings: list[str] | None = None,
) -> list[DependencySpec]:
    """Parse a pip requirements.txt file without executing or resolving URLs."""
    specs: list[DependencySpec] = []
    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith(
            ("-r", "--requirement", "-c", "--constraint", "--index-url", "--extra-index-url")
        ):
            continue
        if line.startswith(("-e", "--editable")):
            specs.append(
                DependencySpec(
                    name=line,
                    specifier="",
                    source_file=source_file,
                    line_number=line_no,
                    is_unpinned=True,
                )
            )
            continue
        # Strip environment markers after ';'
        pkg_part = line.split(";", 1)[0].strip()
        match = _REQ_NAME_RE.match(pkg_part)
        if not match:
            if warnings is not None:
                warnings.append(f"{source_file}:{line_no}: unrecognized requirement syntax.")
            continue
        name, spec = match.group(1), match.group(2).strip()
        is_unpinned, is_broad = _classify_constraint(spec)
        specs.append(
            DependencySpec(
                name=name,
                specifier=spec,
                source_file=source_file,
                line_number=line_no,
                is_unpinned=is_unpinned,
                is_broad_constraint=is_broad,
            )
        )
    return specs


def _parse_pep508_item(item: str, source_file: str, is_optional: bool) -> DependencySpec | None:
    pkg_part = item.split(";", 1)[0].strip()
    if not pkg_part:
        return None
    if " @ " in pkg_part:
        name = pkg_part.split(" @ ", 1)[0].strip()
        return DependencySpec(
            name=name,
            specifier=pkg_part,
            source_file=source_file,
            is_unpinned=True,
            is_optional=is_optional,
        )
    match = _REQ_NAME_RE.match(pkg_part)
    if not match:
        return None
    name, spec = match.group(1), match.group(2).strip()
    is_unpinned, is_broad = _classify_constraint(spec)
    return DependencySpec(
        name=name,
        specifier=spec,
        source_file=source_file,
        is_unpinned=is_unpinned,
        is_broad_constraint=is_broad,
        is_optional=is_optional,
    )


def parse_pyproject_toml(
    content: str,
    source_file: str = "pyproject.toml",
    warnings: list[str] | None = None,
) -> list[DependencySpec]:
    """Parse PEP 621 and Poetry dependencies from pyproject.toml."""
    if not content.strip():
        return []
    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        if warnings is not None:
            warnings.append(f"{source_file}: malformed TOML ({exc}).")
        return []

    specs: list[DependencySpec] = []
    project = data.get("project", {})
    if isinstance(project, dict):
        for dep in project.get("dependencies", []) or []:
            if isinstance(dep, str):
                parsed = _parse_pep508_item(dep, source_file, is_optional=False)
                if parsed:
                    specs.append(parsed)
        opt_deps = project.get("optional-dependencies", {})
        if isinstance(opt_deps, dict):
            for group_deps in opt_deps.values():
                if isinstance(group_deps, list):
                    for dep in group_deps:
                        if isinstance(dep, str):
                            parsed = _parse_pep508_item(dep, source_file, is_optional=True)
                            if parsed:
                                specs.append(parsed)

    poetry_deps = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
    if isinstance(poetry_deps, dict):
        for name, raw_spec in poetry_deps.items():
            if str(name).lower() == "python":
                continue
            spec_str = (
                raw_spec
                if isinstance(raw_spec, str)
                else str(raw_spec.get("version", ""))
                if isinstance(raw_spec, dict)
                else ""
            )
            is_unpinned, is_broad = _classify_constraint(spec_str)
            specs.append(
                DependencySpec(
                    name=str(name),
                    specifier=spec_str,
                    source_file=source_file,
                    is_unpinned=is_unpinned,
                    is_broad_constraint=is_broad,
                )
            )
    return specs


def _parse_lockfile_packages(
    content: str,
    file_path: str,
    lock_type: str,
    warnings: list[str] | None = None,
) -> LockfileInfo:
    if not content.strip():
        return LockfileInfo(file_path=file_path, lock_type=lock_type, is_valid=False)
    try:
        data = tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        if warnings is not None:
            warnings.append(f"{file_path}: malformed {lock_type} lockfile ({exc}).")
        return LockfileInfo(file_path=file_path, lock_type=lock_type, is_valid=False)

    packages: dict[str, str] = {}
    for pkg in data.get("package", []) or []:
        if isinstance(pkg, dict) and "name" in pkg:
            packages[str(pkg["name"]).lower()] = str(pkg.get("version", ""))
    return LockfileInfo(
        file_path=file_path,
        lock_type=lock_type,
        package_count=len(packages),
        packages=packages,
        is_valid=True,
    )


def parse_poetry_lock(
    content: str,
    file_path: str = "poetry.lock",
    warnings: list[str] | None = None,
) -> LockfileInfo:
    """Parse package metadata from poetry.lock."""
    return _parse_lockfile_packages(content, file_path, "poetry", warnings)


def parse_uv_lock(
    content: str,
    file_path: str = "uv.lock",
    warnings: list[str] | None = None,
) -> LockfileInfo:
    """Parse package metadata from uv.lock."""
    return _parse_lockfile_packages(content, file_path, "uv", warnings)


def parse_env_example(
    content: str,
    source_file: str = ".env.example",
    warnings: list[str] | None = None,
) -> list[EnvVarSpec]:
    """Parse variable declarations from .env.example without storing secret values."""
    env_vars: list[EnvVarSpec] = []
    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            if warnings is not None:
                warnings.append(f"{source_file}:{line_no}: expected KEY=VALUE format.")
            continue
        key, raw_val = line.split("=", 1)
        name = key.strip()
        if not name:
            continue
        val = raw_val.strip().strip('"').strip("'")
        has_default = bool(val)
        is_empty = not has_default
        is_insecure = False
        insecure_reason: str | None = None
        if (
            name.upper() in {"DEBUG", "FLASK_DEBUG", "DJANGO_DEBUG"}
            and val.lower() in _INSECURE_ENV_TRUE
        ):
            is_insecure = True
            insecure_reason = f"{name} defaults to enabled ({val.lower()}) in {source_file}"
        env_vars.append(
            EnvVarSpec(
                name=name,
                has_default=has_default,
                is_empty_default=is_empty,
                is_insecure_default=is_insecure,
                insecure_reason=insecure_reason,
                source_file=source_file,
                line_number=line_no,
            )
        )
    return env_vars


def _is_image_unpinned(image: str) -> bool:
    img = image.strip()
    if not img or img.lower() == "scratch":
        return False
    if "@sha256:" in img:
        return False
    # Handle registry:port/repo:tag
    last_segment = img.rsplit("/", 1)[-1]
    if ":" not in last_segment:
        return True
    tag = last_segment.split(":", 1)[1].lower()
    return tag in {"latest", "stable", ""}


def parse_dockerfile(
    content: str,
    file_path: str = "Dockerfile",
    has_dockerignore: bool = False,
) -> DockerfileInfo:
    """Analyze a Dockerfile for common deployment and security risks."""
    base_images: list[str] = []
    unpinned_images: list[str] = []
    unpinned_line: int | None = None
    has_user = False
    last_user = ""
    has_healthcheck = False
    copy_all = False
    copy_all_line: int | None = None

    for line_no, raw_line in enumerate(content.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper.startswith("FROM "):
            parts = line.split()
            if len(parts) >= 2:
                img = parts[1]
                base_images.append(img)
                if _is_image_unpinned(img):
                    unpinned_images.append(img)
                    if unpinned_line is None:
                        unpinned_line = line_no
        elif upper.startswith("USER "):
            has_user = True
            last_user = line.split(None, 1)[1].strip().lower()
        elif upper.startswith("HEALTHCHECK "):
            if not upper.startswith("HEALTHCHECK NONE"):
                has_healthcheck = True
        elif upper.startswith(("COPY ", "ADD ")):
            tokens = line.split()
            if len(tokens) >= 3 and tokens[1] in {".", "./"}:
                copy_all = True
                if copy_all_line is None:
                    copy_all_line = line_no

    runs_as_root = (not has_user) or (last_user in {"root", "0", "0:0"})
    risk_count = 0
    if unpinned_images:
        risk_count += len(unpinned_images)
    if runs_as_root and base_images:
        risk_count += 1
    if not has_healthcheck and base_images:
        risk_count += 1
    if copy_all and not has_dockerignore:
        risk_count += 1

    return DockerfileInfo(
        file_path=file_path,
        base_images=base_images,
        unpinned_base_images=unpinned_images,
        unpinned_line=unpinned_line,
        has_user_directive=has_user,
        runs_as_root=runs_as_root,
        has_healthcheck=has_healthcheck,
        copy_all_detected=copy_all,
        copy_all_line=copy_all_line,
        risk_count=risk_count,
    )


def parse_docker_compose(
    content: str,
    file_path: str = "docker-compose.yml",
    warnings: list[str] | None = None,
) -> ComposeInfo:
    """Safely parse docker-compose.yml using yaml.safe_load."""
    if not content.strip():
        return ComposeInfo(file_path=file_path, is_valid=False)
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        if warnings is not None:
            warnings.append(f"{file_path}: malformed YAML ({exc}).")
        return ComposeInfo(file_path=file_path, is_valid=False)

    if not isinstance(data, dict):
        return ComposeInfo(file_path=file_path, is_valid=False)

    services_dict = data.get("services", {})
    if not isinstance(services_dict, dict):
        return ComposeInfo(file_path=file_path, is_valid=True)

    services: list[str] = []
    unpinned_images: list[str] = []
    env_vars: list[str] = []
    insecure_env_vars: list[str] = []

    for svc_name, svc_cfg in services_dict.items():
        services.append(str(svc_name))
        if not isinstance(svc_cfg, dict):
            continue
        image = svc_cfg.get("image")
        if isinstance(image, str) and _is_image_unpinned(image):
            unpinned_images.append(image)

        env = svc_cfg.get("environment")
        if isinstance(env, dict):
            for k, v in env.items():
                key_str = str(k)
                env_vars.append(key_str)
                if (
                    key_str.upper() in {"DEBUG", "FLASK_DEBUG", "DJANGO_DEBUG"}
                    and str(v).lower() in _INSECURE_ENV_TRUE
                ):
                    insecure_env_vars.append(key_str)
        elif isinstance(env, list):
            for entry in env:
                if isinstance(entry, str):
                    k = entry.split("=", 1)[0].strip()
                    if k:
                        env_vars.append(k)
                        if "=" in entry:
                            val = entry.split("=", 1)[1].strip().lower()
                            if (
                                k.upper() in {"DEBUG", "FLASK_DEBUG", "DJANGO_DEBUG"}
                                and val in _INSECURE_ENV_TRUE
                            ):
                                insecure_env_vars.append(k)

    return ComposeInfo(
        file_path=file_path,
        services=services,
        unpinned_images=unpinned_images,
        referenced_env_vars=sorted(set(env_vars)),
        insecure_env_vars=sorted(set(insecure_env_vars)),
        is_valid=True,
    )


def parse_workflow_yml(
    content: str,
    file_path: str = ".github/workflows/ci.yml",
    warnings: list[str] | None = None,
) -> WorkflowInfo:
    """Safely parse a GitHub Actions workflow YAML file."""
    if not content.strip():
        return WorkflowInfo(file_path=file_path, is_valid=False)
    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        if warnings is not None:
            warnings.append(f"{file_path}: malformed workflow YAML ({exc}).")
        return WorkflowInfo(file_path=file_path, is_valid=False)

    if not isinstance(data, dict):
        return WorkflowInfo(file_path=file_path, is_valid=False)

    # PyYAML 1.1 parses bare `on:` as boolean True
    raw_on = data.get("on", data.get(True, {}))
    triggers: list[str] = []
    if isinstance(raw_on, str):
        triggers = [raw_on]
    elif isinstance(raw_on, list):
        triggers = [str(t) for t in raw_on]
    elif isinstance(raw_on, dict):
        triggers = [str(k) for k in raw_on.keys()]

    jobs = data.get("jobs", {})
    if not isinstance(jobs, dict):
        jobs = {}

    job_names = [str(k) for k in jobs.keys()]
    has_test_job = False
    has_caching = False
    has_python_pin = False
    has_deploy_without_env = False

    for job_name, job_cfg in jobs.items():
        if not isinstance(job_cfg, dict):
            continue
        job_lower = str(job_name).lower()
        if "test" in job_lower:
            has_test_job = True

        is_deploy_job = any(tok in job_lower for tok in ("deploy", "release", "publish"))
        has_env_protection = bool(job_cfg.get("environment"))

        steps = job_cfg.get("steps", [])
        if not isinstance(steps, list):
            steps = []

        for step in steps:
            if not isinstance(step, dict):
                continue
            uses = str(step.get("uses", "")).lower()
            run_cmd = str(step.get("run", "")).lower()
            step_name = str(step.get("name", "")).lower()
            with_cfg = step.get("with", {})
            if not isinstance(with_cfg, dict):
                with_cfg = {}

            if (
                any(tok in run_cmd for tok in ("pytest", "unittest", "tox", "nox"))
                or "test" in step_name
            ):
                has_test_job = True
            if "actions/cache" in uses or "cache" in with_cfg or "enable-cache" in with_cfg:
                has_caching = True
            if "setup-python" in uses and "python-version" in with_cfg:
                py_ver = str(with_cfg["python-version"]).strip()
                if py_ver and py_ver.lower() not in {"3.x", "latest"}:
                    has_python_pin = True
            if any(
                tok in run_cmd for tok in ("deploy", "kubectl apply", "helm upgrade", "docker push")
            ):
                is_deploy_job = True

        if is_deploy_job and not has_env_protection:
            has_deploy_without_env = True

    return WorkflowInfo(
        file_path=file_path,
        name=str(data["name"]) if "name" in data and data["name"] is not None else None,
        triggers=triggers,
        job_names=job_names,
        has_test_job=has_test_job,
        has_dependency_caching=has_caching,
        has_python_version_pin=has_python_pin,
        has_deploy_without_environment=has_deploy_without_env,
        is_valid=True,
    )


def _extract_str_assign(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def parse_alembic_migration(
    content: str,
    file_path: str,
    warnings: list[str] | None = None,
) -> MigrationInfo:
    """Statically parse an Alembic migration file using AST (never executes code)."""
    if not content.strip():
        return MigrationInfo(file_path=file_path, is_valid=False)
    try:
        tree = ast.parse(content, filename=file_path)
    except SyntaxError as exc:
        if warnings is not None:
            warnings.append(f"{file_path}: invalid Python syntax in migration ({exc}).")
        return MigrationInfo(file_path=file_path, is_valid=False)

    revision: str | None = None
    down_revision: str | None = None
    has_upgrade = False
    is_empty_upgrade = False
    has_downgrade = False
    is_empty_downgrade = False
    destructive_ops: list[str] = []

    def _is_empty_body(stmts: list[ast.stmt]) -> bool:
        non_pass = [
            stmt
            for stmt in stmts
            if not isinstance(stmt, ast.Pass)
            and not (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            )
        ]
        return len(non_pass) == 0

    upgrade_node: ast.FunctionDef | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id == "revision":
                        revision = _extract_str_assign(node.value)
                    elif target.id == "down_revision":
                        down_revision = _extract_str_assign(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.value is not None:
                if node.target.id == "revision":
                    revision = _extract_str_assign(node.value)
                elif node.target.id == "down_revision":
                    down_revision = _extract_str_assign(node.value)
        elif isinstance(node, ast.FunctionDef) and node.name == "upgrade":
            has_upgrade = True
            is_empty_upgrade = _is_empty_body(node.body)
            upgrade_node = node
        elif isinstance(node, ast.FunctionDef) and node.name == "downgrade":
            has_downgrade = True
            is_empty_downgrade = _is_empty_body(node.body)

    if upgrade_node is not None:
        for sub in ast.walk(upgrade_node):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                if isinstance(sub.func.value, ast.Name) and sub.func.value.id == "op":
                    if sub.func.attr in _DESTRUCTIVE_OP_CALLS:
                        destructive_ops.append(f"op.{sub.func.attr}")
                    elif sub.func.attr == "execute" and sub.args:
                        first = sub.args[0]
                        if isinstance(first, ast.Constant) and isinstance(first.value, str):
                            sql_lower = first.value.lower()
                            if any(kw in sql_lower for kw in _DESTRUCTIVE_SQL_KEYWORDS):
                                destructive_ops.append("op.execute(destructive SQL)")

    return MigrationInfo(
        file_path=file_path,
        revision=revision,
        down_revision=down_revision,
        has_upgrade=has_upgrade,
        is_empty_upgrade=is_empty_upgrade,
        has_downgrade=has_downgrade,
        is_empty_downgrade=is_empty_downgrade,
        destructive_operations=sorted(set(destructive_ops)),
        is_valid=True,
    )


def compute_risky_migration_file_count(migrations: list[MigrationInfo]) -> int:
    """Count distinct files with static chain or rollback risks.

    This does not determine whether a migration has been applied to a database.
    """
    valid_by_path = {
        migration.file_path: migration for migration in migrations if migration.is_valid
    }
    valid = list(valid_by_path.values())
    with_rev = [migration for migration in valid if migration.revision]
    all_revisions = {migration.revision for migration in with_rev}
    referenced_parents = {
        migration.down_revision for migration in with_rev if migration.down_revision
    }
    risky_paths: set[str] = set()

    if len(with_rev) >= 2:
        heads = sorted(
            (migration for migration in with_rev if migration.revision not in referenced_parents),
            key=lambda migration: migration.file_path,
        )
        risky_paths.update(migration.file_path for migration in heads[1:])
        risky_paths.update(
            migration.file_path
            for migration in with_rev
            if migration.down_revision is not None and migration.down_revision not in all_revisions
        )

    risky_paths.update(
        migration.file_path
        for migration in valid
        if migration.has_upgrade
        and not migration.is_empty_upgrade
        and (not migration.has_downgrade or migration.is_empty_downgrade)
    )
    return min(len(valid_by_path), len(risky_paths))


def is_alembic_migration_path(rel_path: Path) -> bool:
    """Return True if a relative path looks like an Alembic migration script."""
    parts = [p.lower() for p in rel_path.parts]
    return (
        rel_path.suffix == ".py"
        and rel_path.name != "__init__.py"
        and "versions" in parts
        and any(p in parts for p in ("alembic", "migrations"))
    )
