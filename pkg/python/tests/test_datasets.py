# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Datasets the user brings: local formats, pinning their content, and the
mismatch policy (blocked, or run marked not comparable; never only warned)."""

import json

import pytest

from conftest import DATASET
from hermeval import datasets, metrics, preflight, report, run
from hermeval.spec import sha256_file


def named(checks, name):
    return [c for c in checks if c.name == name]


def test_the_content_hash_ignores_format_and_escaping(tmp_path):
    rows = [{"question": "Café?", "answer": "#### 1"}, {"question": "2", "answer": "3"}]
    plain = tmp_path / "a.jsonl"
    plain.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    escaped = tmp_path / "b.jsonl"
    escaped.write_text("".join(json.dumps(r) + "\n" for r in rows))
    whole = tmp_path / "c.json"
    whole.write_text(json.dumps({"data": rows}))
    table = tmp_path / "d.csv"
    table.write_text("question,answer\nCafé?,#### 1\n2,3\n")
    assert sha256_file(plain) != sha256_file(escaped)
    hashes = {
        datasets.content_sha256(datasets.read_rows(p))
        for p in (plain, escaped, whole, table)
    }
    assert len(hashes) == 1
    with pytest.raises(ValueError, match="not one of"):
        datasets.format_of(plain, "xml")


def _spec(write_spec, tmp_path, **pins):
    path = write_spec()
    text = path.read_text()
    extra = "".join(f'{k} = "{v}"\n' for k, v in pins.items())
    return path, path.write_text(text.replace("[dataset]\n", f"[dataset]\n{extra}", 1))


def test_the_same_rows_in_another_file_are_accepted(engine, write_spec, tmp_path):
    path = write_spec(dataset_sha256="0" * 64)
    content = datasets.content_sha256(datasets.read_rows(tmp_path / "data.jsonl"))
    path.write_text(
        path.read_text().replace(
            'name = "sums"', f'name = "sums"\ncontent_sha256 = "{content}"', 1
        )
    )
    (found,) = named(preflight.preflight(path), "dataset")
    assert found.status == "ok" and "another copy" in found.message


def test_other_rows_block_unless_allowed_and_then_are_not_comparable(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "5"
    path = write_spec()
    path.write_text(
        path.read_text().replace(
            'name = "sums"', f'name = "sums"\ncontent_sha256 = "{"1" * 64}"', 1
        )
    )
    checks = preflight.preflight(path)
    (found,) = named(checks, "dataset")
    assert found.status == "blocked" and "--allow-mismatch" in found.fix
    with pytest.raises(ValueError):
        run(path, tmp_path / "r")
    allowed = preflight.preflight(path, allow_mismatch=True)
    assert not preflight.blocked(allowed)
    assert named(allowed, "comparability")[0].status == "warning"
    directory = run(path, tmp_path / "r", allow_mismatch=True)
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["comparable"] is False and manifest["level"] == "declared"
    assert metrics.measure(metrics.load(directory))["comparable"] is False
    assert any("not comparable" in w for w in report.analyse([directory])["warnings"])


def test_check_offers_both_pins(engine, write_spec):
    (found,) = named(preflight.preflight(write_spec()), "dataset")
    keys = {key for _, key, _ in found.apply}
    assert keys == {"sha256", "content_sha256"}


def test_a_run_reads_a_json_dataset(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    (tmp_path / "data.json").write_text(json.dumps(DATASET))
    path = write_spec()
    path.write_text(path.read_text().replace('"data.jsonl"', '"data.json"'))
    directory = run(path, tmp_path / "r")
    assert len(metrics.load(directory)["passes"][0]["records"]) == len(DATASET)
