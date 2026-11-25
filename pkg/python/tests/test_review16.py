# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The sixteenth review's issues: multiple choice scored with two start
tokens (AA1), and a server whose extra prompt tokens are more than a start
token (AA2), with Ollama named as such in the checklist (AA4)."""

import json

import pytest

from hermeval import engines, preflight, run
from test_tasks import CAPITALS, write

WITH_START = (
    "{{ bos_token }}{% for m in messages %}[INST] {{ m.content }} [/INST]{% endfor %}"
)


def named(checks, name):
    return [check for check in checks if check.name == name]


@pytest.fixture
def mistral(tmp_path):
    directory = tmp_path / "model"
    directory.mkdir(exist_ok=True)
    config = {"chat_template": WITH_START, "bos_token": "<s>"}
    (directory / "tokenizer_config.json").write_text(json.dumps(config))
    return directory


# ---- AA1: one start token when choices are scored


@pytest.mark.parametrize("engine_name", ["vllm", "sglang"])
def test_choices_are_scored_with_one_start_token(
    engine, write_spec, mistral, tmp_path, engine_name
):
    engine.start_token = "<s>"
    write(tmp_path, CAPITALS)
    spec = write_spec(
        engine_name=engine_name,
        template="Question: {question}\\nAnswer:",
        local_extra='model_path = "model"',
        model_sha256="",
    )
    text = spec.read_text().replace('system = "Answer with a number."\n', "")
    text = text.replace('tokens_sha256 = ""', 'render = "hermeval"')
    spec.write_text(
        text + '\n[scoring]\nmethod = "choice_logprob"\nchoices_field = "choices"\n'
    )
    checks = preflight.preflight(spec)
    assert not preflight.blocked(checks), [c for c in checks if c.status == "blocked"]
    engine.scored.clear()
    run(spec, tmp_path / "r")
    scored = [b.get("input_ids") or b["prompt"] for b in engine.scored]
    assert scored and all(ids[0] == 1 and ids[1] != 1 for ids in scored)


def test_context_tokens_keep_a_lone_start_token(engine):
    """Text without the template's start token keeps the engine's."""
    engine.start_token = "<s>"
    ids = engines.context_tokens(engine.endpoint, "vllm", "m", "Question:")
    assert ids[0] == 1 and ids[1] != 1


# ---- AA2: more than a start token


def test_a_server_that_templates_completions_is_blocked(
    engine, write_spec, mistral, monkeypatch
):
    monkeypatch.setattr(engines, "completions_doubles_start", lambda *a: 10)
    engine.start_token = "<s>"
    spec = write_spec(
        "h",
        engine_name="hosted",
        prompt_extra='render = "hermeval"',
        local_extra='model_path = "model"',
        model_sha256="",
    )
    (start,) = named(preflight.preflight(spec), "start token")
    assert start.status == "blocked" and "10 tokens" in start.message


@pytest.mark.parametrize(
    "counts,expected", [((1, 2), False), ((2, 3), True), ((11, 12), 10), ((1, 3), None)]
)
def test_the_measurement_reads_the_counts(monkeypatch, counts, expected):
    replies = iter({"usage": {"prompt_tokens": c}} for c in counts)
    monkeypatch.setattr(engines, "call", lambda *a, **k: next(replies))
    assert engines.completions_doubles_start("http://x/v1", "m", "<s>") == expected


# ---- AA4


def test_ollama_is_named_ollama(engine, write_spec, mistral):
    engine.start_token = "<s>"
    spec = write_spec(
        "o",
        engine_name="ollama",
        prompt_extra='render = "hermeval"',
        local_extra='model_path = "model"',
        model_sha256="",
    )
    (start,) = named(preflight.preflight(spec), "start token")
    assert "Ollama adds" in start.message
