# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Edge cases: unusual input, broken files and engines that misbehave.

The aim is that hermeval either does the right thing or says, in one
clear sentence, what is wrong; it should never crash with a traceback on
input a user can produce.
"""

import json
import math
import struct
import tomllib

import pytest
from conftest import write_gguf

from hermeval import engines, gguf, metrics, preflight, run, scoring, stats, template
from hermeval.cli import main
from hermeval.report import analyse, as_csv, as_json
from hermeval.spec import dump_spec, load_spec, spec_hash, unpinned


def by_name(checks):
    return {check.name: check for check in checks}


def records(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


# ---- specs


def test_a_spec_with_invalid_toml_is_reported_not_raised(tmp_path):
    path = tmp_path / "bad.toml"
    path.write_text("[engine\nname = ")
    (check,) = preflight.preflight(path)
    assert check.status == "blocked" and "not valid TOML" in check.message
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(path), "--out", str(tmp_path)])
    assert str(stopped.value).startswith("hermeval: ")


def test_a_missing_spec_file_is_one_line(tmp_path):
    with pytest.raises(SystemExit) as stopped:
        main(["hash", str(tmp_path / "none.toml")])
    assert str(stopped.value).startswith("hermeval: ")


@pytest.mark.parametrize(
    "change",
    [
        lambda s: s["settings"].update(temperature=1),  # 1 is not 1.0
        lambda s: s["settings"].update(seed=1),
        lambda s: s["prompt"].update(template="{question} "),  # a trailing space
        lambda s: s["model"].update(name="Fake-Model"),  # case
        lambda s: s.setdefault("batching", {}).update(concurrency=2),
    ],
)
def test_any_declared_change_changes_the_hash(write_spec, change):
    spec = load_spec(write_spec())
    before = spec_hash(spec)
    change(spec)
    assert spec_hash(spec) != before


def test_dump_spec_round_trips_awkward_text(write_spec):
    spec = load_spec(write_spec())
    spec["prompt"]["system"] = 'Quotes " and \\ backslash,\nnew line, tab\t, ünïcödé ✓'
    spec["determinism"]["seeds"] = [0, -1, 7]
    spec["settings"]["top_p"] = 0.9
    assert tomllib.loads(dump_spec(spec)) == spec


def test_dump_spec_writes_nested_tables_inline_and_refuses_the_rest(write_spec):
    import tomllib

    spec = load_spec(write_spec())
    spec["settings"]["nested"] = {"a": 1, "b": [True]}
    assert tomllib.loads(dump_spec(spec))["settings"]["nested"] == {"a": 1, "b": [True]}
    spec["settings"]["when"] = object()
    with pytest.raises(TypeError):
        dump_spec(spec)


def test_unpinned_counts_empty_strings_as_missing(write_spec):
    spec = load_spec(write_spec(model_sha256="", dataset_sha256=""))
    assert len(unpinned(spec)) == 2


# ---- scoring


@pytest.mark.parametrize(
    ("response", "reference", "correct"),
    [
        ("The answer is 1,000.", "#### 1000", True),
        ("so -3", "#### -3", True),
        ("It costs $2.50 each", "#### 2.5", True),
        ("first 12 then 13", "#### 12", False),  # the last number counts
        ("no number at all", "#### 4", False),
        ("", "#### 0", False),
        ("0", "#### 0", True),
        ("5", "no reference number", False),
        ("1e3", "#### 1000", False),  # scientific notation is not read as 1000
    ],
)
def test_last_number_edges(response, reference, correct):
    assert scoring.judge_last_number(response, reference)["correct"] is correct


@pytest.mark.parametrize(
    ("response", "predicted"),
    [
        ("#### 7 and later 8", 7.0),
        ("#### 7\n#### 9", 9.0),  # the last marked answer
        ("\\boxed{12} but 13", 12.0),
        ("The final answer is: 15. Check 16", 15.0),
        ("nothing marked, 21", 21.0),
    ],
)
def test_gsm8k_reader_edges(response, predicted):
    assert scoring.judge_gsm8k(response, "#### 0")["predicted"] == predicted


# ---- statistics


def test_intervals_at_the_extremes():
    # Wilson's interval does not collapse to a point at 0% or 100%.
    mean, low, high = stats.accuracy_interval([True] * 10)
    assert mean == 1.0 and high == 1.0 and 0.65 < low < 0.75
    mean, low, high = stats.accuracy_interval([False] * 10)
    assert mean == 0.0 and low == 0.0 and 0.25 < high < 0.35
    # 3 right of 10: Wilson gives about 11% to 60%, not a 0% lower bound.
    mean, low, high = stats.accuracy_interval([True] * 3 + [False] * 7)
    assert round(low, 2) == 0.11 and round(high, 2) == 0.6


def test_paired_difference_needs_the_same_items():
    with pytest.raises(ValueError, match="same items"):
        stats.paired_difference([True, False], [True])


def test_changed_share_with_one_item():
    assert stats.changed_share([["a"], ["b"]]) == 1.0
    assert stats.changed_share([["a"], ["a"]]) == 0.0


# ---- measures


def test_pass_at_k_at_the_extremes():
    assert metrics.pass_at_k([[True, True]] * 3) == {
        "pass@1": 1.0,
        "pass@2": 1.0,
        "pass@3": 1.0,
    }
    assert metrics.pass_at_k([[False]]) == {"pass@1": 0.0}


def test_kappa_when_both_runs_agree_on_everything():
    # Everything right in both: agreement by chance is complete, so kappa
    # cannot be computed.
    assert metrics.kappa([True, True], [True, True]) is None


def test_adjusted_p_values_stay_ordered_and_capped():
    adjusted = metrics.adjust([0.001, 0.5, 0.04, 0.04, 1.0])
    assert all(0 <= p <= 1 for p in adjusted)
    assert adjusted[0] <= adjusted[2] == adjusted[3] <= adjusted[1]


def test_token_measures_without_alternatives():
    def answer(*pairs):
        content = [{"token": t, "logprob": lp} for t, lp in pairs]
        return {"raw": {"choices": [{"logprobs": {"content": content}}]}}

    a = answer(("a", -0.1), ("b", -0.2))
    b = answer(("a", -0.1), ("c", -0.3))
    assert metrics.divergence(a, b) == (1, 0.5)
    rmse, overlap = metrics.prefix_drift(a, b)
    assert rmse == 0.0 and math.isnan(overlap)


def test_empty_token_lists_count_as_not_recorded():
    empty = {"raw": {"choices": [{"logprobs": {"content": []}}]}}
    assert metrics.tokens(empty) is None


def test_load_uses_only_complete_passes(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(repeats=2), tmp_path / "results")
    lines = (directory / "responses.jsonl").read_text().splitlines()
    (directory / "responses.jsonl").write_text("\n".join(lines[:6]) + "\n")
    loaded = metrics.load(directory)
    assert len(loaded["passes"]) == 1


def test_load_without_a_complete_pass_says_so(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "results")
    lines = (directory / "responses.jsonl").read_text().splitlines()
    records_ = [json.loads(line) for line in lines]
    records_[0]["repeat"] = 1  # pass 0 now misses item 0
    (directory / "responses.jsonl").write_text(
        "\n".join(json.dumps(r) for r in records_) + "\n"
    )
    with pytest.raises(ValueError, match="no complete pass"):
        metrics.load(directory)


def test_old_result_files_still_load(engine, write_spec, tmp_path):
    """Answers stored before the newer fields existed (no seed, token
    counts, timing, request or question) are still read."""
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "results")
    old_fields = ("seed", "item_sha256", "question", "predicted", "expected",
                  "prompt_tokens", "completion_tokens", "seconds",
                  "system_fingerprint", "model_reported", "provider_reported",
                  "request")  # fmt: skip
    trimmed = [
        {k: v for k, v in r.items() if k not in old_fields} for r in records(directory)
    ]
    (directory / "responses.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in trimmed)
    )
    measured = metrics.measure(metrics.load(directory))
    assert measured["score"] == 0.25 and measured["unparsed"] is None


def test_comparing_runs_with_different_item_counts_is_refused(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "5"
    four = run(write_spec("four"), tmp_path / "results")
    data = tmp_path / "data.jsonl"
    data.write_text("\n".join(data.read_text().splitlines()[:2]) + "\n")
    two = run(write_spec("two", engine_version="78"), tmp_path / "results")
    with pytest.raises(ValueError, match="items"):
        analyse([four, two])
    assert metrics.across([metrics.load(four), metrics.load(two)]) is None


def test_reports_in_every_format_for_a_single_run(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    one = run(write_spec(), tmp_path / "results")
    assert json.loads(as_json([one]))["comparisons"] == []
    assert as_csv([one]).startswith("name,")


def test_the_same_run_from_two_folders_gets_two_names(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    first = run(write_spec(), tmp_path / "a")
    second = run(write_spec(), tmp_path / "b")
    names = [r["name"] for r in analyse([first, second])["runs"]]
    assert len(set(names)) == 2


# ---- running against misbehaving engines


def test_the_dataset_needs_its_fields(engine, write_spec, tmp_path):
    (tmp_path / "data.jsonl").write_text('{"prompt": "x"}\n')
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(write_spec()), "--out", str(tmp_path / "r")])
    assert str(stopped.value).startswith("hermeval: ")


def test_an_empty_dataset_is_refused(engine, write_spec, tmp_path):
    (tmp_path / "data.jsonl").write_text("\n\n")
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(write_spec()), "--out", str(tmp_path / "r")])
    assert "no questions" in str(stopped.value)


def test_asking_for_more_items_than_there_are(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    spec = write_spec()
    text = spec.read_text().replace('name = "sums"', 'name = "sums"\nitems = 100')
    spec.write_text(text)
    assert len(records(run(spec, tmp_path / "results"))) == 4


def test_braces_in_a_question_are_left_alone(engine, write_spec, tmp_path):
    (tmp_path / "data.jsonl").write_text(
        '{"question": "Is {question} or {x} a set?", "answer": "#### 1"}\n'
    )
    engine.answer = lambda question, count: "1"
    run(write_spec(), tmp_path / "results")
    assert engine.requests[0]["messages"][-1]["content"] == (
        "Question: Is {question} or {x} a set?"
    )


def test_an_engine_error_keeps_the_answers_so_far(engine, write_spec, tmp_path):
    def fail_on_third(question, count):
        if count == 3:
            raise RuntimeError("boom")
        return "5"

    engine.answer = fail_on_third
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(write_spec()), "--out", str(tmp_path / "r")])
    assert str(stopped.value).startswith("hermeval: ")
    directory = next((tmp_path / "r").iterdir())
    assert len(records(directory)) == 2


def test_an_engine_that_answers_with_nonsense(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    engine.broken_reply = True
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(write_spec()), "--out", str(tmp_path / "r")])
    assert str(stopped.value).startswith("hermeval: ")


def test_an_empty_answer_is_stored_and_scored_wrong(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: ""
    first = records(run(write_spec(), tmp_path / "results"))[0]
    assert first["text"] == "" and first["correct"] is False
    assert first["predicted"] is None


def test_several_requests_at_once_stop_together_on_an_error(
    engine, write_spec, tmp_path
):
    def fail_on_second(question, count):
        if count == 2:
            raise RuntimeError("boom")
        return "5"

    engine.answer = fail_on_second
    with pytest.raises(Exception):
        run(write_spec(concurrency=4), tmp_path / "results")
    # At most the requests already in flight were sent, not more.
    assert len(engine.requests) <= 4


# ---- engines and keys


def test_a_key_is_sent_only_to_its_own_endpoint(monkeypatch):
    monkeypatch.setenv("HERMEVAL_EDGE_KEY", "k")
    engines.use_key("https://a.example/v1", "HERMEVAL_EDGE_KEY")
    assert engines.auth("https://a.example/v1/models") == {"Authorization": "Bearer k"}
    assert engines.auth("https://b.example/v1/models") == {}


def test_older_token_format_with_gaps():
    found = engines.legacy_tokens(
        {"tokens": ["a", "b"], "token_logprobs": [-0.1], "top_logprobs": [None]}
    )
    assert found[1]["logprob"] is None and found[0]["top_logprobs"] == []
    assert engines.legacy_tokens(None) == []


def test_ollama_raw_body_keeps_unknown_settings_as_options(write_spec):
    spec = load_spec(write_spec(engine_name="ollama", settings="mirostat = 2"))
    body = engines.raw_body(spec, "text")
    assert body["options"]["mirostat"] == 2 and body["raw"] is True
    assert "logprobs" not in body


# ---- GGUF files


def test_a_truncated_gguf_file_is_an_error_not_a_crash(tmp_path):
    whole = write_gguf(tmp_path / "m.gguf", {"general.name": "x"}, {"a": b"1" * 32})
    cut = tmp_path / "cut.gguf"
    cut.write_bytes(whole.read_bytes()[:30])
    with pytest.raises(ValueError, match="cut.gguf"):
        gguf.weights_hash(cut)
    with pytest.raises(ValueError, match="cut.gguf"):
        gguf.metadata(cut, {"general.name"})


def test_an_unsupported_gguf_version_is_named(tmp_path):
    path = tmp_path / "v9.gguf"
    path.write_bytes(b"GGUF" + struct.pack("<IQQ", 9, 0, 0))
    with pytest.raises(ValueError, match="version 9"):
        gguf.weights_hash(path)


def test_a_gguf_file_with_no_tensors(tmp_path):
    path = write_gguf(tmp_path / "empty.gguf", {"general.name": "x"}, {})
    assert len(gguf.weights_hash(path)) == 64
    assert gguf.metadata(path, {"general.name", "missing"}) == {"general.name": "x"}


def test_weights_cli_on_a_file_that_is_not_gguf(tmp_path, capsys):
    path = tmp_path / "model.bin"
    path.write_bytes(b"not a gguf file")
    main(["weights", str(path)])
    output = capsys.readouterr().out
    assert output.startswith("sha256") and "weights_sha256" not in output


# ---- templates


def test_a_model_directory_with_named_templates(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    (model / "tokenizer_config.json").write_text(
        json.dumps(
            {
                "chat_template": [
                    {"name": "tool_use", "template": "TOOLS"},
                    {
                        "name": "default",
                        "template": "{{ bos_token }}{{ messages[0].content }}",
                    },
                ],
                "bos_token": {"content": "<s>"},
            }
        )
    )
    found = template._from_model(model)
    assert template.render(found, [{"role": "user", "content": "hi"}]) == "<s>hi"


def test_a_model_directory_with_a_jinja_file(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    (model / "chat_template.jinja").write_text("{{ messages|length }} message(s)")
    found = template._from_model(model)
    assert template.render(found, [{"role": "user", "content": "x"}]) == "1 message(s)"


def test_a_model_without_a_template_says_so(tmp_path):
    no_template = write_gguf(tmp_path / "m.gguf", {"general.name": "x"}, {})
    with pytest.raises(ValueError, match="has no chat template"):
        template._from_model(no_template)
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="has no chat template"):
        template._from_model(empty)
    with pytest.raises(ValueError, match="not a GGUF file"):
        template._from_model(tmp_path / "missing.bin")


def test_a_template_with_a_syntax_error(tmp_path):
    with pytest.raises(ValueError, match="the chat template failed"):
        template.render({"template": "{% for %}"}, [{"role": "user", "content": "x"}])


# ---- the checklist


def test_an_engine_listing_another_model(engine, write_spec):
    spec = write_spec()
    text = spec.read_text().replace('name = "fake-model"', 'name = "other-model"')
    spec.write_text(text)
    checks = by_name(preflight.preflight(spec))
    assert checks["served model"].status == "blocked"
    assert "served_name" in checks["served model"].fix


@pytest.mark.parametrize(
    ("declared", "reported", "same"),
    [
        ("9190", "b9190-b64739e", True),
        ("b9190", "b9190-b64739e", True),
        ("919", "b9190-b64739e", False),
        ("0.32.3", "0.32.3", True),
        ("0.32", "0.32.3", False),
        ("0.33.0", "0.33.0+cu128", True),
    ],
)
def test_version_matching(declared, reported, same):
    assert preflight._same_version(declared, reported) is same


def test_a_dataset_that_is_not_json_lines(engine, write_spec, tmp_path):
    (tmp_path / "data.jsonl").write_text("question,answer\n1,2\n")
    checks = by_name(preflight.preflight(write_spec()))
    assert checks["dataset format"].status == "blocked"


def test_repository_dirty_counts_tracked_files_only(tmp_path):
    """A run's own results (untracked) must not mark the checkout dirty;
    a change to a tracked file must."""
    import shutil
    import subprocess

    from hermeval import manifest

    if shutil.which("git") is None:
        pytest.skip("git is not available")

    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    (tmp_path / "spec.toml").write_text("[run]\n")
    git("add", "spec.toml")
    git("commit", "-q", "-m", "spec")
    assert manifest.repository(tmp_path)["dirty"] is False
    results = tmp_path / "results" / "run-1"
    results.mkdir(parents=True)
    (results / "manifest.json").write_text("{}")
    assert manifest.repository(tmp_path)["dirty"] is False
    (tmp_path / "spec.toml").write_text("[run]\nname = 'changed'\n")
    assert manifest.repository(tmp_path)["dirty"] is True
