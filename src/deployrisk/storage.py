"""SQLite persistence for DeployRisk scan history and explanations."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from deployrisk.schemas import ScanReport


class ScanHistoryStore:
    """Stores and retrieves ScanReport records in a local SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scans (
                    scan_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    repo_path TEXT NOT NULL,
                    target TEXT NOT NULL,
                    risk_score REAL NOT NULL,
                    risk_level TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )

    def save(self, report: ScanReport) -> None:
        """Persist a ScanReport to SQLite."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO scans (
                    scan_id, timestamp, repo_path, target, risk_score, risk_level, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.scan_id,
                    report.timestamp.isoformat(),
                    report.repo_path,
                    report.target,
                    report.risk_score,
                    report.risk_level.value,
                    report.model_dump_json(),
                ),
            )

    def get(self, scan_id: str) -> ScanReport | None:
        """Retrieve a saved ScanReport by its scan_id, or None if not found."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM scans WHERE scan_id = ?",
                (scan_id,),
            ).fetchone()
        if row is None:
            return None
        return ScanReport.model_validate_json(row[0])

    def list_recent(self, limit: int = 20) -> list[ScanReport]:
        """Return the most recent ScanReports ordered by timestamp descending."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT report_json FROM scans ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [ScanReport.model_validate_json(r[0]) for r in rows]
