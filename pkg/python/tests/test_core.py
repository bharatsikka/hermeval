# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The core suite: the harness's task files, on data pinned by a lock file.

The tests run the suite's real task files (GSM8K, ARC-Challenge, two MMLU
subjects) on a few rows each, against the fake engine, with a lock file
made for those rows."""

import json
import shutil

import pytest

from hermeval import core, datasets, suite
from hermeval.cli import main

GSM8K_TEST = [
    {"question": "2 + 3?", "answer": "2 + 3 = 5\n#### 5"},
    {"question": "4 + 1?", "answer": "#### 5"},
    {"question": "1 + 1?", "answer": "#### 2"},
]
GSM8K_TRAIN = [{"question": f"{i} + 0?", "answer": f"#### {i}"} for i in range(8)]
ARC = [
    {"id": "1", "question": "Capital of France?", "answerKey": "A",
     "choices": {"text": ["Paris", "Berlin"], "label": ["A", "B"]}},
    {"id": "2", "question": "Capital of Norway?", "answerKey": "B",
     "choices": {"text": ["Lima", "Oslo"], "label": ["A", "B"]}},
]  # fmt: skip


def mmlu(subject):
    return [
        {"question": f"{subject} question {i}?", "subject": subject,
         "choices": ["w", "x", "y", "z"], "answer": i % 4}
        for i in range(3)
    ]  # fmt: skip


SUBJECTS = ("anatomy", "astronomy")


@pytest.fixture
def small_suite(tmp_path, monkeypatch):
    """A copy of core-1.0's task files (two MMLU subjects), a few rows per
    split in a data folder, and a lock file for those rows."""
    real = core.DIRECTORY
    folder = tmp_path / "suite"
    (folder / "tasks" / "mmlu").mkdir(parents=True)
    for name in ("gsm8k.yaml", "arc_easy.yaml", "arc_challenge.yaml"):
        shutil.copy(real / "tasks" / name, folder / "tasks" / name)
    shutil.copy(
        real / "tasks" / "mmlu" / "_default_template_yaml",
        folder / "tasks" / "mmlu" / "_default_template_yaml",
    )
    for subject in SUBJECTS:
        shutil.copy(
            real / "tasks" / "mmlu" / f"mmlu_{subject}.yaml",
            folder / "tasks" / "mmlu" / f"mmlu_{subject}.yaml",
        )
    splits = {
        "gsm8k-test": ("openai/gsm8k", "main", "test", GSM8K_TEST),
        "gsm8k-train": ("openai/gsm8k", "main", "train", GSM8K_TRAIN),
        "arc_challenge-test": ("allenai/ai2_arc", "ARC-Challenge", "test", ARC),
    } | {f"mmlu_{s}-test": ("cais/mmlu", s, "test", mmlu(s)) for s in SUBJECTS}
    data = tmp_path / "data"
    data.mkdir()
    entries = []
    for name, (repository, config, split, rows) in splits.items():
        entry = suite.Entry(
            name=name,
            repository=repository,
            revision="a" * 40,
            split=split,
            config=config,
            file=suite.flat_name(repository, config, split),
            rows=len(rows),
            content_sha256=datasets.content_sha256(rows),
            licence="MIT",
            row_sha256=datasets.row_sha256s(rows),
        )
        entries.append(entry)
        datasets.write_jsonl(rows, data / entry.file)
    suite.write_lock(folder / "core.lock.toml", {"name": "core"}, entries)
    monkeypatch.setattr(core, "DIRECTORY", folder)
    return folder, data


def engine_spec(engine, tmp_path):
    path = tmp_path / "engine.toml"
    path.write_text(
        f'[local]\nendpoint = "{engine.endpoint}"\n'
        '[engine]\nname = "vllm"\nversion = "77"\n'
        '[model]\nname = "fake-model"\nformat = "none"\nsha256 = "aa"\n'
        "[settings]\ncontext_length = 4096\n"
    )
    return path


def test_the_shipped_suite_is_complete():
    """core-1.0 as shipped: 59 tasks, each with its task file and a locked
    split, licences recorded, and row hashes beside the lock."""
    found = core.tasks()
    assert len(found) == 59
    assert {t.benchmark for t in found} == set(core.BENCHMARKS)
    meta, entries = suite.read_lock(core.lock_path())
    by_name = {e.name: e for e in entries}
    assert meta["version"] == "1.0" and meta["harness_version"] == "0.4.13"
    for task in found:
        assert task.task_file.is_file(), task.task_file
        entry = by_name[task.data]
        assert entry.licence in ("MIT", "CC-BY-SA-4.0")
        assert entry.row_sha256 and len(entry.row_sha256) == entry.rows
        assert re_commit(entry.revision)
    assert by_name["gsm8k-test"].rows == 1319
    assert by_name["arc_challenge-test"].rows == 1172
    assert sum(by_name[t.data].rows for t in found if t.benchmark == "mmlu") == 14042
    assert (core.DIRECTORY / "tasks" / "LICENSE-lm-evaluation-harness").is_file()


def re_commit(text):
    import re

    return re.fullmatch(r"[0-9a-f]{40}", text)


def test_the_suite_runs_and_scores_each_benchmark(engine, small_suite, tmp_path):
    folder, data = small_suite
    engine.answer = lambda question, count: "#### 5"
    out = tmp_path / "out"
    main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data", str(data),
          "--out", str(out)])  # fmt: skip
    summary = json.loads((out / "summary.json").read_text())
    by_name = {b["benchmark"]: b for b in summary["benchmarks"]}
    assert set(by_name) == {"gsm8k", "arc_challenge", "mmlu"}
    assert by_name["gsm8k"]["items"] == 3 and by_name["gsm8k"]["score"] == 2 / 3
    assert by_name["mmlu"]["tasks"] == 2 and by_name["mmlu"]["items"] == 6
    assert all(b["comparable"] for b in summary["benchmarks"])
    gsm8k = (out / "specs" / "gsm8k.toml").read_text()
    assert 'content_sha256 = "' in gsm8k and "fewshot_sha256" in gsm8k
    assert 'stop = ["Question:", "</s>", "<|im_end|>"]' in gsm8k
    assert "max_tokens = 256" in gsm8k
    assert (out / "summary.md").read_text().count("| yes |") == 3
    assert list((out / "eee").rglob("*.json"))
    # Five examples before each GSM8K question, as the harness asks.
    gsm8k_requests = [r for r in engine.requests if "2 + 3?" in json.dumps(r)]
    assert gsm8k_requests[0]["prompt"].count("Question:") == 6


def test_missing_data_names_the_fetch_command(engine, small_suite, tmp_path):
    folder, data = small_suite
    (data / suite.flat_name("allenai/ai2_arc", "ARC-Challenge", "test")).unlink()
    with pytest.raises(SystemExit, match="hermeval suite fetch core --out"):
        main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data",
              str(data), "--out", str(tmp_path / "out")])  # fmt: skip
    # Only the benchmarks asked for need their data.
    engine.answer = lambda question, count: "#### 5"
    main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data", str(data),
          "--out", str(tmp_path / "out"), "--only", "gsm8k"])  # fmt: skip


def test_other_rows_are_refused_or_not_comparable(engine, small_suite, tmp_path):
    folder, data = small_suite
    target = data / suite.flat_name("openai/gsm8k", "main", "test")
    changed = GSM8K_TEST[:2] + [{"question": "9 + 9?", "answer": "#### 18"}]
    datasets.write_jsonl(changed, target)
    engine.answer = lambda question, count: "#### 5"
    arguments = ["suite", "core", str(engine_spec(engine, tmp_path)), "--data",
                 str(data), "--out", str(tmp_path / "out"), "--only", "gsm8k"]  # fmt: skip
    with pytest.raises(SystemExit, match="allow-mismatch"):
        main(arguments)
    main(arguments + ["--allow-mismatch"])
    summary = json.loads((tmp_path / "out" / "summary.json").read_text())
    (gsm8k,) = summary["benchmarks"]
    assert gsm8k["comparable"] is False
    assert any(
        "1 row not in the lock (item 3)" in r for r in gsm8k["not_comparable_because"]
    )


def test_a_partial_run_on_the_locked_rows_is_comparable(engine, small_suite, tmp_path):
    folder, data = small_suite
    target = data / suite.flat_name("openai/gsm8k", "main", "test")
    changed = GSM8K_TEST[:2] + [{"question": "9 + 9?", "answer": "#### 18"}]
    datasets.write_jsonl(changed, target)
    engine.answer = lambda question, count: "#### 5"
    out = tmp_path / "out"
    # The first two questions are the locked rows: comparable on them.
    main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data", str(data),
          "--out", str(out), "--only", "gsm8k", "--limit", "2",
          "--allow-mismatch"])  # fmt: skip
    summary = json.loads((out / "summary.json").read_text())
    (gsm8k,) = summary["benchmarks"]
    assert gsm8k["comparable"] is True and gsm8k["items"] == 2
    (manifest,) = [
        json.loads(p.read_text()) for p in (out / "results").glob("*/manifest.json")
    ]
    assert manifest["dataset"]["rows_verified"]["rows"] == 2


def test_fetch_and_verify_accept_core_as_the_lock(small_suite, capsys):
    folder, data = small_suite
    main(["suite", "verify", "core", "--data", str(data)])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 5 and all(line.startswith("ok") for line in lines)


def test_unknown_benchmarks_are_refused():
    with pytest.raises(ValueError, match="hellaswag"):
        core.chosen(["hellaswag"])


def test_an_engine_that_cannot_run_a_benchmark_stops_before_any_run(
    engine, small_suite, tmp_path
):
    folder, data = small_suite
    spec = engine_spec(engine, tmp_path)
    spec.write_text(spec.read_text().replace('name = "vllm"', 'name = "llama.cpp"'))
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="nothing was run") as stopped:
        main(["suite", "core", str(spec), "--data", str(data), "--out", str(out)])
    assert "arc_challenge" in str(stopped.value) and "mmlu" in str(stopped.value)
    assert not (out / "results").exists()
