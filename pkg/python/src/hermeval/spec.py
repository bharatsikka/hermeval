# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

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
REQUIRED_TABLES = ("engine", "model", "dataset", "prompt", "settings")

# Tables that do not take part in the spec hash: `run` only labels a run, and
# `local` says where things are on this machine (paths, the endpoint's port).
UNHASHED_TABLES = ("run", "local")


def load_spec(path: str | Path) -> dict[str, Any]:
    """Read a spec file and check that it has the required tables."""
    with open(path, "rb") as file:
        spec = tomllib.load(file)
    missing = [table for table in REQUIRED_TABLES if table not in spec]
    if missing:
        raise ValueError(f"{path}: missing tables: {', '.join(missing)}")
    return spec


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    raise TypeError(f"cannot write {type(value).__name__} to a spec")


def dump_spec(spec: dict[str, Any]) -> str:
    """A spec as TOML text: tables of plain values, in the order given."""
    blocks = []
    for table, values in spec.items():
        lines = [f"[{table}]"]
        lines += [f"{key} = {_toml_value(value)}" for key, value in values.items()]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def save_spec(spec: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(dump_spec(spec), encoding="utf-8")


def canonical_json(value: Any) -> str:
    """JSON with sorted keys and no spacing: one text per value."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_path(path: str | Path) -> str:
    """SHA-256 of a file, or of a directory of files.

    Engines such as vLLM load a model from a directory (safetensors files,
    tokenizer, configuration). Its hash is over every file's path and hash,
    sorted, so it does not depend on the order the files are listed in.
    """
    path = Path(path)
    if not path.is_dir():
        return sha256_file(path)
    files = sorted(p for p in path.rglob("*") if p.is_file())
    lines = [f"{p.relative_to(path).as_posix()}\t{sha256_file(p)}" for p in files]
    return sha256_text("\n".join(lines))


def spec_hash(spec: dict[str, Any]) -> str:
    """SHA-256 of the spec's canonical JSON form.

    Key order and file formatting do not change the hash; any declared value
    does. The `run` and `local` tables are left out.
    """
    declared = {k: v for k, v in spec.items() if k not in UNHASHED_TABLES}
    return sha256_text(canonical_json(declared))


def unpinned(spec: dict[str, Any]) -> list[str]:
    """What the spec leaves without a content hash: `model`, `dataset`.

    A model is pinned by `sha256` (the file's hash) or `weights_sha256` (the
    order-independent hash of a GGUF file's contents; see gguf.py).
    """
    missing = []
    model = spec.get("model", {})
    if not (model.get("sha256") or model.get("weights_sha256")):
        missing.append("model.sha256 or model.weights_sha256")
    if not spec.get("dataset", {}).get("sha256"):
        missing.append("dataset.sha256")
    return missing
