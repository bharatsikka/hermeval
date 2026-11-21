# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import tomllib

from conftest import write_gguf

from hermeval import preflight
from hermeval.gguf import weights_hash
from hermeval.spec import dump_spec, load_spec, sha256_file


def by_name(checks):
    """The checks' statuses by name (the last one, where a name repeats)."""
    return {check.name: check for check in checks}


def test_a_spec_with_nothing_pinned_says_what_to_add(engine, write_spec, tmp_path):
    weights = write_gguf(tmp_path / "model.gguf", {"general.name": "tiny"}, {"a": b"1"})
    engine.model_path = str(weights)
    spec = write_spec(engine_name="llama.cpp", model_sha256="")
    checks = by_name(preflight.preflight(spec))

    assert checks["spec"].status == "ok"
    assert checks["engine"].status == "ok"
    assert checks["dataset"].status == "warning"
    assert sha256_file(tmp_path / "data.jsonl") in checks["dataset"].fix
    assert checks["weights"].status == "warning"
    assert f'weights_sha256 = "{weights_hash(weights)}"' in checks["weights"].fix
    assert checks["prompt"].status == "warning"
    assert "tokens_sha256 = " in checks["prompt"].fix
    assert "cache_prompt = false" in checks["repeatability"].fix
    assert not preflight.blocked(list(checks.values()))
    assert not preflight.hermetic(list(checks.values()))


def test_following_the_fixes_makes_the_spec_hermetic(engine, write_spec, tmp_path):
    weights = write_gguf(tmp_path / "model.gguf", {"general.name": "tiny"}, {"a": b"1"})
    engine.model_path = str(weights)
    first = by_name(
        preflight.preflight(write_spec(engine_name="llama.cpp", model_sha256=""))
    )
    tokens = first["prompt"].fix.split('"')[1]

    spec = write_spec(
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256=weights_hash(weights),
        dataset_sha256=sha256_file(tmp_path / "data.jsonl"),
        tokens_sha256=tokens,
    )
    checks = preflight.preflight(spec)
    named = by_name(checks)
    assert [named[n].status for n in ("dataset", "weights", "prompt")] == ["ok"] * 3
    assert preflight.level(checks) == "verified"


def test_mismatches_block_the_run(engine, write_spec, tmp_path):
    weights = write_gguf(tmp_path / "model.gguf", {"general.name": "tiny"}, {"a": b"1"})
    engine.model_path = str(weights)
    spec = write_spec(
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256="aa",
        dataset_sha256="bb",
        tokens_sha256="cc",
    )
    checks = preflight.preflight(spec)
    named = by_name(checks)
    assert [named[n].status for n in ("dataset", "weights", "prompt")] == [
        "blocked"
    ] * 3
    assert preflight.blocked(checks)


def test_an_engine_that_is_not_running_says_how_to_start_it(engine, write_spec):
    spec = write_spec(engine_name="ollama")
    engine.server.shutdown()
    engine.server.server_close()
    checks = by_name(preflight.preflight(spec))
    assert checks["engine"].status == "blocked"
    assert "ollama serve" in checks["engine"].fix
    # Checks that need the engine are left out, not reported as failures.
    assert "weights" not in checks and "prompt" not in checks


def test_engine_specific_advice(engine, write_spec, tmp_path):
    engine.model_path = "/nowhere"
    ollama = by_name(preflight.preflight(write_spec("a", engine_name="ollama")))
    assert "cold_start = true" in ollama["repeatability"].fix

    vllm = by_name(
        preflight.preflight(write_spec("b", engine_name="vllm", concurrency=8))
    )
    assert "VLLM_BATCH_INVARIANT=1" in vllm["repeatability"].fix

    wrong = by_name(
        preflight.preflight(write_spec("c", engine_name="llama.cpp", cold_start="true"))
    )
    assert wrong["repeatability"].status == "blocked"


def test_a_broken_spec_file(tmp_path):
    assert preflight.preflight(tmp_path / "none.toml")[0].status == "blocked"
    path = tmp_path / "spec.toml"
    path.write_text('[engine]\nname = "llama.cpp"\n')
    (check,) = preflight.preflight(path)
    assert check.status == "blocked"
    assert "model" in check.message and "local.endpoint" in check.message


def test_wrong_dataset_fields(engine, write_spec, tmp_path):
    (tmp_path / "data.jsonl").write_text('{"prompt": "x", "target": "1"}\n')
    checks = by_name(preflight.preflight(write_spec()))
    assert checks["dataset format"].status == "blocked"
    assert "question_field" in checks["dataset format"].fix


def test_environment_check(engine, write_spec, monkeypatch):
    monkeypatch.delenv("HERMEVAL_NIX_REVISION", raising=False)
    checks = by_name(preflight.preflight(write_spec()))
    assert "nix develop" in checks["environment"].fix
    monkeypatch.setenv("HERMEVAL_NIX_REVISION", "0123456789abcdef")
    # The variable alone is not enough: hermeval must run from the store.
    monkeypatch.setattr(preflight, "runs_from_store", lambda: False)
    checks = by_name(preflight.preflight(write_spec()))
    assert checks["environment"].status == "warning"
    assert "not from the Nix" in checks["environment"].message
    monkeypatch.setattr(preflight, "runs_from_store", lambda: True)
    checks = by_name(preflight.preflight(write_spec()))
    assert checks["environment"].status == "ok"


def test_dump_spec_round_trips(write_spec):
    spec = load_spec(write_spec(repeats=3))
    spec["engine"]["flags"] = '-c 4096 "quoted"'
    assert tomllib.loads(dump_spec(spec)) == spec
