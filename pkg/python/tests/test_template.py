# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import json

import pytest
from conftest import write_gguf

from hermeval import preflight, run, template
from hermeval.spec import load_spec, sha256_text

CHATML = (
    "{% for m in messages %}<|im_start|>{{ m.role }}\n{{ m.content }}<|im_end|>\n"
    "{% endfor %}{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}"
)
RENDER = 'render = "hermeval"'


def by_name(checks):
    return {check.name: check for check in checks}


def records(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


@pytest.fixture
def model(tmp_path):
    """A GGUF file whose metadata holds the chat template, as real ones do."""
    return write_gguf(
        tmp_path / "model.gguf",
        {"general.name": "tiny", "tokenizer.chat_template": CHATML},
        {"a.weight": b"\x01" * 32},
    )


def hermeval_spec(write_spec, name="r", prompt_extra=RENDER, **options):
    return write_spec(
        name,
        prompt_extra=prompt_extra,
        local_extra='model_path = "model.gguf"',
        model_sha256="",
        **options,
    )


def expected(question):
    return (
        "<|im_start|>system\nAnswer with a number.<|im_end|>\n"
        f"<|im_start|>user\nQuestion: {question}<|im_end|>\n<|im_start|>assistant\n"
    )


def test_the_template_comes_from_the_model_file(model, write_spec, tmp_path):
    spec = load_spec(hermeval_spec(write_spec))
    found = template.find(spec, tmp_path / "spec.toml")
    assert found["source"].startswith("gguf ")
    assert found["sha256"] == sha256_text(CHATML)
    text = template.render(found, [{"role": "user", "content": "Hi"}])
    assert text == "<|im_start|>user\nHi<|im_end|>\n<|im_start|>assistant\n"


def test_llama_cpp_gets_finished_text(model, engine, write_spec, tmp_path):
    engine.answer = lambda prompt, count: "5"
    spec = hermeval_spec(
        write_spec,
        engine_name="llama.cpp",
        settings="logprobs = true\ntop_logprobs = 3",
    )
    directory = run(spec, tmp_path / "results")
    assert set(engine.paths) == {"/v1/completions"}
    assert engine.requests[0]["prompt"] == expected("What is 2 + 3?")
    assert engine.requests[0]["logprobs"] == 3
    first = records(directory)[0]
    assert first["text"] == "5" and first["correct"] is True
    assert first["prompt"]["text_sha256"] == sha256_text(expected("What is 2 + 3?"))
    assert first["raw"]["choices"][0]["logprobs"]["content"][0]["token"] == "5"
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["prompts"]["render"] == "hermeval"
    assert manifest["prompts"]["template"]["sha256"] == sha256_text(CHATML)
    assert len(manifest["prompts"]["text_sha256"]) == 64


def test_the_older_token_format_is_read(model, engine, write_spec, tmp_path):
    engine.legacy_logprobs = True
    engine.answer = lambda prompt, count: "12"
    spec = hermeval_spec(
        write_spec, engine_name="vllm", settings="logprobs = true\ntop_logprobs = 5"
    )
    first = records(run(spec, tmp_path / "results"))[0]
    tokens = first["raw"]["choices"][0]["logprobs"]["content"]
    assert [t["token"] for t in tokens] == ["1", "2"]
    assert tokens[0]["bytes"] == [49]
    assert tokens[0]["top_logprobs"][0]["token"] == "1"


def test_ollama_gets_finished_text_in_raw_mode(model, engine, write_spec, tmp_path):
    engine.model_path = "/nowhere"
    engine.answer = lambda prompt, count: "It is 5"
    spec = hermeval_spec(
        write_spec,
        engine_name="ollama",
        settings="logprobs = true\ntop_logprobs = 2\nmax_tokens = 64\nstream = true",
        seeds="seeds = [3]",
    )
    directory = run(spec, tmp_path / "results")
    request = engine.requests[0]
    assert set(engine.paths) == {"/api/generate"}
    assert request["raw"] is True and request["stream"] is True
    assert request["options"]["num_predict"] == 64
    assert request["options"]["seed"] == 3
    assert request["top_logprobs"] == 2 and "max_tokens" not in request["options"]
    first = records(directory)[0]
    assert first["text"] == "It is 5" and first["correct"] is True
    assert first["completion_tokens"] == len("It is 5")
    assert first["prompt_tokens"] == len(expected("What is 2 + 3?"))
    assert first["first_token_seconds"] is not None
    assert len(first["raw"]["choices"][0]["logprobs"]["content"]) == len("It is 5")
    assert "context" not in first["raw"]["engine_reply"]


def test_the_template_must_be_found_and_match(model, engine, write_spec, tmp_path):
    no_model = write_spec("a", prompt_extra=RENDER)
    with pytest.raises(ValueError, match="needs the template"):
        run(no_model, tmp_path / "results")
    assert by_name(preflight.preflight(no_model))["prompt"].status == "blocked"

    wrong = hermeval_spec(
        write_spec, "b", prompt_extra=RENDER + '\nchat_template_sha256 = "aa"'
    )
    with pytest.raises(ValueError, match="the spec declares aa"):
        run(wrong, tmp_path / "results")


def test_the_finished_text_can_be_pinned(model, engine, write_spec):
    engine.model_path = "/nowhere"
    spec = hermeval_spec(write_spec, engine_name="ollama")
    checks = by_name(preflight.preflight(spec))
    assert checks["chat template"].status == "ok"
    ((table, key, value),) = checks["prompt"].apply
    assert (table, key) == ("prompt", "text_sha256")

    pinned = hermeval_spec(
        write_spec,
        "p",
        engine_name="ollama",
        prompt_extra=f'{RENDER}\ntext_sha256 = "{value}"',
    )
    assert by_name(preflight.preflight(pinned))["prompt"].status == "ok"


def test_a_template_cannot_reach_python():
    found = {"template": "{{ ().__class__.__base__.__subclasses__() }}"}
    with pytest.raises(ValueError, match="the chat template failed"):
        template.render(found, [{"role": "user", "content": "x"}])
    found = {"template": "{{ raise_exception('no system role') }}"}
    with pytest.raises(ValueError, match="no system role"):
        template.render(found, [{"role": "user", "content": "x"}])


def test_a_template_that_reads_content_as_parts():
    """Gemma 3's template reads a system message's content as a list of
    parts; the same messages in that form render."""
    from hermeval import template

    gemma = (
        "{{ bos_token }}{%- if messages[0]['role'] == 'system' -%}"
        "{%- set prefix = messages[0]['content'][0]['text'] + '\n\n' -%}"
        "{%- set rest = messages[1:] -%}{%- else -%}{%- set prefix = '' -%}"
        "{%- set rest = messages -%}{%- endif -%}"
        "{%- for m in rest -%}<start_of_turn>{{ m['role'] }}\n"
        "{{ prefix if loop.first else '' }}"
        "{%- if m['content'] is string -%}{{ m['content'] }}"
        "{%- else -%}{%- for p in m['content'] -%}{{ p['text'] }}{%- endfor -%}"
        "{%- endif -%}<end_of_turn>\n{%- endfor -%}<start_of_turn>model\n"
    )
    text = template.render(
        {"template": gemma, "bos_token": "<bos>"},
        [{"role": "system", "content": "Solve."}, {"role": "user", "content": "2+2?"}],
    )
    # The system message opens the first user turn, as Gemma does it.
    assert text.startswith("<bos><start_of_turn>user\nSolve.\n\n2+2?<end_of_turn>")
    assert text.endswith("<start_of_turn>model")
