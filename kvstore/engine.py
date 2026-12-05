from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

from kvstore.index import Entry, HashTable
from kvstore.storage import AppendOnlyLog

"""Command execution supporting strings, hashes, lists, TTL, and transactions"""


class KVStore:
    """In-memory key-value database engine backed by an append-only log."""

    def __init__(self, db_path: str | Path = "data.db") -> None:
        """Initialize the store and replay existing records from disk."""
        self._store = HashTable()
        self._log = AppendOnlyLog(db_path)
        self._in_txn: bool = False
        self._txn_snapshot: HashTable | None = None
        self._txn_records: list[list[Any]] = []
        self._replay()

    def _replay(self) -> None:
        """Rebuild in-memory state by replaying all logged WAL records."""
        for record in self._log.read_all():
            self._apply_record(record)

    def _apply_record(self, record: list[Any]) -> None:
        """Apply a single deserialized WAL record to in-memory state."""
        op = record[0]
        if op == "SET" and len(record) == 3:
            self._store.put(record[1], Entry("string", record[2]))
        elif op == "DEL" and len(record) == 2:
            self._store.delete(record[1])
        elif op == "MSET":
            pairs = record[1:]
            for i in range(0, len(pairs) - 1, 2):
                self._store.put(pairs[i], Entry("string", pairs[i + 1]))
        elif op == "EXPIREAT" and len(record) == 3:
            entry = self._store.get(record[1])
            if entry is not None:
                entry.expires_at = float(record[2])
        elif op == "HSET" and len(record) == 4:
            self._apply_hset(record[1], record[2], record[3])
        elif op == "LPUSH" and len(record) == 3:
            self._apply_list_push(record[1], record[2], left=True)
        elif op == "RPUSH" and len(record) == 3:
            self._apply_list_push(record[1], record[2], left=False)
        elif op == "LPOP" and len(record) == 2:
            self._apply_list_pop(record[1], left=True)
        elif op == "RPOP" and len(record) == 2:
            self._apply_list_pop(record[1], left=False)
        elif op == "INCR" and len(record) == 2:
            self._apply_counter(record[1], delta=1)
        elif op == "DECR" and len(record) == 2:
            self._apply_counter(record[1], delta=-1)
        elif op == "FLUSHDB":
            self._store.clear()

    def _persist(self, record: list[Any]) -> None:
        """Buffer a record during a transaction or persist it immediately."""
        if self._in_txn:
            self._txn_records.append(record)
        else:
            self._log.append(record)

    def _get_live_entry(self, key: str) -> Entry | None:
        """Return an unexpired entry, lazily deleting it if its TTL elapsed."""
        entry = self._store.get(key)
        if entry is None:
            return None
        if entry.expires_at is not None and time.time() >= entry.expires_at:
            self._store.delete(key)
            return None
        return entry

    def _apply_hset(self, hash_key: str, field: str, value: Any) -> int:
        """Set a hash field and return 1 if newly created or 0 if updated."""
        entry = self._get_live_entry(hash_key)
        if entry is None or entry.entry_type != "hash":
            inner = HashTable()
            inner.put(field, value)
            self._store.put(hash_key, Entry("hash", inner))
            return 1
        created = entry.value.put(field, value)
        return 1 if created else 0

    def _apply_list_push(self, list_key: str, value: Any, left: bool) -> int:
        """Push an item to the left or right of a list and return its length."""
        entry = self._get_live_entry(list_key)
        if entry is None or entry.entry_type != "list":
            self._store.put(list_key, Entry("list", [value]))
            return 1
        if left:
            entry.value.insert(0, value)
        else:
            entry.value.append(value)
        return len(entry.value)

    def _apply_list_pop(self, list_key: str, left: bool) -> str | None:
        """Pop an item from the left or right of a list, deleting empty lists."""
        entry = self._get_live_entry(list_key)
        if entry is None or entry.entry_type != "list" or len(entry.value) == 0:
            return None
        item = entry.value.pop(0) if left else entry.value.pop()
        if len(entry.value) == 0:
            self._store.delete(list_key)
        return item

    def _apply_counter(self, key: str, delta: int) -> int | None:
        """Atomically increment or decrement an integer string value."""
        entry = self._get_live_entry(key)
        if entry is None:
            new_val = delta
            self._store.put(key, Entry("string", str(new_val)))
            return new_val
        if entry.entry_type != "string":
            return None
        try:
            current_val = int(entry.value)
        except ValueError:
            return None
        new_val = current_val + delta
        entry.value = str(new_val)
        return new_val

    def execute(self, tokens: list[str]) -> list[str]:
        """Execute a tokenized command and return formatted output lines."""
        if not tokens:
            return []

        cmd = tokens[0].upper()

        if cmd == "SET" and len(tokens) >= 3:
            key = tokens[1]
            value = " ".join(tokens[2:])
            self._store.put(key, Entry("string", value))
            self._persist(["SET", key, value])
            return ["OK"]

        if cmd == "GET" and len(tokens) >= 2:
            entry = self._get_live_entry(tokens[1])
            if entry is None or entry.entry_type != "string":
                return [""]
            return [entry.value]

        if cmd == "DEL" and len(tokens) >= 2:
            key = tokens[1]
            entry = self._get_live_entry(key)
            if entry is None:
                return ["0"]
            self._store.delete(key)
            self._persist(["DEL", key])
            return ["1"]

        if cmd == "EXISTS" and len(tokens) >= 2:
            return ["1" if self._get_live_entry(tokens[1]) is not None else "0"]

        if cmd == "MSET" and len(tokens) >= 3 and (len(tokens) - 1) % 2 == 0:
            pairs = tokens[1:]
            for i in range(0, len(pairs), 2):
                self._store.put(pairs[i], Entry("string", pairs[i + 1]))
            self._persist(["MSET", *pairs])
            return ["OK"]

        if cmd == "MGET" and len(tokens) >= 2:
            out: list[str] = []
            for key in tokens[1:]:
                entry = self._get_live_entry(key)
                if entry is None or entry.entry_type != "string":
                    out.append("nil")
                else:
                    out.append(entry.value)
            return out

        if cmd == "EXPIRE" and len(tokens) >= 3:
            key = tokens[1]
            try:
                seconds = float(tokens[2])
            except ValueError:
                return ["ERR: Invalid expire time"]
            entry = self._get_live_entry(key)
            if entry is None:
                return ["0"]
            expires_at = time.time() + seconds
            entry.expires_at = expires_at
            self._persist(["EXPIREAT", key, expires_at])
            return ["1"]

        if cmd == "TTL" and len(tokens) >= 2:
            entry = self._get_live_entry(tokens[1])
            if entry is None:
                return ["-2"]
            if entry.expires_at is None:
                return ["-1"]
            remaining = max(0, math.ceil(entry.expires_at - time.time()))
            return [str(remaining)]

        if cmd == "RANGE" and len(tokens) >= 3:
            start, end = tokens[1], tokens[2]
            matched: list[str] = []
            for key in self._store.keys():
                if self._get_live_entry(key) is None:
                    continue
                if start != "" and key < start:
                    continue
                if end != "" and key > end:
                    continue
                matched.append(key)
            matched.sort()
            matched.append("END")
            return matched

        if cmd == "BEGIN":
            if self._in_txn:
                return ["ERR: Transaction already active"]
            self._in_txn = True
            self._txn_snapshot = self._store.clone_entries()
            self._txn_records = []
            return ["OK"]

        if cmd == "COMMIT":
            if not self._in_txn:
                return ["ERR: No active transaction"]
            self._log.append_batch(self._txn_records)
            self._in_txn = False
            self._txn_snapshot = None
            self._txn_records = []
            return ["OK"]

        if cmd == "ABORT":
            if not self._in_txn:
                return ["ERR: No active transaction"]
            if self._txn_snapshot is not None:
                self._store = self._txn_snapshot
            self._in_txn = False
            self._txn_snapshot = None
            self._txn_records = []
            return ["OK"]

        if cmd == "HSET" and len(tokens) >= 4:
            hash_key, field = tokens[1], tokens[2]
            value = " ".join(tokens[3:])
            created = self._apply_hset(hash_key, field, value)
            self._persist(["HSET", hash_key, field, value])
            return [str(created)]

        if cmd == "HGET" and len(tokens) >= 3:
            entry = self._get_live_entry(tokens[1])
            if entry is None or entry.entry_type != "hash":
                return [""]
            val = entry.value.get(tokens[2])
            return [val if val is not None else ""]

        if cmd == "HGETALL" and len(tokens) >= 2:
            entry = self._get_live_entry(tokens[1])
            if entry is None or entry.entry_type != "hash":
                return [""]
            out = []
            for field, val in entry.value.items():
                out.append(field)
                out.append(val)
            return out if out else [""]

        if cmd == "LPUSH" and len(tokens) >= 3:
            key = tokens[1]
            length = 0
            for value in tokens[2:]:
                length = self._apply_list_push(key, value, left=True)
                self._persist(["LPUSH", key, value])
            return [str(length)]

        if cmd == "RPUSH" and len(tokens) >= 3:
            key = tokens[1]
            length = 0
            for value in tokens[2:]:
                length = self._apply_list_push(key, value, left=False)
                self._persist(["RPUSH", key, value])
            return [str(length)]

        if cmd == "LRANGE" and len(tokens) >= 4:
            entry = self._get_live_entry(tokens[1])
            if entry is None or entry.entry_type != "list":
                return [""]
            try:
                start = int(tokens[2])
                stop = int(tokens[3])
            except ValueError:
                return ["ERR: Invalid range index"]
            items = entry.value
            length = len(items)
            if start < 0:
                start = max(0, length + start)
            if stop < 0:
                stop = length + stop
            if start >= length or stop < start:
                return [""]
            stop = min(stop, length - 1)
            return list(items[start : stop + 1])

        if cmd == "LPOP" and len(tokens) >= 2:
            popped = self._apply_list_pop(tokens[1], left=True)
            if popped is None:
                return [""]
            self._persist(["LPOP", tokens[1]])
            return [popped]

        if cmd == "RPOP" and len(tokens) >= 2:
            popped = self._apply_list_pop(tokens[1], left=False)
            if popped is None:
                return [""]
            self._persist(["RPOP", tokens[1]])
            return [popped]

        if cmd == "INCR" and len(tokens) >= 2:
            result = self._apply_counter(tokens[1], delta=1)
            if result is None:
                return ["ERR: Value is not an integer"]
            self._persist(["INCR", tokens[1]])
            return [str(result)]

        if cmd == "DECR" and len(tokens) >= 2:
            result = self._apply_counter(tokens[1], delta=-1)
            if result is None:
                return ["ERR: Value is not an integer"]
            self._persist(["DECR", tokens[1]])
            return [str(result)]

        if cmd == "FLUSHDB":
            self._store.clear()
            self._persist(["FLUSHDB"])
            return ["OK"]

        return [f"ERR unknown or malformed command '{cmd}'"]
