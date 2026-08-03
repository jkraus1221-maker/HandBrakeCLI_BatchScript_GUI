"""SQLite conversion history.

SQLite is built into Python, requires no server, and safely preserves completed
job details between application launches.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .models import Job


class HistoryDatabase:
    def __init__(self, path: Path):
        """Open the history database and apply lightweight schema upgrades."""
        self.path = path
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS conversions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                completed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                source TEXT NOT NULL,
                output TEXT NOT NULL,
                status TEXT NOT NULL,
                preset TEXT,
                source_size INTEGER,
                output_size INTEGER,
                saved_bytes INTEGER,
                average_fps REAL,
                validation_json TEXT,
                error TEXT,
                gpu_index TEXT,
                gpu_name TEXT
            )
            """
        )
        self.connection.commit()
        # Add newer columns when an existing database came from an older release.
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(conversions)")}
        for name in ("gpu_index", "gpu_name"):
            if name not in columns:
                self.connection.execute(f"ALTER TABLE conversions ADD COLUMN {name} TEXT")
        self.connection.commit()

    def record(self, job: Job) -> None:
        """Store the final state and validation results for one completed job."""
        self.connection.execute(
            """INSERT INTO conversions
            (source, output, status, preset, source_size, output_size,
             saved_bytes, average_fps, validation_json, error, gpu_index, gpu_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job.source, job.output, job.status, job.preset,
                job.source_size, job.output_size, job.saved_bytes,
                job.fps, json.dumps(job.validation), job.error, job.gpu_index, job.gpu_name,
            ),
        )
        self.connection.commit()

    def recent(self, limit: int = 500) -> list[sqlite3.Row]:
        """Return the newest history rows, newest first."""
        return list(self.connection.execute(
            "SELECT * FROM conversions ORDER BY id DESC LIMIT ?", (limit,)
        ))

    def search(self, text: str) -> Iterable[sqlite3.Row]:
        """Search history by source or output path using a partial match."""
        term = f"%{text}%"
        return self.connection.execute(
            "SELECT * FROM conversions WHERE source LIKE ? OR output LIKE ? ORDER BY id DESC",
            (term, term),
        )
