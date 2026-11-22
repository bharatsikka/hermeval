# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The weights check cannot be fooled by a file of the same name: a
relative path the engine reports is not resolved here, a remote engine's
file is not read here, and what the engine says about its model must agree
with the file hashed."""

import pytest
from conftest import write_gguf

from hermeval import machine, manifest, preflight, run
from hermeval.gguf import weights_hash


def weights_checks(spec):
    checks = preflight.preflight(spec)
    return [c for c in checks if c.name == "weights"], checks


def test_a_decoy_with_the_same_relative_name_is_not_verified(
    engine, write_spec, tmp_path, monkeypatch
):
    """The repository review's case: the engine was started with
    `-m model.gguf` in another folder; hermeval's folder holds a different
    file of that name, whose hash the spec pins."""
    decoy = write_gguf(tmp_path / "model.gguf", {"general.name": "decoy"}, {"a": b"1"})
    monkeypatch.chdir(tmp_path)
    engine.model_path = "model.gguf"
    spec = write_spec(
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256=weights_hash(decoy),
    )
    (weights,), checks = weights_checks(spec)
    assert weights.status == "warning"
    assert "relative path" in weights.message
    assert "absolute path" in weights.fix
    assert preflight.level(checks) == "declared"


def test_a_file_that_is_not_the_served_model_blocks(engine, write_spec, tmp_path):
    decoy = write_gguf(
        tmp_path / "decoy.gguf", {"general.name": "decoy"}, {"a": b"1" * 8}
    )
    engine.model_path = str(decoy)
    # llama.cpp says what it serves: a 494-million-parameter model.
    engine.card_extra = {"meta": {"n_params": 494032768, "n_vocab": 151936}}
    spec = write_spec(
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256=weights_hash(decoy),
    )
    (weights,), checks = weights_checks(spec)
    assert weights.status == "blocked"
    assert "not the model the engine serves" in weights.message
    assert "n_params: the engine reports 494032768, the file has 8" in weights.message
    assert preflight.blocked(checks)


def test_a_file_that_agrees_with_the_engine_is_verified(engine, write_spec, tmp_path):
    weights = write_gguf(tmp_path / "m.gguf", {"general.name": "m"}, {"a": b"1" * 8})
    engine.model_path = str(weights)
    engine.card_extra = {"meta": {"n_params": 8}}
    spec = write_spec(
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256=weights_hash(weights),
    )
    (check,), _ = weights_checks(spec)
    assert check.status == "ok"


def test_ollama_model_info_is_compared_with_the_blob(engine, write_spec, tmp_path):
    blob = write_gguf(
        tmp_path / ("sha256-" + "0" * 64),
        {"general.architecture": "qwen2"},
        {"a": b"1" * 4},
    )
    engine.model_path = str(blob)
    engine.show_extra = {
        "model_info": {"general.architecture": "qwen2", "general.parameter_count": 7}
    }
    spec = write_spec(
        engine_name="ollama", model_sha256="", model_weights_sha256=weights_hash(blob)
    )
    (check,), _ = weights_checks(spec)
    assert check.status == "blocked" and "n_params" in check.message


def test_a_remote_engine_s_file_is_not_read_here(tmp_path, monkeypatch):
    local = write_gguf(tmp_path / "m.gguf", {"general.name": "m"}, {"a": b"1"})
    monkeypatch.setattr(
        manifest, "_get_json", lambda url, body=None: {"model_path": str(local)}
    )
    served = manifest.served_model("http://10.1.2.3:8080/v1", "llama.cpp", "m")
    assert served["sha256"] is None and "another machine" in served["error"]
    assert not manifest.model_verified({"sha256": "x"}, served)


@pytest.mark.parametrize(
    ("endpoint", "local"),
    [
        ("http://127.0.0.1:8080/v1", True),
        ("http://localhost:11434/v1", True),
        ("http://[::1]:8000/v1", True),
        ("http://gpu-box:8000/v1", False),
        ("https://api.example.com/v1", False),
    ],
)
def test_which_endpoints_are_local(endpoint, local):
    assert machine.is_local(endpoint) is local


def test_a_mismatch_also_makes_the_manifest_unverified():
    served = {
        "sha256": "a",
        "mismatch": ["n_params: the engine reports 1, the file has 2"],
    }
    assert not manifest.model_verified({"sha256": "a"}, served)
    assert manifest.model_verified({"sha256": "a"}, {"sha256": "a"})


def test_two_quantisations_of_one_model_differ_in_size(engine, write_spec, tmp_path):
    """The same architecture in another quantisation has the same parameter
    count; llama.cpp's meta.size (its tensors' bytes) tells them apart."""
    weights = write_gguf(tmp_path / "m.gguf", {"general.name": "m"}, {"a": b"1" * 8})
    engine.model_path = str(weights)
    engine.card_extra = {"meta": {"n_params": 8, "size": 4}}
    spec = write_spec(
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256=weights_hash(weights),
    )
    (check,), _ = weights_checks(spec)
    assert check.status == "blocked"
    assert "size: the engine reports 4, the file has 8" in check.message


def test_run_accepts_a_model_directory_pinned_as_check_suggests(
    engine, write_spec, tmp_path
):
    """A download folder keeps a cache (huggingface-cli's .cache/, a git
    clone's .git/ and README): `run` hashes a directory as `check` and
    `hermeval weights` do, by its model files, so the pin they give runs."""
    from hermeval.spec import sha256_model_directory, sha256_path

    folder = tmp_path / "model"
    (folder / ".cache" / "huggingface").mkdir(parents=True)
    header = b'{"w":{"dtype":"BF16","shape":[2],"data_offsets":[0,4]}}'
    (folder / "model.safetensors").write_bytes(
        len(header).to_bytes(8, "little") + header + b"\0" * 4
    )
    (folder / "config.json").write_text("{}")
    (folder / "README.md").write_text("a card")
    (folder / ".cache" / "huggingface" / "download.lock").write_text("x")
    pin = sha256_model_directory(folder)
    assert pin != sha256_path(folder)
    engine.answer = lambda question, count: "5"
    spec = write_spec(local_extra='model_path = "model"', model_sha256=pin)
    assert run(spec, tmp_path / "r").is_dir()
    # A pin made before 0.4.0, over every file, still runs.
    old = write_spec("old", local_extra='model_path = "model"',
                     model_sha256=sha256_path(folder))  # fmt: skip
    assert run(old, tmp_path / "r").is_dir()
    # Another model is refused.
    (folder / "model.safetensors").write_bytes(
        len(header).to_bytes(8, "little") + header + b"\1" * 4
    )
    with pytest.raises(ValueError, match="model directory has sha256"):
        run(spec, tmp_path / "r2")
