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
    """Whether hermeval is offline: it uses no network but the engine's
    (`--offline`, HERMEVAL_OFFLINE=1, or Hugging Face's HF_HUB_OFFLINE=1)."""
    return any(
        os.environ.get(name, "").lower() not in ("", "0", "false", "no")
        for name in ("HERMEVAL_OFFLINE", "HF_HUB_OFFLINE")
    )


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
    # Each row's hash, kept beside the lock file (`<lock>.rows/<name>.sha256`)
    # rather than in it; None when there is none.
    row_sha256: list[str] | None = None


def rows_file(lock: str | Path, name: str) -> Path:
    """Where a dataset's row hashes are kept, beside the lock file."""
    lock = Path(lock)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", name)
    return lock.with_name(lock.name + ".rows") / f"{safe}.sha256"


def read_lock(path: str | Path) -> tuple[dict[str, Any], list[Entry]]:
    data = tomllib.loads(Path(path).read_text())
    entries = []
    for item in data.get("dataset", []):
        sources = [Source(**s) for s in item.pop("sources", [])]
        entry = Entry(**item, sources=sources)
        hashes = rows_file(path, entry.name)
        if hashes.is_file():
            entry.row_sha256 = hashes.read_text().split()
        entries.append(entry)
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
    for entry in entries:
        if entry.row_sha256 is not None:
            hashes = rows_file(path, entry.name)
            hashes.parent.mkdir(parents=True, exist_ok=True)
            hashes.write_text("\n".join(entry.row_sha256) + "\n")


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
        return [json.loads(line) for line in data.decode().split("\n") if line.strip()]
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
        row_sha256=datasets.row_sha256s(rows),
    )


def fetch(
    lock: str | Path, out: str | Path, names: set[str] | None = None
) -> list[str]:
    """Every dataset of the lock file (or those `names` names) into `out`,
    as JSON Lines, each checked against its sources' hashes and its content
    hash. Returns what it did."""
    _, entries = read_lock(lock)
    if names is not None:
        entries = [e for e in entries if e.name in names]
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
    # The lock file goes with the data, so the folder verifies on its own.
    import shutil

    lock = Path(lock)
    copy = out / lock.name
    if copy.resolve() != lock.resolve():
        shutil.copyfile(lock, copy)
        rows_dir = lock.with_name(lock.name + ".rows")
        if rows_dir.is_dir():
            shutil.copytree(rows_dir, out / rows_dir.name, dirs_exist_ok=True)
        done.append(f"the lock file, copied to {copy}")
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
    status: str  # ok, same-content, not-comparable, missing, mismatch, unreadable
    message: str


def _sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _same_sources(entry: Entry, paths: list[Path]) -> bool:
    """Whether `paths` are the locked source files, byte for byte (the Hub's
    sha256 of each): then the rows are the locked ones, with no need to read
    them (nor pyarrow for Parquet)."""
    if len(paths) != len(entry.sources) or not entry.sources:
        return False
    for path, source in zip(paths, entry.sources, strict=True):
        if not source.sha256 or path.name != Path(source.path).name:
            return False
        if source.size is not None and path.stat().st_size != source.size:
            return False
        if _sha256_file(path) != source.sha256:
            return False
    return True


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
        where = ", ".join(str(p.relative_to(data)) for p in paths)
        if _same_sources(entry, paths):
            found.append(
                Verdict(
                    entry.name,
                    "ok",
                    f"{entry.rows} rows, the locked source files ({where})",
                )
            )
            continue
        try:
            rows: list[dict] = []
            for path in paths:
                rows += datasets.read_rows(path)
        except datasets.NeedsPyarrow as error:
            # One command, into the folder: the flat file verify looks for.
            hint = (
                f"convert it on a machine with pyarrow or a network: `hermeval "
                f"convert-dataset {paths[0]} --out {data / entry.file}`"
                if len(paths) == 1
                else f"write the flat file with `hermeval suite fetch {lock} "
                f"--out {data}` on a machine with a network"
            )
            found.append(
                Verdict(
                    entry.name,
                    "unreadable",
                    f"{where}: Parquet, and pyarrow cannot be had ({error.reason}); "
                    + hint,
                )
            )
            continue
        except (OSError, ValueError) as error:
            # The file itself is damaged or not in its format.
            found.append(
                Verdict(
                    entry.name,
                    "unreadable",
                    f"{error}; fetch it again (`hermeval suite fetch {lock} --out "
                    f"{data}` on a machine with a network)",
                )
            )
            continue
        content = datasets.content_sha256(rows)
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
            continue
        which = (
            "; "
            + datasets.row_differences(entry.row_sha256, datasets.row_sha256s(rows))
            if entry.row_sha256 is not None
            else ""
        )
        found.append(
            Verdict(
                entry.name,
                "not-comparable" if allow_mismatch else "mismatch",
                f"{where}: {len(rows)} rows hash to {content}, the lock pins "
                f"{entry.rows} rows, {entry.content_sha256}{which}"
                + (
                    "; allowed (--allow-mismatch): results on it are not comparable"
                    if allow_mismatch
                    else ""
                ),
            )
        )
    return found


def failed(verdicts: list[Verdict]) -> bool:
    return any(v.status in ("missing", "mismatch", "unreadable") for v in verdicts)
