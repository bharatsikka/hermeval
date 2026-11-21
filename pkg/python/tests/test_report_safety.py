# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The report never prints silent wrong numbers: unfinished runs are
marked or refused, and extracted answers of different kinds are not
compared."""

import json

import pytest

from hermeval import run
from hermeval.report import analyse, table


def lines(directory):
    return (directory / "responses.jsonl").read_text().splitlines()


def test_a_run_with_missing_passes_is_marked_unfinished(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(repeats=2), tmp_path / "r")
    first_pass = [line for line in lines(directory) if json.loads(line)["repeat"] == 0]
    (directory / "responses.jsonl").write_text("\n".join(first_pass) + "\n")
    (directory / "summary.json").unlink()
    found = analyse([directory])
    (one,) = found["runs"]
    assert one["finished"] is False and one["expected_passes"] == 2
    assert "unfinished: 1 of 2 passes" in found["warnings"][0]
    assert table([directory]).startswith("Warning: ")


def test_a_run_stopped_in_its_first_pass_is_refused(engine, write_spec, tmp_path):
    directory = run(write_spec(), tmp_path / "r")
    (directory / "responses.jsonl").write_text("\n".join(lines(directory)[:3]) + "\n")
    with pytest.raises(ValueError, match="3 of 4 questions answered"):
        analyse([directory])


def test_answers_of_different_kinds_are_not_compared(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    numbers = run(write_spec("numbers"), tmp_path / "r")
    exact = write_spec("exact", engine_version="78")
    exact.write_text(exact.read_text() + '\n[scoring]\nmethod = "exact_match"\n')
    other = run(exact, tmp_path / "r")
    found = analyse([numbers, other])
    (compared,) = found["comparisons"]
    assert compared["disagreement"] is None
    assert "last_number and exact_match" in compared["disagreement_note"]
    assert compared["texts_differ"] == 0.0
    assert any("scores answers differently" in w for w in found["warnings"])
    assert "Extracted answers not compared" in table([numbers, other])


def test_a_run_without_extracted_answers_is_not_compared_by_them(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "5"
    first = run(write_spec("a"), tmp_path / "r")
    second = run(write_spec("b", engine_version="78"), tmp_path / "r")
    path = second / "responses.jsonl"
    old = [json.loads(line) for line in lines(second)]
    for record in old:
        record.pop("predicted")
    path.write_text("".join(json.dumps(r) + "\n" for r in old))
    (compared,) = analyse([first, second])["comparisons"]
    assert compared["disagreement"] is None
    assert "does not record" in compared["disagreement_note"]
    assert compared["texts_differ"] == 0.0


def test_another_dataset_file_is_pointed_out(engine, write_spec, tmp_path):
    first = run(write_spec("a"), tmp_path / "r")
    second = run(write_spec("b", engine_version="78"), tmp_path / "r")
    path = second / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["dataset"]["sha256_observed"] = "0" * 64
    path.write_text(json.dumps(manifest))
    # Another file with the same rows is the same data.
    assert any("the same rows" in w for w in analyse([first, second])["warnings"])
    manifest["dataset"]["content_sha256_observed"] = "1" * 64
    path.write_text(json.dumps(manifest))
    assert any(
        "another dataset file" in w for w in analyse([first, second])["warnings"]
    )
