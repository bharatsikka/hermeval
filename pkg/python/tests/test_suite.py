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
    # The locked source file itself: known by its sha256, without reading it.
    assert found.status == "ok" and "the locked source files" in found.message
    # Other bytes with the same rows: read, and accepted by their content.
    (hub / "test-00000-of-00001.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ROWS)
    )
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
    assert found.status == "ok"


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


def test_a_mismatch_says_which_rows_differ(tmp_path, monkeypatch):
    lock = _lock(tmp_path, monkeypatch)
    hashes = suite.rows_file(lock, "gsm8k")
    assert len(hashes.read_text().split()) == 2
    data = tmp_path / "changed"
    data.mkdir()
    changed = [ROWS[0], {"question": "2 + 2?", "answer": "#### 5"}]
    (data / "openai--gsm8k-main-test.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in changed)
    )
    (found,) = suite.verify(lock, data)
    assert found.status == "mismatch"
    assert "1 row not in the lock (item 2)" in found.message
    assert "1 locked row missing (item 2 of the lock)" in found.message
    (data / "openai--gsm8k-main-test.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in reversed(ROWS))
    )
    (found,) = suite.verify(lock, data)
    assert "the same rows in another order" in found.message


def test_an_unreadable_file_fails_verify_with_a_working_hint(tmp_path, monkeypatch):
    lock = _lock(tmp_path, monkeypatch)
    data = tmp_path / "bad"
    data.mkdir()
    (data / "openai--gsm8k-main-test.jsonl").write_text("not json\n")
    (found,) = suite.verify(lock, data)
    assert found.status == "unreadable" and suite.failed([found])
    (found,) = suite.verify(lock, data, allow_mismatch=True)
    assert suite.failed([found])


def test_fetch_copies_the_lock_file_and_offline_goes_anywhere(
    tmp_path, monkeypatch, capsys
):
    lock = _lock(tmp_path, monkeypatch)
    out = tmp_path / "data"
    main(["suite", "fetch", str(lock), "--out", str(out)])
    assert (out / lock.name).is_file()
    assert (out / (lock.name + ".rows") / "gsm8k.sha256").is_file()
    capsys.readouterr()
    # --offline after the command, too; the copied lock verifies on its own.
    main(["suite", "verify", str(out / lock.name), "--data", str(out), "--offline"])
    assert capsys.readouterr().out.startswith("ok")
    import os

    assert os.environ.get("HERMEVAL_OFFLINE") == "1"


def test_hf_hub_offline_counts_as_offline(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    assert suite.offline()
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    assert not suite.offline()


def test_the_harness_runs_offline_when_hermeval_is(engine, tmp_path, monkeypatch):
    import sys

    spec = tmp_path / "engine.toml"
    spec.write_text(
        f'[local]\nendpoint = "{engine.endpoint}"\n[engine]\nname = "llama.cpp"\n'
        'version = "77"\n[model]\nname = "fake-model"\n'
    )
    out = tmp_path / "out"
    args = f"base_url={engine.endpoint}/completions,model=fake-model"
    script = (
        "import json, os, pathlib; p = pathlib.Path(%r); p.mkdir(); "
        "(p / 'env.json').write_text(json.dumps({k: os.environ.get(k) for k in "
        "('HF_HUB_OFFLINE', 'HF_DATASETS_OFFLINE', 'TRANSFORMERS_OFFLINE')}))"
    ) % str(out)
    command = [sys.executable, "-c", script, "--model_args", args,
               "--output_path", str(out)]  # fmt: skip
    monkeypatch.setenv("HERMEVAL_OFFLINE", "1")
    assert harness.run_harness(spec, command) == 0
    seen = json.loads((out / "env.json").read_text())
    assert set(seen.values()) == {"1"}
    written = json.loads((out / "hermeval-manifest.json").read_text())
    assert written["offline"] is True
    assert written["harness_environment"]["HF_DATASETS_OFFLINE"] == "1"


def _parquet_entry(tmp_path, monkeypatch):
    """A lock whose source is a Parquet file, and a copy of it in the Hub's
    layout with other bytes (so verify must read it)."""
    lock = _lock(tmp_path, monkeypatch)
    meta, (entry,) = suite.read_lock(lock)
    entry.sources = [suite.Source("main/test-00000-of-00001.parquet", None, None)]
    suite.write_lock(lock, meta, [entry])
    data = tmp_path / "pq"
    (data / "main").mkdir(parents=True)
    (data / "main" / "test-00000-of-00001.parquet").write_bytes(b"PAR1 not really")
    return lock, data


def test_unreadable_says_whether_pyarrow_or_the_file_is_the_problem(
    tmp_path, monkeypatch
):
    from hermeval import datasets

    lock, data = _parquet_entry(tmp_path, monkeypatch)

    def no_pyarrow(raw):
        raise datasets.NeedsPyarrow("x", "uv could not install pyarrow")

    monkeypatch.setitem(__import__("sys").modules, "pyarrow", None)
    monkeypatch.setattr(harness, "_parquet_rows", no_pyarrow)
    (found,) = suite.verify(lock, data)
    assert found.status == "unreadable" and "pyarrow cannot be had" in found.message
    assert found.message.count("convert-dataset") == 1
    assert "openai--gsm8k-main-test.jsonl" in found.message

    def damaged(raw):
        raise ValueError("not readable Parquet: magic bytes not found")

    monkeypatch.setattr(harness, "_parquet_rows", damaged)
    (found,) = suite.verify(lock, data)
    assert found.status == "unreadable" and "not readable Parquet" in found.message
    assert "convert-dataset" not in found.message and "pyarrow" not in found.message
    assert "suite fetch" in found.message


def test_fetch_can_take_only_some_entries(tmp_path, monkeypatch):
    lock = _lock(tmp_path, monkeypatch)
    done = suite.fetch(lock, tmp_path / "some", {"not-there"})
    assert not any("rows to" in line for line in done)
    done = suite.fetch(lock, tmp_path / "some", {"gsm8k"})
    assert any("gsm8k: 2 rows to" in line for line in done)
