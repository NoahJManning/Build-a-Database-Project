"""
Unit and integration tests for the custom index, storage, engine, and CLI.
DISCLAIMER: These tests are completely AI-generated
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from kvstore.engine import KVStore
from kvstore.index import HashTable


def test_hash_table_crud_and_resize() -> None:
    table = HashTable(initial_capacity=8)
    for i in range(50):
        assert table.put(f"k{i}", f"v{i}") is True
    assert len(table) == 50
    assert table.put("k0", "updated") is False
    assert table.get("k0") == "updated"
    assert table.delete("k10") is True
    assert table.contains("k10") is False


def test_basic_set_get_overwrite_del_exists(tmp_path: Path) -> None:
    db = tmp_path / "data.db"
    store = KVStore(db)
    assert store.execute(["SET", "a", "1"]) == ["OK"]
    assert store.execute(["GET", "a"]) == ["1"]
    assert store.execute(["SET", "a", "2"]) == ["OK"]
    assert store.execute(["GET", "a"]) == ["2"]
    assert store.execute(["EXISTS", "a"]) == ["1"]
    assert store.execute(["DEL", "a"]) == ["1"]
    assert store.execute(["EXISTS", "a"]) == ["0"]
    assert store.execute(["GET", "a"]) == [""]


def test_persistence_across_restart(tmp_path: Path) -> None:
    db = tmp_path / "data.db"
    store1 = KVStore(db)
    store1.execute(["SET", "persist_key", "hello"])
    assert db.exists()

    store2 = KVStore(db)
    assert store2.execute(["GET", "persist_key"]) == ["hello"]


def test_mset_mget_and_range(tmp_path: Path) -> None:
    store = KVStore(tmp_path / "data.db")
    assert store.execute(
        ["MSET", "a", "1", "b", "2", "c", "3", "d", "4", "e", "5"]
    ) == ["OK"]
    assert store.execute(["MGET", "b", "a", "missing"]) == ["2", "1", "nil"]
    assert store.execute(["RANGE", "b", "d"]) == ["b", "c", "d", "END"]
    assert store.execute(["RANGE", "", "c"]) == ["a", "b", "c", "END"]
    assert store.execute(["RANGE", "d", ""]) == ["d", "e", "END"]


def test_ttl_and_lazy_expiration(tmp_path: Path) -> None:
    store = KVStore(tmp_path / "data.db")
    store.execute(["SET", "temp", "val"])
    assert store.execute(["TTL", "temp"]) == ["-1"]
    assert store.execute(["EXPIRE", "temp", "0.2"]) == ["1"]
    assert store.execute(["GET", "temp"]) == ["val"]
    time.sleep(0.25)
    assert store.execute(["GET", "temp"]) == [""]
    assert store.execute(["TTL", "temp"]) == ["-2"]


def test_transactions_abort_and_commit(tmp_path: Path) -> None:
    db = tmp_path / "data.db"
    store = KVStore(db)
    store.execute(["BEGIN"])
    store.execute(["SET", "tx_abort", "nope"])
    assert store.execute(["GET", "tx_abort"]) == ["nope"]
    store.execute(["ABORT"])
    assert store.execute(["GET", "tx_abort"]) == [""]

    store.execute(["BEGIN"])
    store.execute(["SET", "tx_commit", "saved"])
    store.execute(["COMMIT"])

    restarted = KVStore(db)
    assert restarted.execute(["GET", "tx_commit"]) == ["saved"]


def test_hashes_lists_counters_flushdb(tmp_path: Path) -> None:
    store = KVStore(tmp_path / "data.db")
    assert store.execute(["HSET", "user", "f1", "v1"]) == ["1"]
    assert store.execute(["HSET", "user", "f2", "v2"]) == ["1"]
    assert store.execute(["HGET", "user", "f1"]) == ["v1"]
    hgetall = store.execute(["HGETALL", "user"])
    assert "f1" in hgetall and "v1" in hgetall and "f2" in hgetall and "v2" in hgetall

    assert store.execute(["LPUSH", "mylist", "item1"]) == ["1"]
    assert store.execute(["RPUSH", "mylist", "item2"]) == ["2"]
    assert store.execute(["LPUSH", "mylist", "item3"]) == ["3"]
    assert store.execute(["LRANGE", "mylist", "0", "-1"]) == [
        "item3",
        "item1",
        "item2",
    ]
    assert store.execute(["LPOP", "mylist"]) == ["item3"]

    assert store.execute(["INCR", "cnt"]) == ["1"]
    assert store.execute(["INCR", "cnt"]) == ["2"]
    assert store.execute(["DECR", "cnt"]) == ["1"]

    assert store.execute(["FLUSHDB"]) == ["OK"]
    assert store.execute(["GET", "cnt"]) == [""]


def test_cli_blackbox_restart(tmp_path: Path) -> None:
    main_script = Path(__file__).resolve().parent.parent / "main.py"

    proc1 = subprocess.run(
        [sys.executable, str(main_script)],
        input='SET k1 v1\nRANGE "" z\nEXIT\n',
        text=True,
        capture_output=True,
        cwd=tmp_path,
        check=True,
    )
    assert proc1.stdout.splitlines() == ["OK", "k1", "END"]

    proc2 = subprocess.run(
        [sys.executable, str(main_script)],
        input="GET k1\nGET missing\nEXIT\n",
        text=True,
        capture_output=True,
        cwd=tmp_path,
        check=True,
    )
    assert proc2.stdout.splitlines() == ["v1", ""]
