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
    checks = by_name(preflight.preflight(write_spec("a")))
    assert ("settings", "logprobs", True) in checks["token detail"].apply
    checks = by_name(preflight.preflight(write_spec("b", settings=LOGPROBS)))
    assert checks["token detail"].status == "ok"
