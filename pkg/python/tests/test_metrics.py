# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import json

import pytest

from hermeval import metrics, preflight, run
from hermeval.report import analyse

LOGPROBS = "logprobs = true\ntop_logprobs = 5"


def by_name(checks):
    return {check.name: check for check in checks}


def records(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def token(text, logprob=-0.1, others=("?",)):
    top = [{"token": text, "logprob": logprob}]
    top += [{"token": other, "logprob": -5.0} for other in others]
    return {"token": text, "logprob": logprob, "top_logprobs": top}


def answer(*tokens):
    return {"raw": {"choices": [{"logprobs": {"content": list(tokens)}}]}}


def test_each_answer_is_self_contained(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "It is 5"
    directory = run(write_spec(settings=LOGPROBS), tmp_path / "results")
    first = records(directory)[0]
    assert first["predicted"] == 5.0 and first["expected"] == 5.0
    assert first["correct"] is True
    assert len(first["item_sha256"]) == 64
    assert first["completion_tokens"] == len("It is 5")
    assert first["prompt_tokens"] > 0 and first["seconds"] >= 0
    assert first["seed"] == 0
    assert metrics.tokens(first)[0]["token"] == "I"

    summary = json.loads((directory / "summary.json").read_text())
    assert summary["answers"] == 4 and summary["score"] == 0.25
    assert summary["token_detail"] is True and summary["finished_at"]


def test_a_run_goes_through_every_seed(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    spec = write_spec(repeats=2, seeds="seeds = [7, 8, 9]")
    directory = run(spec, tmp_path / "results")
    stored = records(directory)
    assert len(stored) == 3 * 2 * 4
    assert sorted({r["seed"] for r in stored}) == [7, 8, 9]
    assert sorted({request["seed"] for request in engine.requests}) == [7, 8, 9]

    measured = metrics.measure(metrics.load(directory))
    assert measured["seeds"] == 3 and measured["passes"] == 6
    assert measured["score_spread"] == 0.0
    # Starting it again asks nothing more.
    asked = len(engine.requests)
    run(spec, tmp_path / "results")
    assert len(engine.requests) == asked


def test_divergence_is_where_two_answers_part():
    same = answer(token("a"), token("b"), token("c"))
    assert metrics.divergence(same, same) == (3, 1.0)
    late = answer(token("a"), token("b"), token("x"), token("y"))
    assert metrics.divergence(same, late) == (2, 0.5)
    assert metrics.divergence(same, answer(token("z"))) == (0, 0.0)
    # One answer stops where the other goes on.
    assert metrics.divergence(same, answer(token("a"))) == (1, 1 / 3)
    assert metrics.divergence(same, {"raw": {"choices": [{}]}}) is None


def test_tokens_are_compared_by_their_bytes():
    # One engine reports token ids, the other only text: still the same token.
    with_id = answer({"id": 20, "token": "5", "bytes": [53], "logprob": -0.1})
    without = answer({"token": "5", "bytes": [53], "logprob": -0.1})
    assert metrics.divergence(with_id, without) == (1, 1.0)


def test_drift_before_two_answers_part():
    first = answer(token("a", -0.1), token("b", -0.2), token("c"))
    second = answer(token("a", -0.4), token("b", -0.2, others=("!",)), token("x"))
    rmse, overlap = metrics.prefix_drift(first, second)
    assert rmse == pytest.approx((0.09 / 2) ** 0.5)
    # First token: same two candidates; second: one of three shared.
    assert overlap == pytest.approx((1.0 + 1 / 3) / 2)
    assert metrics.prefix_drift(first, answer(token("z"))) is None


def test_kappa_and_adjusted_p_values():
    assert metrics.kappa([True, False, True, False], [True, False, True, False]) == 1
    assert metrics.kappa([True, True, False, False], [True, False, True, False]) == 0
    assert metrics.adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.04, 0.04])
    assert metrics.adjust([]) == []


def test_comparison_at_the_token_level(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "The answer is 5"
    first = run(write_spec("first", settings=LOGPROBS), tmp_path / "results")
    engine.answer = lambda question, count: "The answer is 5, I think"
    engine.logprob = -0.3
    second = run(
        write_spec("second", settings=LOGPROBS, engine_version="2"),
        tmp_path / "results",
    )
    (comparison,) = analyse([first, second])["comparisons"]
    assert comparison["difference"] == 0.0 and comparison["disagreement"] == 0.0
    # Same verdicts and extracted answers, yet every answer is longer ...
    assert comparison["answers_parted"] == 1.0
    assert comparison["parted_at_token"] == len("The answer is 5")
    assert comparison["length_bias"] == len(", I think")
    assert comparison["length_within_zone"] == 1.0
    # ... and the shared part was generated with other probabilities.
    assert comparison["logprob_rmse"] == pytest.approx(0.2)
    assert comparison["top5_overlap"] == 1.0
    assert comparison["kappa"] == 1.0 and comparison["severe"] is False


def test_a_token_the_engine_adds_shows_in_the_counts(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    first = run(write_spec("plain", engine_name="llama.cpp"), tmp_path / "results")
    engine.extra_prompt_tokens = 1
    second = run(
        write_spec("with-bos", engine_name="llama.cpp", engine_version="b77-test"),
        tmp_path / "results",
    )
    found = analyse([first, second])
    assert found["comparisons"][0]["prompt_tokens_differ"] == 4
    assert found["runs"][1]["prompt_tokens"] == found["runs"][0]["prompt_tokens"] + 4


def test_runs_on_different_items_are_not_compared(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    first = run(write_spec("first"), tmp_path / "results")
    data = tmp_path / "data.jsonl"
    data.write_text(data.read_text().replace("2 + 3", "2 + 4"))
    second = run(write_spec("second", engine_version="2"), tmp_path / "results")
    with pytest.raises(ValueError, match="different items"):
        analyse([first, second])


def test_manifest_records_what_the_engine_says_of_itself(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(engine_name="llama.cpp"), tmp_path / "results")
    observed = json.loads((directory / "manifest.json").read_text())["engine_observed"]
    assert observed["version"] == "b77-test"
    assert observed["generation_defaults"] == {"repeat_penalty": 1.0, "top_k": 40}
    assert observed["bos_token"] == "<s>"
    assert len(observed["chat_template_sha256"]) == 64


def test_engine_version_is_checked(engine, write_spec):
    engine.model_path = "/nowhere"
    spec = write_spec("a", engine_name="llama.cpp", engine_version="1")
    checks = by_name(preflight.preflight(spec))
    assert checks["engine version"].status == "blocked"
    assert "b77-test" in checks["engine version"].message
    # Offered for `pin --accept`, which writes what the engine reports.
    assert checks["engine version"].apply == [("engine", "version", "b77-test")]

    engine.version = "b1-12345"
    spec = write_spec("b", engine_name="llama.cpp", engine_version="1")
    checks = by_name(preflight.preflight(spec))
    assert checks["engine version"].status == "ok"

    spec = write_spec("c", engine_name="llama.cpp", engine_version="")
    checks = by_name(preflight.preflight(spec))
    assert checks["engine version"].apply == [("engine", "version", "b1-12345")]


def test_hidden_defaults_are_pointed_out(engine, write_spec):
    engine.model_path = "/nowhere"
    engine.version = "1"
    checks = by_name(preflight.preflight(write_spec("a", engine_name="ollama")))
    assert checks["hidden defaults"].status == "warning"
    assert "repeat_penalty 1.0" in checks["hidden defaults"].fix

    engine.parameters = "num_ctx    4096\nrepeat_penalty    1"
    checks = by_name(preflight.preflight(write_spec("b", engine_name="ollama")))
    assert checks["hidden defaults"].status == "ok"


def test_token_detail_is_offered(engine, write_spec):
    # Information only: the Quick start leaves token probabilities off.
    checks = by_name(preflight.preflight(write_spec("a")))
    assert checks["token detail"].status == "ok"
    assert not checks["token detail"].apply
    assert "logprobs = true" in checks["token detail"].message
    checks = by_name(preflight.preflight(write_spec("b", settings=LOGPROBS)))
    assert checks["token detail"].status == "ok"


STREAM = "stream = true\nlogprobs = true\ntop_logprobs = 5"


def test_streamed_answers_are_timed_and_match_whole_ones(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "It is 5"
    whole = run(write_spec("whole", settings=LOGPROBS), tmp_path / "results")
    engine.token_delay = 0.01
    streamed = run(
        write_spec("streamed", settings=STREAM, engine_version="78"),
        tmp_path / "results",
    )
    assert engine.requests[-1]["stream_options"] == {"include_usage": True}

    first, again = records(whole)[0], records(streamed)[0]
    assert again["text"] == first["text"] and again["correct"] is True
    assert again["completion_tokens"] == first["completion_tokens"]
    assert again["first_token_seconds"] > 0
    assert len(again["token_gaps"]) == len("It is 5") - 1
    assert "first_token_seconds" not in first

    found = analyse([whole, streamed])
    measured = found["runs"][1]
    assert measured["first_token_mean"] > 0 and measured["between_tokens_mean"] >= 0.009
    assert measured["decoding_tokens_per_second"] > 0
    assert found["runs"][0]["first_token_mean"] is None
    # The whole answer's token list ends with an end-of-answer token the
    # streamed one lacks; they still count as the same answer.
    assert found["comparisons"][0]["answers_parted"] == 0.0


def test_a_hosted_service_gets_its_key_and_is_never_hermetic(
    engine, write_spec, tmp_path, monkeypatch
):
    engine.key = "secret-test-key"
    engine.provider = "ExampleCloud"
    engine.model_path = "/nowhere"
    engine.answer = lambda question, count: "5"
    hosted = dict(
        engine_name="hosted",
        engine_extra='provider = "example"',
        local_extra='api_key_env = "HERMEVAL_TEST_KEY"',
    )
    spec = write_spec(**hosted)

    monkeypatch.delenv("HERMEVAL_TEST_KEY", raising=False)
    checks = by_name(preflight.preflight(spec))
    assert checks["api key"].status == "blocked"
    with pytest.raises(ValueError, match="HERMEVAL_TEST_KEY"):
        run(spec, tmp_path / "results")

    monkeypatch.setenv("HERMEVAL_TEST_KEY", "secret-test-key")
    checks = preflight.preflight(spec)
    assert by_name(checks)["engine"].status == "ok"
    assert "the day of the run" in by_name(checks)["hosted service"].message
    assert not preflight.hermetic(checks)

    directory = run(spec, tmp_path / "results")
    manifest = (directory / "manifest.json").read_text()
    assert "secret-test-key" not in manifest
    assert "secret-test-key" not in (directory / "responses.jsonl").read_text()
    assert json.loads(manifest)["hosted"]["provider"] == "example"
    assert json.loads(manifest)["hosted"]["evaluated_on"]
    assert records(directory)[0]["provider_reported"] == "ExampleCloud"
    measured = metrics.measure(metrics.load(directory))
    assert measured["providers_reported"] == ["ExampleCloud"]
    assert measured["hermetic"] is False


def test_a_router_must_say_whether_it_falls_back(engine, write_spec):
    engine.model_path = "/nowhere"
    spec = write_spec(engine_name="hosted", engine_extra='provider = "x"\nrouter = "r"')
    messages = [
        c.message for c in preflight.preflight(spec) if c.name == "hosted service"
    ]
    assert any("fall back" in message for message in messages)


def test_a_changed_fingerprint_is_reported(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    engine.fingerprint = lambda count: "fp_a" if count <= 2 else "fp_b"
    directory = run(write_spec(), tmp_path / "results")
    measured = metrics.measure(metrics.load(directory))
    assert measured["system_fingerprints"] == ["fp_a", "fp_b"]
    from hermeval.report import table

    assert "The system fingerprint changed during" in table([directory])


def test_the_first_studys_gsm8k_reader():
    from hermeval.scoring import judge_gsm8k

    assert judge_gsm8k("so 5 apples, then 7.\n#### 12", "#### 12")["predicted"] == 12
    assert judge_gsm8k("The answer is: 1,250 but 3 left", "#### 1250")["correct"]
    assert judge_gsm8k("Thus \\boxed{42}. Check: 41", "#### 42")["correct"]
    # Without any marker, the last number, as before.
    assert judge_gsm8k("first 3 then 18", "#### 18")["correct"]
    assert judge_gsm8k("nothing", "#### 1")["predicted"] is None


def test_pass_at_k():
    # Three questions, four passes: always right, right once, never right.
    passes = [
        [True, True, False],
        [True, False, False],
        [True, False, False],
        [True, False, False],
    ]
    found = metrics.pass_at_k(passes)
    assert found["pass@1"] == pytest.approx((1 + 0.25 + 0) / 3)
    assert found["pass@2"] == pytest.approx((1 + 0.5 + 0) / 3)
    assert found["pass@4"] == pytest.approx((1 + 1 + 0) / 3)
    assert metrics.pass_at_k(passes[:3])["pass@3"] == pytest.approx(2 / 3)


def test_measures_across_all_runs(engine, write_spec, tmp_path):
    answers = ["It is 5", "It is 5", "It is 6"]
    directories = []
    for index, text in enumerate(answers):
        engine.answer = lambda question, count, text=text: text
        spec = write_spec(
            f"run{index}", settings=LOGPROBS, engine_version=str(80 + index)
        )
        directories.append(run(spec, tmp_path / "results"))
    whole = analyse(directories)["across"]
    assert whole["runs"] == 3
    # The third run's answers differ at the last character.
    assert whole["answers_parted"] == 1.0
    assert whole["parted_at_token"] == len("It is ")
    assert whole["verdicts_differ"] == 0.25
    assert whole["score_spread"] > 0
    assert whole["top1_probability_spread"] == pytest.approx(0.0, abs=1e-12)
    assert analyse(directories[:1])["across"] is None
