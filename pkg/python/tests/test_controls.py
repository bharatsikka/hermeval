# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Request order, few-shot examples, portable paths in manifests, the
variance between and within runs, and parity with lm-evaluation-harness."""

import json
from pathlib import Path

import pytest
from conftest import DATASET
from test_reported import VLLM_METRICS

from hermeval import manifest, metrics, parity, preflight, run, runner
from hermeval.cli import main
from hermeval.spec import canonical_json, sha256_file, sha256_text


def records(directory):
    return [
        json.loads(line)
        for line in (directory / "responses.jsonl").read_text().splitlines()
    ]


def by_name(checks, name):
    return [check for check in checks if check.name == name]


# ---- request order


def test_questions_are_asked_in_file_order_by_default(engine, write_spec, tmp_path):
    directory = run(write_spec(), tmp_path / "r")
    assert [r["item"] for r in records(directory)] == [0, 1, 2, 3]
    order = json.loads((directory / "manifest.json").read_text())["order"]
    assert order["mode"] == "file" and order["seed"] is None
    assert order["sha256"] == sha256_text("0,1,2,3") and order["concurrency"] == 1


def test_a_shuffled_order_is_an_input_and_repeats_itself(engine, write_spec, tmp_path):
    spec = write_spec(seeds='order = "shuffled"\norder_seed = 3', repeats=2)
    directory = run(spec, tmp_path / "r")
    asked = [r["item"] for r in records(directory)]
    first, second = asked[:4], asked[4:]
    assert sorted(first) == [0, 1, 2, 3] and first == second
    assert first == runner.request_order(
        {"determinism": {"order": "shuffled", "order_seed": 3}}, 4
    )
    order = json.loads((directory / "manifest.json").read_text())["order"]
    assert order["mode"] == "shuffled" and order["seed"] == 3
    assert order["sha256"] == sha256_text(",".join(map(str, first)))
    # Another order is another spec, so another spec hash and directory.
    other = run(write_spec("other", seeds='order = "file"', repeats=2), tmp_path / "r")
    assert other.name != directory.name


def test_an_unknown_order_is_refused(engine, write_spec):
    checks = preflight.preflight(write_spec(seeds='order = "random"'))
    assert preflight.blocked(checks)
    assert any("order" in c.message for c in by_name(checks, "spec"))


def test_vllm_prefix_cache_counters_are_recorded_at_the_end(
    engine, write_spec, tmp_path
):
    engine.metrics = VLLM_METRICS % "True"
    directory = run(write_spec(engine_name="vllm"), tmp_path / "r")
    summary = json.loads((directory / "summary.json").read_text())
    assert summary["prefix_cache_at_end"] == {
        "prefix_cache_queries": 1000.0,
        "prefix_cache_hits": 170.0,
    }


# ---- few-shot examples


def _examples(tmp_path, count=3):
    path = tmp_path / "shots.jsonl"
    path.write_text(
        "".join(
            json.dumps({"question": f"What is {n} + {n}?", "answer": f"#### {2 * n}"})
            + "\n"
            for n in range(20, 20 + count)
        )
    )
    return path


def test_fewshot_examples_come_before_each_question(engine, write_spec, tmp_path):
    shots = _examples(tmp_path)
    spec = write_spec(
        local_extra='fewshot_path = "shots.jsonl"',
        prompt_extra=f'fewshot = 2\nfewshot_sha256 = "{sha256_file(shots)}"',
    )
    checks = preflight.preflight(spec)
    (shot,) = by_name(checks, "few-shot")
    assert shot.status == "ok" and shot.basis == "verified"
    run(spec, tmp_path / "r")
    messages = engine.requests[-1]["messages"]
    roles = [m["role"] for m in messages]
    assert roles[-5:] == ["user", "assistant", "user", "assistant", "user"]
    assert messages[-5]["content"].endswith("What is 20 + 20?")
    assert messages[-4]["content"] == "#### 40"
    assert messages[-1]["content"].endswith(DATASET[-1]["question"])


def test_fewshot_without_a_chat_template_is_written_out(write_spec, tmp_path):
    from hermeval import task as tasks

    _examples(tmp_path)
    spec_path = write_spec(
        local_extra='fewshot_path = "shots.jsonl"', prompt_extra="fewshot = 1"
    )
    spec = preflight.tomllib.loads(spec_path.read_text())
    task = tasks.from_spec(spec, spec_path)
    shots = runner.load_fewshot(spec, spec_path, task)
    messages = runner.render_messages(
        {"template": "Q: {question}\nA:"}, "x?", shots=shots
    )
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert shots == [("What is 20 + 20?", "#### 40")]


def test_fewshot_file_is_pinned(engine, write_spec, tmp_path):
    shots = _examples(tmp_path)
    unpinned = write_spec(
        local_extra='fewshot_path = "shots.jsonl"', prompt_extra="fewshot = 2"
    )
    checks = preflight.preflight(unpinned)
    (shot,) = by_name(checks, "few-shot")
    assert shot.status == "warning"
    assert ("prompt", "fewshot_sha256", sha256_file(shots)) in shot.apply
    assert "few-shot" in preflight.missing_for(checks, "verified")

    wrong = write_spec(
        "b",
        local_extra='fewshot_path = "shots.jsonl"',
        prompt_extra='fewshot = 2\nfewshot_sha256 = "aa"',
    )
    (shot,) = by_name(preflight.preflight(wrong), "few-shot")
    assert shot.status == "blocked"


def test_fewshot_examples_among_the_questions_are_pointed_out(
    engine, write_spec, tmp_path
):
    (tmp_path / "shots.jsonl").write_text(json.dumps(DATASET[0]) + "\n")
    spec = write_spec(
        local_extra='fewshot_path = "shots.jsonl"', prompt_extra="fewshot = 1"
    )
    found = by_name(preflight.preflight(spec), "few-shot")
    assert any("also among the questions asked" in c.message for c in found)


def test_fewshot_needs_enough_examples_and_a_generated_answer(
    engine, write_spec, tmp_path
):
    _examples(tmp_path, count=1)
    spec = write_spec(
        local_extra='fewshot_path = "shots.jsonl"', prompt_extra="fewshot = 3"
    )
    (shot,) = by_name(preflight.preflight(spec), "few-shot")
    assert shot.status == "blocked" and "has 1 examples" in shot.message
    missing = write_spec("b", prompt_extra="fewshot = 1")
    (shot,) = by_name(preflight.preflight(missing), "few-shot")
    assert "needs local.fewshot_path" in shot.message


# ---- paths in manifests


def test_paths_are_recorded_relative_to_the_spec_or_the_home_folder(tmp_path):
    base = tmp_path / "project"
    assert manifest.portable_path(base / "models" / "m.gguf", base) == "models/m.gguf"
    home = Path.home() / "somewhere" / "m.gguf"
    assert manifest.portable_path(home, base) == "~/somewhere/m.gguf"
    assert manifest.portable_path("/opt/m.gguf", base) == "/opt/m.gguf"
    assert manifest.portable_path("relative/m.gguf", base) == "relative/m.gguf"
    assert manifest.portable_path(None, base) is None
    assert manifest.portable_source(f"gguf {base}/m.gguf", base) == "gguf m.gguf"
    assert manifest.portable_source("engine", base) == "engine"


def test_a_manifest_does_not_name_the_home_folder(engine, write_spec, tmp_path):
    weights = tmp_path / "model.gguf"
    weights.write_bytes(b"weights")
    engine.model_path = str(weights)
    directory = run(
        write_spec(engine_name="llama.cpp", model_sha256=sha256_file(weights)),
        tmp_path / "r",
    )
    recorded = json.loads((directory / "manifest.json").read_text())
    assert recorded["model"]["served"]["path"] == "model.gguf"
    assert recorded["model"]["verified"] is True


# ---- the UI


def test_code_in_a_tab_introduction_is_shown_as_code():
    pytest.importorskip("shiny")
    from hermeval.ui._app import _hint, _lede

    html = str(_lede("as `hermeval report` does"))
    assert "<code>hermeval report</code>" in html and "`" not in html
    assert "<code>x</code>" in str(_hint("a `x` b"))


# ---- variance between and within runs


def _run(passes):
    return {
        "passes": [
            {"seed": None, "repeat": r, "records": [{"correct": v} for v in verdicts]}
            for r, verdicts in enumerate(passes)
        ]
    }


def test_variance_splits_between_and_within_runs():
    # Two runs that each repeat themselves exactly but disagree: all between.
    found = metrics.variance_components(
        [_run([[1, 0], [1, 0]]), _run([[0, 1], [0, 1]])]
    )
    assert found["share_between_runs"] == 1.0 and found["variance_within_runs"] == 0
    # Two runs that agree on average but vary on their own: all within.
    found = metrics.variance_components(
        [_run([[1, 1], [0, 0]]), _run([[0, 0], [1, 1]])]
    )
    # Sample variance of (1, 0) is 0.5.
    assert found["share_between_runs"] == 0.0 and found["variance_within_runs"] == 0.5
    assert found["runs_with_repeats"] == 2
    # Runs with few passes vary by themselves: the between-run estimate
    # subtracts that part, which earlier versions counted as between runs.
    noisy = metrics.variance_components([_run([[1], [0]]), _run([[1], [1]])])
    assert noisy["variance_between_runs"] < noisy["variance_between_runs_uncorrected"]
    assert metrics.variance_components([_run([[1]])]) is None
    same = metrics.variance_components([_run([[1, 0]]), _run([[1, 0]])])
    assert same["share_between_runs"] is None


# ---- parity with lm-evaluation-harness


def _samples(path, verdicts, metric="exact_match"):
    path.write_text(
        "".join(
            json.dumps({"doc_id": i, "doc": item, metric: float(v)}) + "\n"
            for i, (item, v) in enumerate(zip(DATASET, verdicts, strict=True))
        )
    )
    return path


def test_parity_matches_documents_to_items_by_their_hash(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "r")
    ours = [r["correct"] for r in records(directory)]
    assert records(directory)[0]["item_sha256"] == sha256_text(
        canonical_json(DATASET[0])
    )

    found = parity.compare(directory, _samples(tmp_path / "same.jsonl", ours))
    assert found["matched"] == 4 and found["verdicts_agree"] == 1.0
    assert found["metric"] == "exact_match" and found["difference"] == 0.0

    flipped = [not v for v in ours]
    found = parity.compare(directory, _samples(tmp_path / "flip.jsonl", flipped, "acc"))
    assert found["verdicts_agree"] == 0.0 and found["metric"] == "acc"
    assert "verdicts agree    0.0%" in parity.as_text(found)


def test_parity_refuses_samples_from_another_dataset(
    engine, write_spec, tmp_path, capsys
):
    directory = run(write_spec(), tmp_path / "r")
    other = tmp_path / "other.jsonl"
    other.write_text(json.dumps({"doc": {"question": "x"}, "acc": 1.0}) + "\n")
    with pytest.raises(ValueError, match="no harness document matches"):
        parity.compare(directory, other)
    main(
        [
            "parity",
            str(directory),
            str(_samples(tmp_path / "s.jsonl", [1, 0, 0, 0])),
            "--json",
        ]
    )
    assert json.loads(capsys.readouterr().out)["matched"] == 4
