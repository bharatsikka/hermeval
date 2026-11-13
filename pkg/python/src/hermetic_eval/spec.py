"""Run specifications: load one, hash it, and list what it leaves unpinned.

A spec is a TOML file that declares every input of an evaluation run. Two
runs with the same spec hash have the same declared inputs, so their results
are comparable and a stored result can be reused.
"""

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

# Tables every spec must have.
REQUIRED_TABLES = ("engine", "model", "dataset", "settings")

# Content hashes that must be filled in before a run counts as hermetic.
HASH_FIELDS = (("model", "sha256"), ("dataset", "sha256"))


def load_spec(path: str | Path) -> dict[str, Any]:
    """Read a spec file and check that it has the required tables."""
    with open(path, "rb") as file:
        spec = tomllib.load(file)
    missing = [table for table in REQUIRED_TABLES if table not in spec]
    if missing:
        raise ValueError(f"{path}: missing tables: {', '.join(missing)}")
    return spec


def spec_hash(spec: dict[str, Any]) -> str:
    """SHA-256 of the spec's canonical JSON form.

    Key order and file formatting do not change the hash; any value does.
    The `run` table (name, notes) only labels a run, so it is left out.
    """
    declared = {key: value for key, value in spec.items() if key != "run"}
    canonical = json.dumps(
        declared, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def unpinned(spec: dict[str, Any]) -> list[str]:
    """Names of the content hashes the spec leaves empty, e.g. `model.sha256`."""
    return [
        f"{table}.{field}"
        for table, field in HASH_FIELDS
        if not spec.get(table, {}).get(field)
    ]
