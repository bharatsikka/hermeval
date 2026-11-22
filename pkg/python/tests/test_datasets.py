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


def test_a_stopped_run_does_not_resume_onto_other_rows(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    path = write_spec(repeats=2)  # the dataset is not pinned
    directory = run(path, tmp_path / "r")
    lines = (directory / "responses.jsonl").read_text().splitlines()
    (directory / "responses.jsonl").write_text("\n".join(lines[:3]) + "\n")
    (directory / "summary.json").unlink()
    # Other questions under the same file name: the same spec, the same folder.
    changed = [dict(DATASET[0], question="What is 3 + 3?")] + DATASET[1:]
    (tmp_path / "data.jsonl").write_text("".join(json.dumps(r) + "\n" for r in changed))
    with pytest.raises(ValueError, match="dataset content"):
        run(path, tmp_path / "r")
    assert run(path, tmp_path / "r", resume_anyway=True) == directory
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["comparable"] is False
    assert any("dataset content" in r for r in manifest["not_comparable_because"])
    # The first question's stored answers were to the old question: asked again.
    asked = [r for r in engine.requests if "3 + 3" in json.dumps(r)]
    assert len(asked) == 2


def test_rows_are_counted_as_read_not_as_lines(engine, write_spec, tmp_path):
    (tmp_path / "data.json").write_text(json.dumps(DATASET))  # one line
    path = write_spec()
    text = path.read_text().replace('"data.jsonl"', '"data.json"')
    path.write_text(text.replace("[dataset]\n", "[dataset]\nitems = 3\n", 1))
    (found,) = named(preflight.preflight(path), "dataset size")
    assert found.status == "ok" and "has 4 questions" in found.message
    table = tmp_path / "data.csv"
    table.write_text('question,answer\n"What is\n2 + 3?","#### 5"\nx,"#### 1"\n')
    path.write_text(path.read_text().replace('"data.json"', '"data.csv"'))
    (found,) = named(preflight.preflight(path), "dataset size")
    assert "has 2 questions" in found.message


def test_items_is_a_setting_not_an_observation():
    assert preflight.is_setting("dataset", "items")
    assert not preflight.is_setting("dataset", "sha256")


def test_check_with_allow_mismatch_does_not_block_on_the_prompt_pin(
    engine, write_spec, tmp_path
):
    path = write_spec()
    from hermeval.cli import main

    main(["pin", str(path)])
    changed = [dict(DATASET[0], question="What is 3 + 3?")] + DATASET[1:]
    (tmp_path / "data.jsonl").write_text("".join(json.dumps(r) + "\n" for r in changed))
    blocked = preflight.preflight(path)
    assert preflight.blocked(blocked)
    allowed = preflight.preflight(path, allow_mismatch=True)
    assert not preflight.blocked(allowed), [
        (c.name, c.message) for c in allowed if c.status == "blocked"
    ]
    with pytest.raises(SystemExit):
        main(["check", str(path)])
    main(["check", str(path), "--allow-mismatch"])


def test_a_report_marks_runs_on_other_data(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    path = write_spec()
    base = run(path, tmp_path / "a")
    path.write_text(
        path.read_text().replace(
            'name = "sums"', f'name = "sums"\ncontent_sha256 = "{"1" * 64}"', 1
        )
    )
    other = run(path, tmp_path / "b", allow_mismatch=True)
    text = report.table([base, other])
    assert "Comparable" in text and "no: other data than the pin" in text
    summary = json.loads((other / "summary.json").read_text())
    assert summary["comparable"] is False
    from hermeval.cli import _summary_line

    assert "not comparable" in _summary_line(summary)
    (compared,) = report.analyse([base, other])["comparisons"]
    assert compared["comparable"] is False


def test_the_preview_says_why_a_file_cannot_be_read(tmp_path):
    from hermeval.ui import _logic as L

    good = tmp_path / "a.jsonl"
    good.write_text('{"question": "x"}\n')
    assert L.read_preview(good) == ([{"question": "x"}], None)
    bad = tmp_path / "b.jsonl"
    bad.write_text('{"question": "x"}\nnot json\n')
    items, error = L.read_preview(bad)
    assert items == [{"question": "x"}] and "line 2 is not JSON" in error
    assert L.read_preview(tmp_path / "missing.jsonl") == ([], None)
    # The declared format wins over the extension.
    table = tmp_path / "c.txt"
    table.write_text("question,answer\nx,y\n")
    assert L.read_preview(table, 3, "csv")[0] == [{"question": "x", "answer": "y"}]


def test_run_with_allow_mismatch_goes_past_the_prompt_pin(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    path = write_spec()
    from hermeval.cli import main

    main(["pin", str(path)])
    assert "content_sha256" in path.read_text()
    changed = [dict(DATASET[0], question="What is 3 + 3?")] + DATASET[1:]
    (tmp_path / "data.jsonl").write_text("".join(json.dumps(r) + "\n" for r in changed))
    with pytest.raises(ValueError):
        run(path, tmp_path / "r")
    directory = run(path, tmp_path / "r", allow_mismatch=True)
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["comparable"] is False
    reasons = " ".join(manifest["not_comparable_because"])
    assert "rows hash to" in reasons
    if manifest["prompts"].get("pin_differs"):
        assert "rows differ from the pin" in reasons


def test_resuming_a_run_from_before_content_hashes(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    path = write_spec(repeats=2)
    directory = run(path, tmp_path / "r")
    lines = (directory / "responses.jsonl").read_text().splitlines()
    (directory / "responses.jsonl").write_text("\n".join(lines[:3]) + "\n")
    (directory / "summary.json").unlink()
    stored = json.loads((directory / "manifest.json").read_text())
    del stored["dataset"]["content_sha256_observed"]
    (directory / "manifest.json").write_text(json.dumps(stored))
    # The same file: no difference, and the run stays comparable.
    run(path, tmp_path / "r")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest.get("comparable", True) is True
    # Neither hash known: said, and not taken for other data.
    from hermeval import runner

    del stored["dataset"]["sha256_observed"]
    now = {"dataset": {"sha256_observed": "a", "content_sha256_observed": "b"}}
    (found,) = runner._dataset_difference(stored, now)
    assert found.startswith("dataset rows not recorded")


def test_p_is_adjusted_over_comparable_comparisons_only(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    base = run(write_spec("a"), tmp_path / "r")
    same = run(write_spec("b", engine_version="78"), tmp_path / "r")
    path = write_spec("c", engine_version="79")
    path.write_text(
        path.read_text().replace(
            'name = "sums"', f'name = "sums"\ncontent_sha256 = "{"1" * 64}"', 1
        )
    )
    other = run(path, tmp_path / "r", allow_mismatch=True)
    found = report.analyse([base, same, other])
    assert found["p_adjustment"]["comparisons"] == 1
    comparable, not_comparable = found["comparisons"]
    assert comparable["p_adjusted"] is not None
    assert not_comparable["p_adjusted"] is None
    assert "1 comparable comparison" in report.table([base, same, other])
