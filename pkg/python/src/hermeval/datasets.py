# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Datasets as the user provides them: reading a local file, and pinning
its content.

A dataset is a file the user brings (`local.dataset_path`); hermeval never
downloads one during a run. It reads JSON Lines, JSON (a list of objects,
or an object with a `data` list), Parquet (with pyarrow) and CSV (every
value as text, for the user's own datasets).

Two hashes pin a dataset:

- `dataset.sha256`, the file's bytes: what the user's copy is.
- `dataset.content_sha256`, its rows: each row as canonical JSON (sorted
  keys, no spacing, characters as they are), one per line, in order. It
  does not change when the same rows are stored in another format, split
  into other files, or written with other escaping, so it decides whether
  two runs used the same data.
"""

import csv
import json
from pathlib import Path
from typing import Any

from hermeval.spec import canonical_json, sha256_text

FORMATS = ("jsonl", "json", "parquet", "csv")


class NeedsPyarrow(ValueError):
    """A Parquet file that could not be read because pyarrow could not be
    had (not installed, no uv, or offline with none in uv's cache), as
    opposed to a file that is not readable Parquet. `reason` says why,
    without a hint, for callers that give their own."""

    def __init__(self, message: str, reason: str | None = None):
        super().__init__(message)
        self.reason = reason or message


def format_of(path: Path, declared: str | None = None) -> str:
    """The file's format: as declared (`dataset.format`), else by its
    extension (.jsonl and .ndjson, .json, .parquet, .csv); JSON Lines when
    neither says."""
    if declared:
        if declared not in FORMATS:
            raise ValueError(
                f'dataset.format "{declared}" is not one of {", ".join(FORMATS)}'
            )
        return declared
    suffix = path.suffix.lower()
    return {".json": "json", ".parquet": "parquet", ".csv": "csv"}.get(suffix, "jsonl")


def read_rows(path: Path, declared: str | None = None) -> list[dict[str, Any]]:
    """Every row of a dataset file, in order, as objects."""
    kind = format_of(path, declared)
    if kind == "parquet":
        return _parquet(path)
    if kind == "csv":
        with open(path, encoding="utf-8", newline="") as file:
            return [dict(row) for row in csv.DictReader(file)]
    if kind == "json":
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"{path}: not JSON ({error})") from error
        rows = loaded.get("data") if isinstance(loaded, dict) else loaded
        if not isinstance(rows, list):
            raise ValueError(f"{path}: a JSON dataset is a list of objects")
        bad = next((i for i, row in enumerate(rows) if not isinstance(row, dict)), None)
        if bad is not None:
            raise ValueError(f"{path}: item {bad + 1} is not a JSON object")
        return rows
    rows = []
    with open(path, encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as error:
                raise ValueError(
                    f"{path}, line {number}: not JSON ({error})"
                ) from error
            if not isinstance(row, dict):
                raise ValueError(f"{path}, line {number}: not a JSON object")
            rows.append(row)
    return rows


def _parquet(path: Path) -> list[dict[str, Any]]:
    """A Parquet file's rows: with pyarrow when installed, else with
    pyarrow's wheel through uv (from uv's cache when offline)."""
    try:
        import pyarrow.parquet as parquet
    except ImportError:
        from hermeval import harness

        try:
            return harness._parquet_rows(path.read_bytes())
        except NeedsPyarrow as error:
            raise NeedsPyarrow(
                f"{path} is Parquet, which needs pyarrow ({error.reason}). Install "
                '"hermeval[hub]", or convert the file to JSON Lines on a machine '
                f"that has pyarrow or a network: `hermeval convert-dataset {path} "
                f"--out {path.with_suffix('.jsonl')}`",
                error.reason,
            ) from error
        except ValueError as error:
            reason = str(error).removeprefix("not readable Parquet: ")
            raise ValueError(f"{path} is not readable Parquet: {reason}") from error
    try:
        return parquet.read_table(path).to_pylist()
    except (OSError, ValueError) as error:
        raise ValueError(f"{path} is not readable Parquet: {error}") from error


def content_sha256(rows: list[dict[str, Any]]) -> str:
    """The rows' content hash: canonical JSON per row, one per line, in
    order. Values Parquet stores as numpy or date types are written as
    their JSON or text form first."""
    return sha256_text("\n".join(canonical_json(_plain(row)) for row in rows))


def row_sha256s(rows: list[dict[str, Any]]) -> list[str]:
    """Each row's hash (its canonical JSON), in order: what a lock file
    keeps beside it, so a mismatch can say which rows differ."""
    return [sha256_text(canonical_json(_plain(row))) for row in rows]


def row_differences(locked: list[str], found: list[str], shown: int = 5) -> str:
    """Which rows differ, by their hashes: rows that are not among the locked
    ones (with their positions), locked rows that are missing, or the same
    rows in another order."""
    locked_set, found_set = set(locked), set(found)
    new = [i for i, h in enumerate(found, start=1) if h not in locked_set]
    gone = [i for i, h in enumerate(locked, start=1) if h not in found_set]

    def where(positions: list[int]) -> str:
        head = ", ".join(str(i) for i in positions[:shown])
        return head + (", ..." if len(positions) > shown else "")

    parts = []
    if new:
        parts.append(f"{_rows(len(new))} not in the lock ({_items(new)} {where(new)})")
    if gone:
        parts.append(
            f"{_rows(len(gone), 'locked row')} missing ({_items(gone)} "
            f"{where(gone)} of the lock)"
        )
    if not parts:
        if sorted(locked) == sorted(found):
            return "the same rows in another order"
        return "the same rows, repeated another number of times"
    return "; ".join(parts)


def rows_asked_match(
    rows: list[dict[str, Any]], locked: list[str], used: int | None
) -> tuple[bool, str]:
    """Whether the rows a run asks (the first `used`, or all) are the locked
    rows at the same positions, and which rows differ in the file."""
    found = row_sha256s(rows)
    count = len(found) if not used else min(used, len(found))
    same = count <= len(locked) and found[:count] == locked[:count]
    return same, row_differences(locked, found)


def read_row_hashes(path: Path) -> list[str]:
    return path.read_text().split()


def _rows(count: int, noun: str = "row") -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _items(positions: list[int]) -> str:
    return "item" if len(positions) == 1 else "items"


def _plain(value: Any) -> Any:
    """A value as JSON has it: tuples as lists, other types (dates,
    decimals) as text."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)


def write_jsonl(rows: list[dict[str, Any]], out: Path) -> None:
    """Rows as a JSON Lines file, characters as they are."""
    with open(out, "w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(_plain(row), ensure_ascii=False) + "\n")
