from __future__ import annotations

from dataclasses import dataclass
from typing import Any

"""Custom hash table implementation using separate chaining"""


@dataclass
class Entry:
    """Store a typed database value with an optional expiration timestamp."""

    entry_type: str
    value: Any
    expires_at: float | None = None

    def clone(self) -> Entry:
        if self.entry_type == "list":
            copied_value: Any = list(self.value)
        elif self.entry_type == "hash":
            copied_value = self.value.clone_shallow()
        else:
            copied_value = self.value
        return Entry(
            entry_type=self.entry_type, value=copied_value, expires_at=self.expires_at
        )


class HashTable:
    """Separate-chaining hash table with automatic load-factor resizing."""

    def __init__(self, initial_capacity: int = 32) -> None:
        self._capacity: int = max(8, initial_capacity)
        self._size: int = 0
        self._buckets: list[list[list[Any]]] = [[] for _ in range(self._capacity)]

    def _bucket_index(self, key: str, capacity: int | None = None) -> int:
        cap = self._capacity if capacity is None else capacity
        return hash(key) % cap

    def _resize(self, new_capacity: int) -> None:
        """Double bucket capacity and rehash all existing entries."""
        new_buckets: list[list[list[Any]]] = [[] for _ in range(new_capacity)]
        for bucket in self._buckets:
            for pair in bucket:
                idx = self._bucket_index(pair[0], new_capacity)
                new_buckets[idx].append(pair)
        self._buckets = new_buckets
        self._capacity = new_capacity

    def put(self, key: str, value: Any) -> bool:
        """Insert or update a key-value pair, returning True if the key is new."""
        if (self._size + 1) / self._capacity > 0.75:
            self._resize(self._capacity * 2)

        idx = self._bucket_index(key)
        bucket = self._buckets[idx]
        for pair in bucket:
            if pair[0] == key:
                pair[1] = value
                return False

        bucket.append([key, value])
        self._size += 1
        return True

    def get(self, key: str) -> Any | None:
        """Return the value for a key, or None if the key does not exist."""
        idx = self._bucket_index(key)
        for pair in self._buckets[idx]:
            if pair[0] == key:
                return pair[1]
        return None

    def contains(self, key: str) -> bool:
        idx = self._bucket_index(key)
        return any(pair[0] == key for pair in self._buckets[idx])

    def delete(self, key: str) -> bool:
        """Remove a key from the table, returning True if it was present."""
        idx = self._bucket_index(key)
        bucket = self._buckets[idx]
        for i, pair in enumerate(bucket):
            if pair[0] == key:
                bucket.pop(i)
                self._size -= 1
                return True
        return False

    def clear(self) -> None:
        """Remove all entries and reset bucket storage."""
        self._capacity = 32
        self._size = 0
        self._buckets = [[] for _ in range(self._capacity)]

    def keys(self) -> list[str]:
        """Return a list of all keys currently stored in the table."""
        result: list[str] = []
        for bucket in self._buckets:
            for pair in bucket:
                result.append(pair[0])
        return result

    def items(self) -> list[tuple[str, Any]]:
        """Return all key-value pairs currently stored in the table."""
        result: list[tuple[str, Any]] = []
        for bucket in self._buckets:
            for pair in bucket:
                result.append((pair[0], pair[1]))
        return result

    def clone_shallow(self) -> HashTable:
        cloned = HashTable(initial_capacity=self._capacity)
        for key, value in self.items():
            cloned.put(key, value)
        return cloned

    def clone_entries(self) -> HashTable:
        """Return a deep snapshot of all entries for transaction rollback."""
        cloned = HashTable(initial_capacity=self._capacity)
        for key, entry in self.items():
            cloned.put(key, entry.clone())
        return cloned

    def __len__(self) -> int:
        return self._size
