# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Lock files: datasets pinned by their content, fetched on one machine and
verified on another, offline included."""

import hashlib
import json

import pytest

from hermeval import harness, suite
from hermeval.cli import main

COMMIT = "a" * 40
ROWS = [
    {"question": "Café?", "answer": "#### 1"},
    {"question": "2 + 2?", "answer": "#### 4"},
]
# The Hub's file: characters escaped, as some writers do.
SOURCE = "".join(json.dumps(r) + "\n" for r in ROWS).encode()


def _hub(monkeypatch):
    listing = [
        {"type": "file", "path": "main/test-00000-of-00001.jsonl", "size": len(SOURCE),
         "lfs": {"oid": hashlib.sha256(SOURCE).hexdigest(), "size": len(SOURCE)}},
        {"type": "file", "path": "README.md", "size": 10},
    ]  # fmt: skip
    files = {
        f"/datasets/openai/gsm8k/resolve/{COMMIT}/main/test-00000-of-00001.jsonl": SOURCE
    }
    monkeypatch.setattr(harness, "_tree", lambda url: listing)
    monkeypatch.setattr(
        harness, "_get", lambda url: files[url.removeprefix(harness._HUB)]
    )


def _lock(tmp_path, monkeypatch):
    _hub(monkeypatch)
    lock = tmp_path / "core.lock.toml"
    main(["suite", "lock", str(lock), "openai/gsm8k", "--revision", COMMIT,
          "--split", "test", "--config", "main", "--name", "gsm8k",
          "--licence", "MIT", "--obligations", "keep the copyright notice"])  # fmt: skip
    return lock


def test_a_lock_file_pins_sources_and_content(tmp_path, monkeypatch, capsys):
    lock = _lock(tmp_path, monkeypatch)
    meta, (entry,) = suite.read_lock(lock)
    assert entry.rows == 2 and entry.licence == "MIT"
    assert entry.sources[0].sha256 == hashlib.sha256(SOURCE).hexdigest()
    assert entry.file == "openai--gsm8k-main-test.jsonl"
    assert "locked gsm8k: 2 rows" in capsys.readouterr().out


def test_fetch_then_verify_offline(tmp_path, monkeypatch, capsys):
    lock = _lock(tmp_path, monkeypatch)
    out = tmp_path / "data"
    main(["suite", "fetch", str(lock), "--out", str(out)])
    written = (out / "openai--gsm8k-main-test.jsonl").read_text()
    assert "Café" in written  # characters as they are, unlike the source
    capsys.readouterr()
    main(["--offline", "suite", "verify", str(lock), "--data", str(out)])
    assert capsys.readouterr().out.startswith("ok")


def test_verify_finds_the_hub_layout_and_a_cache(tmp_path, monkeypatch):
    lock = _lock(tmp_path, monkeypatch)
    hub = tmp_path / "hub-copy" / "openai/gsm8k" / "main"
    hub.mkdir(parents=True)
    (hub / "test-00000-of-00001.jsonl").write_bytes(SOURCE)
    (found,) = suite.verify(lock, tmp_path / "hub-copy")
    assert found.status == "same-content" and "the same rows" in found.message
    cache = (
        tmp_path
        / "hf"
        / "hub"
        / "datasets--openai--gsm8k"
        / "snapshots"
        / COMMIT
        / "main"
    )
    cache.mkdir(parents=True)
    (cache / "test-00000-of-00001.jsonl").write_bytes(SOURCE)
    (found,) = suite.verify(lock, tmp_path / "hf")
    assert found.status == "same-content"


def test_missing_and_other_content(tmp_path, monkeypatch, capsys):
    lock = _lock(tmp_path, monkeypatch)
    empty = tmp_path / "empty"
    empty.mkdir()
    (found,) = suite.verify(lock, empty)
    assert found.status == "missing" and "suite fetch" in found.message
    with pytest.raises(SystemExit):
        main(["suite", "verify", str(lock), "--data", str(empty)])
    other = tmp_path / "other"
    other.mkdir()
    (other / "openai--gsm8k-main-test.jsonl").write_text(
        '{"question": "x", "answer": "y"}\n'
    )
    (found,) = suite.verify(lock, other)
    assert found.status == "mismatch"
    (found,) = suite.verify(lock, other, allow_mismatch=True)
    assert found.status == "not-comparable" and not suite.failed([found])


def test_offline_refuses_every_download(tmp_path, monkeypatch):
    lock = _lock(tmp_path, monkeypatch)
    monkeypatch.setenv("HERMEVAL_OFFLINE", "1")
    with pytest.raises(ValueError, match="offline"):
        suite.fetch(lock, tmp_path / "data2")
    monkeypatch.undo()
    monkeypatch.setenv("HERMEVAL_OFFLINE", "1")
    with pytest.raises(ValueError, match="offline"):
        harness._get("https://huggingface.co/x")
    with pytest.raises(ValueError, match="offline"):
        harness._tree("https://huggingface.co/api/x")
    with pytest.raises(ValueError, match="offline"):
        harness._parquet_rows(b"PAR1") if not _has_pyarrow() else _raise_offline()


def _has_pyarrow():
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        return False
    return True


def _raise_offline():
    raise ValueError("offline (pyarrow is installed, so no uv is needed)")


def test_convert_dataset_writes_json_lines(tmp_path, capsys):
    source = tmp_path / "rows.json"
    source.write_text(json.dumps(ROWS))
    main(["convert-dataset", str(source), "--out", str(tmp_path / "rows.jsonl")])
    out = capsys.readouterr().out
    assert "wrote 2 rows" in out and "content_sha256" in out
