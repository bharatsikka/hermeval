# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The checks added after the review's GPU runs found what `check` missed:
vLLM's sampling defaults from generation_config.json, a doubled start
token, and engine.flags that contradict the engine."""

import json

import pytest

from hermeval import machine, parity, preflight

# A Mistral-like template, which writes the start token itself.
WITH_START = (
    "{{ bos_token }}{% for m in messages %}[INST] {{ m.content }} [/INST]{% endfor %}"
)
CHATML = (
    "{% for m in messages %}<|im_start|>{{ m.role }}\n{{ m.content }}<|im_end|>\n"
    "{% endfor %}{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}"
)
# Qwen2.5-1.5B-Instruct's generation_config.json, the sampling part.
QWEN_DEFAULTS = {
    "repetition_penalty": 1.1,
    "temperature": 0.7,
    "top_k": 20,
    "top_p": 0.8,
}


def named(checks, name):
    return [check for check in checks if check.name == name]


@pytest.fixture
def model_directory(tmp_path):
    def make(template=WITH_START, generation=None):
        directory = tmp_path / "model"
        directory.mkdir(exist_ok=True)
        config = {"chat_template": template, "bos_token": "<s>"}
        (directory / "tokenizer_config.json").write_text(json.dumps(config))
        if generation is not None:
            (directory / "generation_config.json").write_text(json.dumps(generation))
        return directory

    return make


def spec_for(write_spec, name="s", render=True, **options):
    return write_spec(
        name,
        prompt_extra='render = "hermeval"' if render else "",
        local_extra='model_path = "model"',
        model_sha256="",
        **options,
    )


# ---- a doubled start token


def test_llama_cpp_adding_a_second_start_token_is_flagged(
    engine, write_spec, model_directory
):
    model_directory()
    engine.start_token = "<s>"
    engine.adds_start = True
    checks = preflight.preflight(spec_for(write_spec, engine_name="llama.cpp"))
    (start,) = named(checks, "start token")
    assert start.status == "warning"
    assert "start with the same token twice (token 1)" in start.message
    assert "add_bos_token=bool:false" in start.fix
    assert "start token" in preflight.missing_for(checks, "hermetic")


def test_one_start_token_is_not_flagged(engine, write_spec, model_directory):
    model_directory()
    engine.start_token = "<s>"
    checks = preflight.preflight(spec_for(write_spec, engine_name="llama.cpp"))
    assert not named(checks, "start token")


def test_ollama_with_a_template_that_writes_the_start_token(
    engine, write_spec, model_directory
):
    model_directory()
    checks = preflight.preflight(spec_for(write_spec, engine_name="ollama"))
    (start,) = named(checks, "start token")
    assert start.status == "warning"
    assert "Ollama cannot report its tokens" in start.message
    assert 'render = "engine"' in start.fix


def test_ollama_with_a_template_without_one(engine, write_spec, model_directory):
    model_directory(template=CHATML)
    checks = preflight.preflight(spec_for(write_spec, "o", engine_name="ollama"))
    assert not named(checks, "start token")


def test_the_run_records_how_many_prompts_repeat_their_start(
    engine, write_spec, model_directory, tmp_path
):
    from hermeval import run

    model_directory()
    engine.start_token = "<s>"
    engine.adds_start = True
    engine.answer = lambda prompt, count: "5"
    directory = run(spec_for(write_spec, engine_name="llama.cpp"), tmp_path / "out")
    found = json.loads((directory / "manifest.json").read_text())["prompts"]
    assert found["repeated_start_tokens"] == found["items"]


# ---- vLLM's sampling defaults from generation_config.json


def test_vllm_applies_the_models_repetition_penalty(
    engine, write_spec, model_directory
):
    model_directory(generation=QWEN_DEFAULTS)
    checks = preflight.preflight(spec_for(write_spec, render=False, engine_name="vllm"))
    hidden = [c for c in named(checks, "hidden defaults") if "vLLM" in c.message]
    (penalty,) = hidden
    assert penalty.status == "warning"
    # Temperature 0: of the file's settings, only the penalty changes answers.
    assert "repetition_penalty 1.1" in penalty.message
    assert "top_k" not in penalty.message
    assert "--generation-config vllm" in penalty.fix
    assert penalty.apply == [("settings", "repetition_penalty", 1.0)]
    assert "hidden defaults" in preflight.missing_for(checks, "hermetic")


def test_vllm_started_with_its_own_defaults(engine, write_spec, model_directory):
    model_directory(generation=QWEN_DEFAULTS)
    spec = spec_for(
        write_spec,
        render=False,
        engine_name="vllm",
        engine_extra='flags = "--generation-config vllm"',
    )
    hidden = named(preflight.preflight(spec), "hidden defaults")
    vllm = [c for c in hidden if "vLLM" in c.message]
    assert [c.status for c in vllm] == ["ok"]
    assert vllm[0].basis == "declared"


def test_a_penalty_set_in_the_spec_overrides_the_file(
    engine, write_spec, model_directory
):
    model_directory(generation=QWEN_DEFAULTS)
    spec = spec_for(
        write_spec,
        render=False,
        engine_name="vllm",
        settings="repetition_penalty = 1.0",
    )
    checks = preflight.preflight(spec)
    assert not any(c.status != "ok" for c in named(checks, "spec"))
    vllm = [
        c for c in named(checks, "hidden defaults") if "generation_config" in c.message
    ]
    assert [c.status for c in vllm] == ["ok"]


def test_sampling_above_temperature_zero_lists_every_default(
    engine, write_spec, model_directory
):
    model_directory(generation=QWEN_DEFAULTS)
    path = write_spec(
        "warm",
        engine_name="vllm",
        local_extra='model_path = "model"',
        model_sha256="",
        settings="top_p = 1.0",
    )
    path.write_text(path.read_text().replace("temperature = 0.0", "temperature = 0.7"))
    (defaults,) = [
        c
        for c in named(preflight.preflight(path), "hidden defaults")
        if "vLLM" in c.message
    ]
    assert "repetition_penalty 1.1" in defaults.message
    assert "top_k 20" in defaults.message
    assert "top_p" not in defaults.message  # the spec sets it
    assert "temperature" not in defaults.message  # likewise


def test_vllm_without_a_readable_file(engine, write_spec):
    checks = preflight.preflight(write_spec(engine_name="vllm"))
    vllm = [c for c in named(checks, "hidden defaults") if "vLLM" in c.message]
    assert [c.status for c in vllm] == ["warning"]
    assert "no local.model_path" in vllm[0].message


def test_a_generation_config_flag_the_command_line_contradicts_blocks(
    engine, write_spec, model_directory, monkeypatch
):
    model_directory(generation=QWEN_DEFAULTS)
    spec = spec_for(
        write_spec,
        render=False,
        engine_name="vllm",
        engine_extra='flags = "--generation-config vllm"',
    )
    for seen, blocked in ((None, True), ("vllm", False)):
        process = {
            "executable": "/nix/store/abc-python3/bin/python3",
            "interpreter": None,
            "nix_store": True,
            "python_module": "vllm",
            "variables": {},
            "generation_config": seen,
        }
        monkeypatch.setattr(machine, "engine_process", lambda endpoint, p=process: p)
        checks = preflight.preflight(spec)
        flags = [c for c in named(checks, "engine flags") if "generation" in c.message]
        assert bool(flags) == blocked
        if blocked:
            assert flags[0].status == "blocked"
            assert "command line has none (auto)" in flags[0].message
            assert preflight.blocked(checks)
        else:
            (ok,) = [c for c in named(checks, "hidden defaults") if "vLLM" in c.message]
            assert ok.status == "ok" and ok.basis == "verified"


def test_the_generation_config_option_is_read_from_the_command_line():
    assert (
        machine._option(
            ["vllm", "serve", "/m", "--generation-config", "vllm"],
            "--generation-config",
        )
        == "vllm"
    )
    assert (
        machine._option(["vllm", "--generation-config=auto"], "--generation-config")
        == "auto"
    )
    assert machine._option(["vllm", "serve"], "--generation-config") is None


# ---- a deterministic mode declared but seen off


def test_vllm_batch_invariance_declared_but_off_blocks(engine, write_spec, monkeypatch):
    process = {
        "executable": "/nix/store/abc-python3/bin/python3",
        "interpreter": None,
        "nix_store": True,
        "python_module": "vllm",
        "variables": {},
        "generation_config": "vllm",
    }
    monkeypatch.setattr(machine, "engine_process", lambda endpoint: process)
    spec = write_spec(
        engine_name="vllm",
        concurrency=8,
        engine_extra='flags = "VLLM_BATCH_INVARIANT=1 --generation-config vllm"',
    )
    checks = preflight.preflight(spec)
    flags = [c for c in named(checks, "engine flags") if "VLLM_BATCH" in c.message]
    assert [c.status for c in flags] == ["blocked"]
    assert preflight.blocked(checks)


# ---- parity with a dataset that holds an item twice


def test_parity_counts_a_repeated_item_once_per_document(tmp_path, monkeypatch):
    from hermeval import metrics
    from hermeval.spec import canonical_json, sha256_text

    docs = [{"q": "same"}, {"q": "same"}, {"q": "other"}]
    keys = [sha256_text(canonical_json(d)) for d in docs]
    records = [
        {"item_sha256": key, "correct": index != 1, "predicted": 0}
        for index, key in enumerate(keys)
    ]
    monkeypatch.setattr(
        metrics,
        "load",
        lambda directory: {"name": "r", "passes": [{"records": records}]},
    )
    samples = tmp_path / "samples.jsonl"
    samples.write_text(
        "".join(
            json.dumps({"doc": d, "acc": 0.0 if i == 1 else 1.0}) + "\n"
            for i, d in enumerate(docs)
        )
    )
    found = parity.compare(tmp_path, samples)
    assert found["matched"] == 3
    assert found["unmatched_items"] == 0 and found["unmatched_samples"] == 0
    assert found["score_harness"] == found["score_hermeval"]
