"""SQLite persistence for API scan reports and request trace IDs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from deployrisk.api.models import ScanHistoryItem
from deployrisk.schemas import ScanReport


class ApiScanStore:
    """Persist API scans without exposing temporary workspace paths."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path, timeout=5)
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS api_scans (
                    scan_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    target TEXT NOT NULL,
                    risk_score REAL NOT NULL,
                    risk_level TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    report_json TEXT NOT NULL
                )
                """
            )

    def save(self, report: ScanReport, request_id: str) -> None:
        """Store the complete report and its originating request ID."""
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO api_scans (
                    scan_id, timestamp, target, risk_score, risk_level, request_id, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.scan_id,
                    report.timestamp.isoformat(),
                    report.target,
                    report.risk_score,
                    report.risk_level.value,
                    request_id,
                    report.model_dump_json(),
                ),
            )

    def get(self, scan_id: str) -> ScanReport | None:
        """Return one complete stored report, if it exists."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT report_json FROM api_scans WHERE scan_id = ?",
                (scan_id,),
            ).fetchone()
        return ScanReport.model_validate_json(row[0]) if row else None

    def list_page(self, limit: int, offset: int) -> tuple[list[ScanHistoryItem], int]:
        """Return a bounded page of safe scan summaries and the total count."""
        with self._connect() as connection:
            total = connection.execute("SELECT COUNT(*) FROM api_scans").fetchone()[0]
            rows = connection.execute(
                """
                SELECT scan_id, timestamp, target, risk_score, risk_level, request_id
                FROM api_scans
                ORDER BY timestamp DESC, scan_id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        items = [
            ScanHistoryItem(
                scan_id=row[0],
                timestamp=row[1],
                target=row[2],
                risk_score=row[3],
                risk_level=row[4],
                request_id=row[5],
            )
            for row in rows
        ]
        return items, total
