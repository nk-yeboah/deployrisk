"""Static risk checks for Python dependencies and lockfiles."""

from __future__ import annotations

import re

from deployrisk.checks.base import CheckResult
from deployrisk.config import DeployRiskConfig
from deployrisk.scanner.models import DependencySpec, RepositorySnapshot
from deployrisk.schemas import FailureCategory, Severity

_VERSION_NUM_RE = re.compile(r"(\d+)(?:\.(\d+))?")


def _extract_major_minor(specifier: str) -> tuple[str, tuple[int, int]] | None:
    """Extract operator and (major, minor) from simple PEP 440 specifiers."""
    cleaned = specifier.strip()
    for op in ("==", ">=", "<=", "~=", "<", ">"):
        if cleaned.startswith(op):
            rest = cleaned[len(op) :].split(",", 1)[0].strip()
            match = _VERSION_NUM_RE.match(rest)
            if match:
                major = int(match.group(1))
                minor = int(match.group(2) or 0)
                return op, (major, minor)
    return None


class UnpinnedDependenciesCheck:
    """Detect dependencies declared without any version constraint."""

    check_id = "DEP-001"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        unpinned = [d for d in snapshot.parsed.dependencies if d.is_unpinned]
        if not unpinned:
            return []

        names = [d.name for d in unpinned]
        weight = min(22.0, 10.0 + len(unpinned) * 4.0)
        severity = Severity.HIGH if len(unpinned) >= 3 else Severity.MEDIUM
        first = unpinned[0]
        evidence = [
            f"{d.name} ({d.specifier or 'unpinned'}) in {d.source_file}"
            + (f":{d.line_number}" if d.line_number else "")
            for d in unpinned[:5]
        ]
        return [
            CheckResult(
                id=self.check_id,
                title="Unpinned direct dependencies",
                category=FailureCategory.DEPENDENCY,
                severity=severity,
                description=(
                    f"Found {len(unpinned)} dependency(ies) without version constraints, "
                    "which can pull breaking upstream releases at build or deploy time."
                ),
                evidence=evidence,
                remediation=(
                    f"Pin unpinned dependencies ({', '.join(names[:3])}) in {first.source_file} "
                    "with compatible version bounds such as '>=1.0,<2.0' or commit a lockfile."
                ),
                weight=weight,
                file_path=first.source_file,
                line_number=first.line_number,
            )
        ]


class BroadVersionConstraintCheck:
    """Detect dependencies with open-ended lower bounds or wildcard pins."""

    check_id = "DEP-002"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        broad = [d for d in snapshot.parsed.dependencies if d.is_broad_constraint]
        if not broad:
            return []

        weight = min(14.0, 5.0 + len(broad) * 3.0)
        first = broad[0]
        evidence = [
            f"{d.name} ({d.specifier}) in {d.source_file}"
            + (f":{d.line_number}" if d.line_number else "")
            for d in broad[:5]
        ]
        return [
            CheckResult(
                id=self.check_id,
                title="Overly broad dependency version constraints",
                category=FailureCategory.DEPENDENCY,
                severity=Severity.MEDIUM,
                description=(
                    f"Found {len(broad)} dependency(ies) with lower-bound-only or wildcard "
                    "constraints that allow unbounded major-version upgrades."
                ),
                evidence=evidence,
                remediation=(
                    f"Add upper major-version bounds to {first.name} ({first.specifier}) in "
                    f"{first.source_file} (for example, '>=2.0,<3.0')."
                ),
                weight=weight,
                file_path=first.source_file,
                line_number=first.line_number,
            )
        ]


class ConflictingDependenciesCheck:
    """Detect conflicting direct dependencies using a curated compatibility rule set."""

    check_id = "DEP-003"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        deps = snapshot.parsed.dependencies
        if not deps:
            return []

        by_name: dict[str, list[DependencySpec]] = {}
        for dep in deps:
            by_name.setdefault(dep.name.lower().replace("_", "-"), []).append(dep)

        conflicts: list[str] = []

        # 1. Duplicate contradictory pins for the same package
        for pkg_name, entries in by_name.items():
            pinned_vals = {
                e.specifier.strip()
                for e in entries
                if e.specifier.strip()
            }
            if len(pinned_vals) > 1:
                conflicts.append(
                    f"Conflicting constraints for '{pkg_name}': {', '.join(sorted(pinned_vals))}"
                )

        # 2. Curated ecosystem compatibility rules
        def _has_min(pkg: str, min_ver: tuple[int, int]) -> bool:
            for e in by_name.get(pkg, []):
                parsed = _extract_major_minor(e.specifier)
                if parsed and parsed[0] in {">=", "==", ">", "~="} and parsed[1] >= min_ver:
                    return True
            return False

        def _has_max_below(pkg: str, max_ver: tuple[int, int]) -> bool:
            for e in by_name.get(pkg, []):
                parsed = _extract_major_minor(e.specifier)
                if not parsed:
                    continue
                op, ver = parsed
                if op == "<" and ver <= max_ver:
                    return True
                if op in {"<=", "=="} and ver < max_ver:
                    return True
            return False

        if _has_min("fastapi", (0, 110)) and _has_max_below("pydantic", (2, 0)):
            conflicts.append("fastapi>=0.110 requires pydantic>=2.0, but pydantic<2.0 is specified.")
        if _has_max_below("fastapi", (0, 100)) and _has_min("pydantic", (2, 0)):
            conflicts.append("fastapi<0.100 is incompatible with pydantic>=2.0.")
        if _has_min("sqlalchemy", (2, 0)) and _has_max_below("databases", (0, 8)):
            conflicts.append("sqlalchemy>=2.0 conflicts with databases<0.8.")
        if _has_min("flask", (3, 0)) and _has_max_below("werkzeug", (3, 0)):
            conflicts.append("flask>=3.0 requires werkzeug>=3.0.")
        if _has_min("django", (5, 0)) and _has_max_below("djangorestframework", (3, 15)):
            conflicts.append("django>=5.0 typically requires djangorestframework>=3.15.")

        if not conflicts:
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="Potentially conflicting dependencies detected",
                category=FailureCategory.DEPENDENCY,
                severity=Severity.CRITICAL,
                description=(
                    "Direct dependency declarations contain version conflicts that may fail "
                    "pip/uv resolution or cause runtime ImportError/AttributeError."
                ),
                evidence=conflicts[:5],
                remediation=(
                    "Align incompatible package versions and verify resolution with "
                    "'uv lock' or 'pip check' before deploying."
                ),
                weight=22.0,
                file_path=deps[0].source_file,
            )
        ]


class MissingLockfileCheck:
    """Detect Python dependency declarations without a committed lockfile."""

    check_id = "DEP-004"

    def evaluate(self, snapshot: RepositorySnapshot, config: DeployRiskConfig) -> list[CheckResult]:
        if not snapshot.parsed.dependencies:
            return []
        if any(lf.is_valid for lf in snapshot.parsed.lockfiles):
            return []

        return [
            CheckResult(
                id=self.check_id,
                title="No dependency lockfile found",
                category=FailureCategory.DEPENDENCY,
                severity=Severity.LOW,
                description=(
                    "Dependencies are declared without a poetry.lock or uv.lock file, "
                    "allowing transitive dependency drift between builds."
                ),
                evidence=[f"{len(snapshot.parsed.dependencies)} dependencies without lockfile"],
                remediation="Generate and commit a lockfile (uv.lock or poetry.lock) for reproducible builds.",
                weight=6.0,
            )
        ]
