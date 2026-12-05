from __future__ import annotations

import shlex
import sys
from pathlib import Path

from kvstore.engine import KVStore

"""STDIN/STDOUT based CLI for interactive and black-box testing"""


def parse_command(line: str) -> list[str]:
    """Split a raw command line into tokens while preserving quoted strings."""
    try:
        return shlex.split(line)
    except ValueError:
        return line.split()


def run_cli(db_path: str | Path = "data.db") -> None:
    store = KVStore(db_path=db_path)
    interactive = sys.stdin.isatty()

    while True:
        if interactive:
            try:
                raw_line = input("> ")
            except (EOFError, KeyboardInterrupt):
                break
        else:
            raw_line = sys.stdin.readline()
            if not raw_line:
                break

        stripped = raw_line.strip()
        if not stripped:
            continue

        tokens = parse_command(stripped)
        if not tokens:
            continue

        if tokens[0].upper() == "EXIT":
            break

        output_lines = store.execute(tokens)
        for out_line in output_lines:
            sys.stdout.write(out_line + "\n")
        sys.stdout.flush()
