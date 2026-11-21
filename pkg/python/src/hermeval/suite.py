# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Lock files: the datasets an evaluation needs, pinned by their content,
fetched on one machine and verified on another, offline included.

A lock file (TOML) lists each dataset: where it comes from (repository,
commit, configuration, split, and each source file with its size and the
Hub's sha256 of it), what it must contain (its row count and content hash,
`hermeval.datasets.content_sha256`), its licence and what the licence asks
of a user, and the name of the JSON Lines file `suite fetch` writes.

- `hermeval suite lock` adds a dataset to a lock file (it fetches it once to
  hash it).
- `hermeval suite fetch LOCK --out DIR` downloads every dataset at its
  pinned commit, checks the source files' sizes and hashes, converts them to
  JSON Lines and checks the content hash. Run it on a machine with a
  network; nothing needs pyarrow afterwards.
- `hermeval suite verify LOCK --data DIR` checks, with no network, that DIR
  holds each dataset's pinned content. DIR may be what `suite fetch` wrote
  (a flat folder), a copy of the Hub's repository layout, or a Hugging Face
  cache.

Comparability is decided by the content: the same rows in another file are
accepted, with a note; other rows are refused, unless `--allow-mismatch`,
which reports them as not comparable. Never only a warning.
"""

import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hermeval import datasets

# ---- offline


def offline() -> bool:
    """Whether hermeval may use the network for anything but the engine
    (`--offline`, or HERMEVAL_OFFLINE=1)."""
    return os.environ.get("HERMEVAL_OFFLINE", "") not in ("", "0")


def refuse_network(what: str) -> None:
    if offline():
        raise ValueError(
            f"{what} needs the network, and hermeval is offline (--offline or "
            "HERMEVAL_OFFLINE): fetch on a machine with a network, then copy the "
            "files here (hermeval suite fetch, then suite verify)"
        )


# ---- the lock file


@dataclass
class Source:
    path: str
    size: int | None = None
    sha256: str | None = None


@dataclass
class Entry:
    name: str
    repository: str
    revision: str
    split: str
    file: str
    content_sha256: str
    rows: int
    config: str | None = None
    licence: str | None = None
    obligations: str | None = None
    sources: list[Source] = field(default_factory=list)


def read_lock(path: str | Path) -> tuple[dict[str, Any], list[Entry]]:
    data = tomllib.loads(Path(path).read_text())
    entries = []
    for item in data.get("dataset", []):
        sources = [Source(**s) for s in item.pop("sources", [])]
        entries.append(Entry(**item, sources=sources))
    return data.get("suite", {}), entries


def _toml(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_lock(path: str | Path, suite: dict[str, Any], entries: list[Entry]) -> None:
    """The lock file, written in a fixed order so that it diffs well."""
    lines = [
        "# hermeval lock file: the datasets an evaluation needs, pinned by",
        "# their content. `hermeval suite fetch` downloads them;",
        "# `hermeval suite verify` checks them, offline included.",
        "[suite]",
    ]
    lines += [f"{k} = {_toml(v)}" for k, v in suite.items()]
    for entry in entries:
        lines += ["", "[[dataset]]"]
        for key in ("name", "repository", "revision", "config", "split", "licence",
                    "obligations", "rows", "content_sha256", "file"):  # fmt: skip
            value = getattr(entry, key)
            if value is not None:
                lines.append(f"{key} = {_toml(value)}")
        for source in entry.sources:
            lines.append("[[dataset.sources]]")
            lines.append(f"path = {_toml(source.path)}")
            if source.size is not None:
                lines.append(f"size = {source.size}")
            if source.sha256:
                lines.append(f"sha256 = {_toml(source.sha256)}")
    Path(path).write_text("\n".join(lines) + "\n")


def flat_name(repository: str, config: str | None, split: str) -> str:
    """The JSON Lines file `suite fetch` writes for a dataset."""
    parts = [repository.replace("/", "--")] + ([config] if config else []) + [split]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", "-".join(parts)) + ".jsonl"


# ---- fetching


def _sources(repository: str, revision: str, split: str, config: str | None):
    """The split's files at the commit, with their sizes and the Hub's
    sha256 (its LFS object id), through `harness.fetch_dataset`'s rules."""
    from hermeval import harness

    refuse_network(f"fetching {repository}")
    found = harness.fetch_dataset_files(repository, revision, split, config)
    return [
        Source(
            path=e["path"], size=e.get("size"), sha256=(e.get("lfs") or {}).get("oid")
        )
        for e in found
    ]


def _download(repository: str, revision: str, source: Source) -> bytes:
    from hermeval import harness

    refuse_network(f"downloading {repository}")
    data = harness._get(
        f"{harness._HUB}/datasets/{repository}/resolve/{revision}/{source.path}"
    )
    if source.size is not None and len(data) != source.size:
        raise ValueError(
            f"{source.path}: {len(data)} bytes, the lock says {source.size}"
        )
    if source.sha256:
        import hashlib

        found = hashlib.sha256(data).hexdigest()
        if found != source.sha256:
            raise ValueError(
                f"{source.path}: sha256 {found}, the lock says {source.sha256}"
            )
    return data


def _rows_of(path: str, data: bytes) -> list[dict]:
    from hermeval import harness

    if path.endswith(".parquet"):
        return harness._parquet_rows(data)
    if path.endswith(".jsonl"):
        return [json.loads(line) for line in data.decode().splitlines() if line.strip()]
    loaded = json.loads(data)
    return loaded if isinstance(loaded, list) else loaded.get("data", [])


def lock_entry(
    name: str,
    repository: str,
    revision: str,
    split: str,
    config: str | None = None,
    licence: str | None = None,
    obligations: str | None = None,
) -> Entry:
    """A lock-file entry for a dataset: fetched once, to hash it."""
    sources = _sources(repository, revision, split, config)
    rows: list[dict] = []
    for source in sources:
        rows += _rows_of(source.path, _download(repository, revision, source))
    return Entry(
        name=name,
        repository=repository,
        revision=revision,
        split=split,
        config=config,
        licence=licence,
        obligations=obligations,
        rows=len(rows),
        content_sha256=datasets.content_sha256(rows),
        file=flat_name(repository, config, split),
        sources=sources,
    )


def fetch(lock: str | Path, out: str | Path) -> list[str]:
    """Every dataset of the lock file into `out`, as JSON Lines, each checked
    against its sources' hashes and its content hash. Returns what it did."""
    _, entries = read_lock(lock)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    done = []
    for entry in entries:
        target = out / entry.file
        if target.exists() and _content(target) == entry.content_sha256:
            done.append(f"{entry.name}: already here ({target.name})")
            continue
        rows: list[dict] = []
        for source in entry.sources:
            rows += _rows_of(
                source.path, _download(entry.repository, entry.revision, source)
            )
        content = datasets.content_sha256(rows)
        if content != entry.content_sha256 or len(rows) != entry.rows:
            raise ValueError(
                f"{entry.name}: the downloaded rows ({len(rows)}, {content}) are not "
                f"the locked ones ({entry.rows}, {entry.content_sha256})"
            )
        datasets.write_jsonl(rows, target)
        done.append(f"{entry.name}: {len(rows)} rows to {target.name}")
    return done


# ---- verifying


def _content(path: Path) -> str | None:
    try:
        return datasets.content_sha256(datasets.read_rows(path))
    except (OSError, ValueError):
        return None


def locate(entry: Entry, data: Path) -> list[Path]:
    """Where the dataset is in `data`: the flat file `suite fetch` wrote; or
    its source files, in a copy of the repository (`data/<repository>/...`
    or `data/<path>`), or in a Hugging Face cache
    (`[hub/]datasets--<org>--<name>/snapshots/<commit>/...`)."""
    flat = data / entry.file
    if flat.is_file():
        return [flat]
    cache_name = "datasets--" + entry.repository.replace("/", "--")
    roots = [
        data / entry.repository,
        data,
        data / cache_name / "snapshots" / entry.revision,
        data / "hub" / cache_name / "snapshots" / entry.revision,
    ]
    for root in roots:
        paths = [root / s.path for s in entry.sources]
        if paths and all(p.is_file() for p in paths):
            return paths
    return []


@dataclass
class Verdict:
    name: str
    status: str  # ok, same-content, missing, mismatch
    message: str


def verify(
    lock: str | Path, data: str | Path, allow_mismatch: bool = False
) -> list[Verdict]:
    """Each dataset of the lock file in `data`, checked by its content, with
    no network. A dataset that is missing says the command that fetches
    it."""
    _, entries = read_lock(lock)
    data = Path(data)
    found = []
    for entry in entries:
        paths = locate(entry, data)
        if not paths:
            found.append(
                Verdict(
                    entry.name,
                    "missing",
                    f"not in {data}: fetch it with `hermeval suite fetch {lock} "
                    f"--out {data}` on a machine with a network",
                )
            )
            continue
        try:
            rows: list[dict] = []
            for path in paths:
                rows += datasets.read_rows(path)
        except (OSError, ValueError) as error:
            found.append(Verdict(entry.name, "mismatch", f"cannot be read: {error}"))
            continue
        content = datasets.content_sha256(rows)
        where = ", ".join(str(p.relative_to(data)) for p in paths)
        if content == entry.content_sha256:
            same_file = len(paths) == 1 and paths[0].name == entry.file
            found.append(
                Verdict(
                    entry.name,
                    "ok" if same_file else "same-content",
                    f"{len(rows)} rows, the locked content ({where})"
                    + ("" if same_file else "; other files, the same rows"),
                )
            )
        else:
            found.append(
                Verdict(
                    entry.name,
                    "not-comparable" if allow_mismatch else "mismatch",
                    f"{where}: {len(rows)} rows hash to {content}, the lock pins "
                    f"{entry.rows} rows, {entry.content_sha256}"
                    + (
                        "; allowed (--allow-mismatch): results on it are not comparable"
                        if allow_mismatch
                        else ""
                    ),
                )
            )
    return found


def failed(verdicts: list[Verdict]) -> bool:
    return any(v.status in ("missing", "mismatch") for v in verdicts)
