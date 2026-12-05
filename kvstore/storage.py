from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

"""Append only write ahead log persistence layer for kvstore"""


class AppendOnlyLog:
    """Manage durable JSON-lines persistence and crash recovery for data.db."""

    def __init__(self, file_path: str | Path = "data.db") -> None:
        """Initialize the log backed by the specified database file path."""
        self.file_path = Path(file_path)

    def append(self, record: list[Any]) -> None:
        """Append and flush a single command record to disk."""
        self.append_batch([record])

    def append_batch(self, records: list[list[Any]]) -> None:
        """Flush and fsync a batch of command records to disk."""
        if not records:
            return
        with self.file_path.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def read_all(self) -> list[list[Any]]:
        """Read and deserialize all valid records from the log file."""
        if not self.file_path.exists():
            return []

        records: list[list[Any]] = []
        with self.file_path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, list) and len(parsed) > 0:
                    records.append(parsed)
        return records
