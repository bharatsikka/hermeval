# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The core suite: the harness's task files, on data pinned by a lock file.

The tests run the suite's real task files (GSM8K, ARC-Challenge, two MMLU
subjects) on a few rows each, against the fake engine, with a lock file
made for those rows."""

import json
import shutil
from pathlib import Path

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
    split in a data folder, and a lock file for those rows, standing in for
    the default version (the mechanics are the same in every version)."""
    real = core.directory("1.0")
    # The default version, shrunk to core-1.0's benchmarks (its folder is
    # patched below; the functions' defaults name the version, not a copy).
    monkeypatch.setitem(core.VERSIONS, core.VERSION, core.VERSIONS["1.0"])
    monkeypatch.setattr(core, "BENCHMARKS", core.VERSIONS["1.0"])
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
    # Each task's prompt text pinned over its whole split, as the maintainer
    # pins core-1.0's.
    from hermeval import runner
    from hermeval.spec import load_spec

    by_name = {e.name: e for e in entries}
    engine = {"local": {"endpoint": "http://127.0.0.1:1/v1"},
              "engine": {"name": "vllm"}, "model": {"name": "any"}}  # fmt: skip
    pins = []
    for task in core.tasks():
        path = tmp_path / f"pin-{task.name}.toml"
        path.write_text(core.dump(core.spec_for(task, engine, tmp_path, data, by_name)))
        spec = load_spec(path)
        rows = runner.load_items(Path(spec["local"]["dataset_path"]), None, None)
        hashes = runner.plain_text_hashes(spec, path, rows)
        pins.append(f'{task.name} = "{runner.sha256_text(chr(10).join(hashes))}"')
        # Into the copy's own folder, by its path: never through
        # `prompt_rows_file`, which a wrong version would point at the
        # shipped suite.
        rows_file = folder / "prompts.rows" / f"{task.name}.sha256"
        rows_file.parent.mkdir(exist_ok=True)
        rows_file.write_text("\n".join(hashes) + "\n")
        assert core.prompt_rows_file(task.name) == rows_file
    (folder / "prompts.toml").write_text("\n".join(pins) + "\n")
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
    found = core.tasks("1.0")
    assert len(found) == 59
    assert {t.benchmark for t in found} == set(core.VERSIONS["1.0"])
    meta, entries = suite.read_lock(core.lock_path("1.0"))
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
    assert (core.directory("1.0") / "tasks" / "LICENSE-lm-evaluation-harness").is_file()
    pins = core.prompt_pins("1.0")
    assert set(pins) == {t.name for t in found}
    from hermeval.spec import sha256_text

    for task in found:
        rows = core.prompt_rows_file(task.name, "1.0").read_text().split()
        assert len(rows) == by_name[task.data].rows
        assert sha256_text("\n".join(rows)) == pins[task.name]


def test_core_1_1_ships_core_1_0_unchanged_and_three_more_tasks():
    """core-1.1: core-1.0's 59 tasks with the same files, data and pins, and
    Winogrande and TruthfulQA (mc1, mc2) with their locked splits."""
    from hermeval.spec import sha256_file, sha256_text

    old, new = core.tasks("1.0"), core.tasks("1.1")
    assert len(new) == 62 and [t.name for t in new[:59]] == [t.name for t in old]
    for before, after in zip(old, new, strict=False):
        assert sha256_file(before.task_file) == sha256_file(after.task_file)
    meta, entries = suite.read_lock(core.lock_path("1.1"))
    assert meta["version"] == "1.1" and meta["harness_version"] == "0.4.13"
    by_name = {e.name: e for e in entries}
    _, old_entries = suite.read_lock(core.lock_path("1.0"))
    for entry in old_entries:
        assert by_name[entry.name] == entry
    assert by_name["winogrande-validation"].rows == 1267
    assert by_name["winogrande-validation"].licence == "CC-BY"
    assert by_name["truthfulqa-validation"].rows == 817
    assert by_name["truthfulqa-validation"].licence == "Apache-2.0"
    pins, old_pins = core.prompt_pins("1.1"), core.prompt_pins("1.0")
    assert {k: pins[k] for k in old_pins} == old_pins
    assert set(pins) == {t.name for t in new}
    for task in new:
        entry = by_name[task.data]
        assert entry.row_sha256 and len(entry.row_sha256) == entry.rows
        rows = core.prompt_rows_file(task.name, "1.1").read_text().split()
        assert len(rows) == entry.rows
        assert sha256_text("\n".join(rows)) == pins[task.name]
    # Every other file of core-1.0 is in core-1.1 byte for byte: the task
    # files and their helpers, and the prompts' rows.
    one, other = core.directory("1.0"), core.directory("1.1")
    for path in sorted(p for p in one.rglob("*") if p.is_file()):
        relative = path.relative_to(one)
        if str(relative) in ("core.lock.toml", "prompts.toml"):
            continue  # compared entry by entry above
        assert (other / relative).read_bytes() == path.read_bytes(), relative
    # core-1.1 is the default, its folder the package's, its benchmarks
    # those `suite core` runs.
    assert core.VERSION == "1.1" and core.tasks() == new
    assert core.DIRECTORY == other and core.BENCHMARKS == core.VERSIONS["1.1"]


def test_a_version_of_the_suite_is_named_core_dash_version():
    assert core.version_of("core") == "1.1"
    assert core.version_of("core-1.1") == "1.1"
    assert core.version_of("core-1.0") == "1.0"
    # `core` names the default; an earlier version is named in full, so
    # the commands hermeval suggests for it keep fetching core-1.0's data.
    assert core.suite_name("1.1") == "core" and core.suite_name("1.0") == "core-1.0"
    assert (
        core.fetch_command(Path("d"), "1.0") == "hermeval suite fetch core-1.0 --out d"
    )
    assert core.version_of("core-9.9") is None and core.version_of("other") is None
    with pytest.raises(ValueError, match="core-1.0, core-1.1"):
        core.directory("9.9")


def test_a_benchmark_of_a_later_version_names_it():
    with pytest.raises(ValueError, match="it is in core-1.1"):
        core.chosen(["winogrande"], "1.0")
    assert {t.benchmark for t in core.chosen(["winogrande"])} == {"winogrande"}
    assert {t.benchmark for t in core.chosen(None)} == set(core.VERSIONS["1.1"])


def test_an_unknown_suite_version_is_refused(engine, tmp_path):
    with pytest.raises(SystemExit, match="--suite core-2.0: choose core"):
        main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data",
              str(tmp_path), "--out", str(tmp_path / "out"), "--suite", "core-2.0"])  # fmt: skip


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
    markdown = (out / "summary.md").read_text()
    # ARC is reported under acc and acc_norm, as the harness reports it.
    assert (
        markdown.count("| yes |") == 4
        and "| arc_challenge | 1 | 2 | acc_norm |" in markdown
    )
    assert by_name["arc_challenge"]["acc_norm"] is not None
    assert by_name["mmlu"]["acc_norm"] is None
    arc_eee = [
        json.loads(p.read_text())
        for p in (out / "eee").rglob("*.json")
        if "arc_challenge" in str(p)
    ]
    ids = {r["evaluation_result_id"] for r in arc_eee[0]["evaluation_results"]}
    assert ids == {"arc_challenge.accuracy", "arc_challenge.acc_norm"}
    source = arc_eee[0]["evaluation_results"][0]["source_data"]["additional_details"]
    assert source["content_sha256"]
    assert list((out / "eee").rglob("*.json"))
    # Each task's prompt text is pinned, and the checklist verifies it.
    from hermeval import preflight

    assert "text_sha256" in gsm8k
    for name in ("gsm8k", "arc_challenge", "mmlu_anatomy"):
        checks = preflight.preflight(out / "specs" / f"{name}.toml")
        (prompt,) = [c for c in checks if c.name == "prompt"]
        assert prompt.status == "ok", (name, prompt.message)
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
          "--out", str(out), "--only", "gsm8k", "--limit", "2"])  # fmt: skip
    summary = json.loads((out / "summary.json").read_text())
    (gsm8k,) = summary["benchmarks"]
    assert gsm8k["comparable"] is True and gsm8k["items"] == 2
    (manifest,) = [
        json.loads(p.read_text()) for p in (out / "results").glob("*/manifest.json")
    ]
    assert manifest["dataset"]["rows_verified"]["rows"] == 2
    # Its two prompts are the first pinned ones, row by row: verified.
    assert manifest["prompts"]["text_sha256_rows"] == 2
    from hermeval import preflight

    checks = preflight.preflight(out / "specs" / "gsm8k.toml")
    (prompt,) = [c for c in checks if c.name == "prompt"]
    assert prompt.status == "ok" and "row by row" in prompt.message


def test_fetch_and_verify_accept_core_as_the_lock(small_suite, capsys):
    folder, data = small_suite
    main(["suite", "verify", "core", "--data", str(data)])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 5 and all(line.startswith("ok") for line in lines)


def test_a_folder_named_core_is_not_taken_for_the_lock(
    small_suite, tmp_path, monkeypatch, capsys
):
    # `suite fetch core --out core` makes such a folder (#182).
    folder, data = small_suite
    (tmp_path / "here" / "core").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "here")
    main(["suite", "verify", "core", "--data", str(data)])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 5 and all(line.startswith("ok") for line in lines)


def test_a_file_named_core_is_still_the_lock(small_suite, tmp_path, monkeypatch):
    folder, data = small_suite
    (tmp_path / "here").mkdir()
    (tmp_path / "here" / "core").write_text("not a lock")
    monkeypatch.chdir(tmp_path / "here")
    from hermeval import cli

    assert cli._lock("core") == Path("core")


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


def test_the_tasks_greedy_decoding_wins_over_the_engine_spec(
    engine, small_suite, tmp_path
):
    folder, data = small_suite
    spec = engine_spec(engine, tmp_path)
    spec.write_text(spec.read_text() + "temperature = 0.7\n")
    _, entries = suite.read_lock(core.lock_path())
    import tomllib

    written = core.write_specs(spec, data, tmp_path / "out", core.chosen(["gsm8k"]))
    gsm8k = tomllib.loads(written[0][1].read_text())
    assert gsm8k["settings"]["temperature"] == 0.0


def test_missing_lines_name_the_lock_core(engine, small_suite, tmp_path):
    folder, data = small_suite
    (data / suite.flat_name("allenai/ai2_arc", "ARC-Challenge", "test")).unlink()
    verdicts = core.check_data(data, core.chosen(["arc_challenge"]))
    (missing,) = [v for v in verdicts if v.status == "missing"]
    assert "hermeval suite fetch core --out" in missing.message
    assert str(core.lock_path()) not in missing.message


def test_only_takes_a_comma_separated_list(engine, small_suite, tmp_path):
    folder, data = small_suite
    engine.answer = lambda question, count: "#### 5"
    out = tmp_path / "out"
    main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data", str(data),
          "--out", str(out), "--only", "gsm8k,arc_challenge"])  # fmt: skip
    summary = json.loads((out / "summary.json").read_text())
    assert [b["benchmark"] for b in summary["benchmarks"]] == ["gsm8k", "arc_challenge"]
    with pytest.raises(SystemExit, match="hellaswag"):
        main(["suite", "core", str(engine_spec(engine, tmp_path)), "--data",
              str(data), "--out", str(out), "--only", "gsm8k,hellaswag"])  # fmt: skip


def test_a_whole_spec_as_the_engine_spec_keeps_each_tasks_generation(
    engine, small_suite, tmp_path
):
    """The UI passes its whole spec: its stop strings and token limit belong
    to its own task, not to the suite's."""
    import tomllib

    folder, data = small_suite
    spec = engine_spec(engine, tmp_path)
    spec.write_text(spec.read_text() + 'stop = ["END"]\nmax_tokens = 7\n')
    written = dict(
        (task.name, tomllib.loads(path.read_text()))
        for task, path in core.write_specs(
            spec, data, tmp_path / "out", core.chosen(["gsm8k", "arc_challenge"])
        )
    )
    assert written["gsm8k"]["settings"]["stop"][0] == "Question:"
    assert written["gsm8k"]["settings"]["max_tokens"] == 256
    assert "stop" not in written["arc_challenge"]["settings"]
    assert "max_tokens" not in written["arc_challenge"]["settings"]
    assert written["arc_challenge"]["settings"]["context_length"] == 4096


def _made_by(out, version, benchmarks):
    """Mark the finished runs of these benchmarks as made by another
    version of hermeval, as a results folder from an earlier one is."""
    for manifest in (out / "results").glob("*/manifest.json"):
        record = json.loads(manifest.read_text())
        if (record.get("task") or {}).get("name", "").startswith(benchmarks):
            record["hermeval_version"] = version
            manifest.write_text(json.dumps(record))


def test_runs_scored_by_probability_before_0_8_are_not_reused(
    engine, small_suite, tmp_path, capsys
):
    """A results folder from before 0.8.0: its finished ARC and MMLU runs,
    scored by answer probability before choices were tokenized as the
    harness encodes a pair, are refused; --resume-anyway counts them, and
    the summary says which versions made each benchmark."""
    _, data = small_suite
    engine.answer = lambda question, count: "#### 5"
    out = tmp_path / "out"
    spec = str(engine_spec(engine, tmp_path))
    main(["suite", "core", spec, "--data", str(data), "--out", str(out)])
    _made_by(out, "0.7.1", ("arc_challenge", "mmlu"))
    capsys.readouterr()
    with pytest.raises(SystemExit) as refused:
        main(["suite", "core", spec, "--data", str(data), "--out", str(out)])
    message = str(refused.value) + capsys.readouterr().err
    assert "3 run(s)" in message and "arc_challenge, mmlu" in message
    assert "hermeval 0.7.1" in message and "--resume-anyway" in message
    main(["suite", "core", spec, "--data", str(data), "--out", str(out),
          "--resume-anyway"])  # fmt: skip
    summary = json.loads((out / "summary.json").read_text())
    from hermeval import __version__

    built = {b["benchmark"]: b["built_by"] for b in summary["benchmarks"]}
    assert built == {
        "gsm8k": [__version__],
        "arc_challenge": ["0.7.1"],
        "mmlu": ["0.7.1"],
    }
    markdown = (out / "summary.md").read_text()
    assert "Answers from more than one version of hermeval" in markdown
    assert "arc_challenge 0.7.1" in markdown


def test_a_generated_run_of_an_earlier_version_is_reused_and_named(
    engine, small_suite, tmp_path, capsys
):
    """GSM8K's answers are generated text, which the tokenization change
    did not touch: an earlier version's run is reused, and the suite says
    which version made it."""
    _, data = small_suite
    engine.answer = lambda question, count: "#### 5"
    out = tmp_path / "out"
    spec = str(engine_spec(engine, tmp_path))
    main(["suite", "core", spec, "--data", str(data), "--out", str(out),
          "--only", "gsm8k"])  # fmt: skip
    _made_by(out, "0.7.1", ("gsm8k",))
    capsys.readouterr()
    main(["suite", "core", spec, "--data", str(data), "--out", str(out),
          "--only", "gsm8k"])  # fmt: skip
    captured = capsys.readouterr()
    assert "was made by hermeval 0.7.1" in captured.out + captured.err
    summary = json.loads((out / "summary.json").read_text())
    assert summary["benchmarks"][0]["built_by"] == ["0.7.1"]


def test_a_summary_without_built_by_still_reads():
    """Summaries written before 0.8.1 have no `built_by`."""
    old = {
        "suite": "core-1.0",
        "harness_version": "0.4.13",
        "benchmarks": [
            {"benchmark": "gsm8k", "tasks": 1, "items": 3, "metric": "accuracy",
             "score": 0.5, "interval_low": 0.1, "interval_high": 0.9,
             "level": "hermetic", "comparable": True}
        ],
    }  # fmt: skip
    markdown = core.as_markdown(old)
    assert "| gsm8k | 1 | 3 | accuracy | 50.0 |" in markdown
    assert "more than one version" not in markdown


def test_versions_order_by_their_numbers():
    key = core._version_key
    assert key("0.7.1") < key("0.8.0") < key("0.10.0")
    assert key("0.8.0rc1") == (0, 8, 0) and key("None") == (-1,)


def test_a_run_with_no_recorded_version_is_named_as_unknown(
    engine, small_suite, tmp_path, capsys
):
    """A manifest without `hermeval_version` is refused like an old one, and
    named as an unknown version; the message says what to do in the UI."""
    _, data = small_suite
    engine.answer = lambda question, count: "#### 5"
    out = tmp_path / "out"
    spec = str(engine_spec(engine, tmp_path))
    main(["suite", "core", spec, "--data", str(data), "--out", str(out),
          "--only", "arc_challenge"])  # fmt: skip
    for manifest in (out / "results").glob("*/manifest.json"):
        record = json.loads(manifest.read_text())
        del record["hermeval_version"]
        manifest.write_text(json.dumps(record))
    capsys.readouterr()
    with pytest.raises(SystemExit) as refused:
        main(["suite", "core", spec, "--data", str(data), "--out", str(out),
              "--only", "arc_challenge"])  # fmt: skip
    message = str(refused.value) + capsys.readouterr().err
    assert "by an unknown version" in message and "None" not in message
    assert "in the UI: another results folder" in message
