# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import json

import pytest

from hermeval import run
from hermeval.runner import prepare

RIGHT = {"2 + 3": "5", "10 * 100": "1000", "7 - 9": "-2", "1 / 2": "0.5"}


def answer(question, count):
    return next(value for sum_, value in RIGHT.items() if sum_ in question)


def records(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_rendered_prompt_is_hashed_as_tokens(engine, write_spec, tmp_path):
    engine.answer = answer
    directory = run(write_spec(engine_name="llama.cpp"), tmp_path / "results")
    manifest = json.loads((directory / "manifest.json").read_text())

    first = records(directory)[0]["prompt"]
    rendered = (
        "<system>Answer with a number.</system>"
        "<user>Question: What is 2 + 3?</user><assistant>"
    )
    assert first["token_count"] == len(rendered)
    assert manifest["prompts"]["items"] == 4
    assert manifest["prompts"]["token_count"] > 4 * 60

    # The same request body, rendered by another template or tokenizer, would
    # give other tokens; here the prompt template changes them.
    other = prepare(write_spec("other", engine_name="llama.cpp", template="{question}"))
    assert (
        other["manifest"]["prompts"]["tokens_sha256"]
        != (manifest["prompts"]["tokens_sha256"])
    )


def test_declared_prompt_tokens_are_checked(engine, write_spec):
    observed = prepare(write_spec(engine_name="llama.cpp"))["manifest"]["prompts"]
    spec = write_spec(engine_name="llama.cpp", tokens_sha256=observed["tokens_sha256"])
    assert (
        prepare(spec)["manifest"]["prompts"]["tokens_sha256"]
        == (observed["tokens_sha256"])
    )

    with pytest.raises(ValueError, match="the spec declares"):
        prepare(write_spec(engine_name="llama.cpp", tokens_sha256="bb"))
    # An engine that cannot report its tokens cannot satisfy a declared hash.
    with pytest.raises(ValueError, match="cannot report the tokens"):
        prepare(write_spec(tokens_sha256="bb"))


def test_an_engine_without_tokenize_has_no_prompt_hash(engine, write_spec, tmp_path):
    engine.answer = answer
    directory = run(write_spec(), tmp_path / "results")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["prompts"]["tokens_sha256"] is None
    assert manifest["prompts"]["render"] == "engine"
    assert records(directory)[0]["prompt"] is None


def test_concurrency_sends_requests_together(engine, write_spec, tmp_path):
    engine.answer = answer
    engine.delay = 0.2
    directory = run(write_spec("one"), tmp_path / "results")
    assert engine.most_in_flight == 1

    directory = run(write_spec("four", concurrency=4, repeats=2), tmp_path / "results")
    assert engine.most_in_flight == 4
    stored = records(directory)
    assert sorted((r["repeat"], r["item"]) for r in stored) == [
        (repeat, item) for repeat in range(2) for item in range(4)
    ]
    assert all(r["correct"] for r in stored)


def test_cold_start_unloads_before_every_request(engine, write_spec, tmp_path):
    engine.answer = answer
    engine.model_path = "/nowhere"
    spec = write_spec(engine_name="ollama", cold_start="true", repeats=2)
    run(spec, tmp_path / "results")
    assert engine.unloads == 8

    with pytest.raises(ValueError, match="cold_start is for Ollama"):
        run(
            write_spec("b", engine_name="llama.cpp", cold_start="true"),
            tmp_path / "results",
        )
    with pytest.raises(ValueError, match="concurrency = 1"):
        run(
            write_spec("c", engine_name="ollama", cold_start="true", concurrency=2),
            tmp_path / "results",
        )
