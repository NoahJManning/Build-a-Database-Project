from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any

#Append only write ahead log persistence layer for kvstore

class AppendOnlyLog:
    def __init__(self, file_path: str | Path = "data.db") -> None:
        self.file_path = Path(file_path)

    def append(self, record: list[Any]) -> None:
        self.append_batch([record])

    def append_batch(self, records: list[list[Any]]) -> None:
        if not records:
            return
        with self.file_path.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def read_all(self) -> list[list[Any]]:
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