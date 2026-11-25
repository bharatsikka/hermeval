# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The fifteenth review's issues, from its GPU runs: a start token doubled
on vLLM and SGLang (Z1, Z2), plain prompts on SGLang left unpinned (Z3),
the engine's lock file found from its own environment (Z4), and a second
Ctrl-C (Z5)."""

import json
import signal

import pytest

from hermeval import cli, manifest, preflight, run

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


def spec_for(write_spec, name, engine_name, render="hermeval"):
    return write_spec(
        name,
        engine_name=engine_name,
        prompt_extra=f'render = "{render}"',
        local_extra='model_path = "model"',
        model_sha256="",
    )


def sent_text(engine):
    return [
        r["prompt"]
        for r in engine.requests
        if isinstance(r.get("prompt"), str) and "[INST]" in r["prompt"]
    ]


# ---- Z2: vLLM gets token ids with one start token


def test_vllm_gets_the_prompt_as_tokens_with_one_start_token(
    engine, write_spec, mistral, tmp_path
):
    engine.start_token = "<s>"
    engine.adds_start = True
    engine.answer = lambda prompt, count: "5"
    spec = spec_for(write_spec, "v", "vllm")
    assert not named(preflight.preflight(spec), "start token")
    directory = run(spec, tmp_path / "out")
    found = json.loads((directory / "manifest.json").read_text())["prompts"]
    assert "repeated_start_tokens" not in found
    sent = [r["prompt"] for r in engine.requests if isinstance(r.get("prompt"), list)]
    assert sent and all(p[0] == 1 and p[1] != 1 for p in sent)


# ---- Z1: SGLang is measured, and given the text without the template's


def test_sglang_that_adds_a_start_token_gets_the_text_without_it(
    engine, write_spec, mistral, tmp_path
):
    engine.start_token = "<s>"
    engine.adds_start = True
    engine.answer = lambda prompt, count: "5"
    spec = spec_for(write_spec, "s", "sglang")
    (start,) = named(preflight.preflight(spec), "start token")
    assert start.status == "ok" and "without the template's" in start.message
    engine.requests.clear()
    run(spec, tmp_path / "out")
    texts = sent_text(engine)
    assert texts and not any(t.startswith("<s>") for t in texts)


def test_sglang_that_adds_none_gets_the_text_as_written(
    engine, write_spec, mistral, tmp_path
):
    engine.start_token = "<s>"
    engine.answer = lambda prompt, count: "5"
    spec = spec_for(write_spec, "s", "sglang")
    (start,) = named(preflight.preflight(spec), "start token")
    assert start.status == "ok" and "adds none" in start.message
    engine.requests.clear()
    run(spec, tmp_path / "out")
    texts = sent_text(engine)
    assert texts and all(t.startswith("<s>") for t in texts)


def test_an_unmeasured_start_token_caps_the_level(
    engine, write_spec, mistral, monkeypatch
):
    """When the engine's counts do not say, the start token cannot be
    measured: that is a warning, not a pass."""
    from hermeval import engines

    engine.start_token = "<s>"
    monkeypatch.setattr(engines, "completions_doubles_start", lambda *a: None)
    spec = spec_for(write_spec, "s", "sglang")
    (start,) = named(preflight.preflight(spec), "start token")
    assert start.status == "warning" and "could not measure" in start.message


@pytest.mark.parametrize("adds", [True, False])
def test_any_other_server_is_measured_too(engine, write_spec, mistral, tmp_path, adds):
    """An engine hermeval does not name runs as "hosted": its start token is
    measured the same way, on /v1/completions."""
    engine.start_token = "<s>"
    engine.adds_start = adds
    engine.answer = lambda prompt, count: "5"
    spec = spec_for(write_spec, "h", "hosted")
    (start,) = named(preflight.preflight(spec), "start token")
    assert start.status == "ok" and "the service" in start.message
    engine.requests.clear()
    run(spec, tmp_path / "out")
    texts = sent_text(engine)
    assert texts and all(t.startswith("<s>") != adds for t in texts)


# ---- Z3: plain prompts on an engine that reports no tokens


def test_plain_on_sglang_offers_a_text_pin(engine, write_spec, mistral):
    spec = write_spec("p", engine_name="sglang")
    text = spec.read_text().replace('system = "Answer with a number."\n', "")
    spec.write_text(text.replace('tokens_sha256 = ""', 'render = "plain"'))
    (prompt,) = named(preflight.preflight(spec), "prompt")
    assert "text_sha256" in prompt.fix


# ---- Z4: the lock file beside the engine's own environment


def test_engine_lock_found_from_the_engine_process(tmp_path, monkeypatch):
    install = tmp_path / "hermeval" / "engines" / "vllm"
    install.mkdir(parents=True)
    (install / "uv.lock").write_text("lock")
    elsewhere = tmp_path / "specs"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    assert manifest.engine_lock("vllm", elsewhere) is None
    process = {"interpreter": str(install / ".venv" / "bin" / "python")}
    lock = manifest.engine_lock("vllm", elsewhere, process)
    assert lock and lock["path"] == str(install / "uv.lock")


# ---- Z5: a second Ctrl-C while the stop is reported


def test_ctrl_c_ignores_a_second_one(monkeypatch, capsys):
    def interrupted(arguments):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_main", interrupted)
    before = signal.getsignal(signal.SIGINT)
    try:
        with pytest.raises(SystemExit) as stop:
            cli.main([])
        assert stop.value.code == 130
        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, before)
    assert "stopped" in capsys.readouterr().err
