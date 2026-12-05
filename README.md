## AI Usage Disclosure

I used Gemini throughout this project as a development, testing, and documentation assistant. Specifically, I used it to plan the modular architecture (separate-chaining hash table index, append-only WAL persistence, TTL handling, transactions, and STDIN/STDOUT CLI), troubleshoot issues such as import typos, Windows PowerShell execution, and Ruff linting/formatting errors, configure GitHub Actions CI, and generate the `tests/test_kvstore.py` test suite and `README.md` documentation. Representative prompts I used included asking how to structure the key-value store cleanly without built-in Python dictionaries for indexing, how to add an interactive `> ` prompt without breaking piped input for Gradebot, how to resolve Ruff import-ordering and docstring errors, and requesting a concise `README.md` covering the project's architecture, commands, and testing workflow. All code was run, verified locally with `pytest` and `ruff`, and validated against the official `Gradebot` grading client; the submitted Gradebot screenshot was captured directly from my own terminal.

# Simple Key-Value Store

A lightweight, persistent, Redis-inspired key-value database engine written in Python. It uses a custom separate-chaining hash table for in-memory indexing, an append-only write-ahead log (`data.db`) for crash recovery, and a line-oriented STDIN/STDOUT interface for both interactive and automated use.

## Architecture

The codebase separates indexing, durability, command execution, and I/O into four modules under `kvstore/`:

```text
Build-a-Database-Project/
├── main.py                  # CLI entry point
├── kvstore/
│   ├── __init__.py          # Package marker
│   ├── index.py             # Custom separate-chaining HashTable and Entry dataclass
│   ├── storage.py           # AppendOnlyLog (JSON-lines WAL with flush + fsync)
│   ├── engine.py            # KVStore command execution, TTL, and transaction engine
│   └── cli.py               # STDIN/STDOUT parser and REPL loop
├── tests/
│   └── test_kvstore.py      # Unit and black-box CLI pytest suite
├── pyproject.toml           # Ruff linting and formatting configuration
└── .github/workflows/ci.yml # GitHub Actions CI (Ruff + pytest)
```

### Key Design Decisions

- **Custom In-Memory Index (`kvstore/index.py`):** Implements `HashTable` from scratch using separate chaining and automatic load-factor resizing without relying on Python's built-in `dict` for database indexing.
- **Durable Append-Only Log (`kvstore/storage.py`):** Persists every mutating operation to `data.db` as newline-delimited JSON records, calling `flush()` and `os.fsync()` on write. On startup, `KVStore` replays `data.db` to reconstruct in-memory state.
- **Deterministic TTL Recovery (`kvstore/engine.py`):** `EXPIRE` converts relative durations into absolute Unix timestamps (`EXPIREAT`) before writing to `data.db`, preventing timers from resetting across restarts. Expired keys are removed via lazy eviction on access.
- **Atomic Transactions (`kvstore/engine.py`):** `BEGIN` captures a deep snapshot of the index (`clone_entries()`) and buffers log records in memory. `COMMIT` flushes the batch atomically to disk; `ABORT` discards buffered records and restores the snapshot.
- **Dual-Mode CLI (`kvstore/cli.py`):** Detects interactive terminals with `sys.stdin.isatty()` to display a `> ` prompt for manual sessions while suppressing prompts during piped/scripted execution.

## Supported Commands

### Strings & Key Management

| Command | Syntax | Description |
| :--- | :--- | :--- |
| `SET` | `SET <key> <value>` | Store or overwrite a string value (`OK`) |
| `GET` | `GET <key>` | Retrieve a string value, or empty line if missing |
| `DEL` | `DEL <key>` | Delete a key (`1` if deleted, `0` if absent) |
| `EXISTS` | `EXISTS <key>` | Check if a live key exists (`1` or `0`) |
| `MSET` | `MSET <k1> <v1> [k2 v2 ...]` | Set multiple key-value pairs (`OK`) |
| `MGET` | `MGET <k1> [k2 ...]` | Retrieve multiple string values (`nil` for missing keys) |
| `RANGE` | `RANGE <start> <end>` | Return live keys sorted lexicographically within `[start, end]`, terminated by `END` |
| `FLUSHDB` | `FLUSHDB` | Clear all keys from the store (`OK`) |

### Expiration & Counters

| Command | Syntax | Description |
| :--- | :--- | :--- |
| `EXPIRE` | `EXPIRE <key> <seconds>` | Set a time-to-live on an existing key (`1` if set, `0` if missing) |
| `TTL` | `TTL <key>` | Remaining seconds (`-1` if no expiration, `-2` if missing/expired) |
| `INCR` | `INCR <key>` | Increment an integer value by 1 (initializes missing keys to `1`) |
| `DECR` | `DECR <key>` | Decrement an integer value by 1 (initializes missing keys to `-1`) |

### Transactions

| Command | Syntax | Description |
| :--- | :--- | :--- |
| `BEGIN` | `BEGIN` | Start a transaction with read-your-writes isolation (`OK`) |
| `COMMIT` | `COMMIT` | Persist all buffered transaction mutations to `data.db` (`OK`) |
| `ABORT` | `ABORT` | Roll back all uncommitted mutations (`OK`) |

### Hashes & Lists

| Command | Syntax | Description |
| :--- | :--- | :--- |
| `HSET` | `HSET <key> <field> <value>` | Set a field in a hash (`1` if new field, `0` if updated) |
| `HGET` | `HGET <key> <field>` | Retrieve a hash field value |
| `HGETALL` | `HGETALL <key>` | Return all field/value pairs in a hash |
| `LPUSH` | `LPUSH <key> <val> [val ...]` | Prepend one or more values to a list; returns new length |
| `RPUSH` | `RPUSH <key> <val> [val ...]` | Append one or more values to a list; returns new length |
| `LRANGE` | `LRANGE <key> <start> <stop>` | Return list elements in the inclusive index range (supports negative indices) |
| `LPOP` | `LPOP <key>` | Remove and return the first element of a list |
| `RPOP` | `RPOP <key>` | Remove and return the last element of a list |

Use `EXIT` to close the CLI session cleanly.

## Running the CLI

Requires **Python 3.10+**. No third-party runtime dependencies are needed.

```bash
python main.py
```

Example interactive session:

```text
> SET greeting "hello world"
OK
> GET greeting
hello world
> BEGIN
OK
> SET temp 123
OK
> ABORT
OK
> EXISTS temp
0
> EXIT
```

Piped execution (for automated testing):

```bash
printf "SET k1 v1\nGET k1\nEXIT\n" | python main.py
```

## Testing & Linting

Install development tools:

```bash
pip install pytest ruff
```

Run the test suite and linter locally:

```bash
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
```

GitHub Actions automatically runs `ruff check`, `ruff format --check`, and `pytest` on every push and pull request to `main`.