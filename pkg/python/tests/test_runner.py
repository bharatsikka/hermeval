# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import json

import pytest

from conftest import write_gguf

from hermeval import run
from hermeval.gguf import weights_hash
from hermeval.scoring import last_number
from hermeval.spec import sha256_file, sha256_path

RIGHT = {
    "Question: What is 2 + 3?": "2 + 3 is 5",
    "Question: What is 10 * 100?": "That makes 1,000.",
    "Question: What is 7 - 9?": "-2",
    "Question: What is 1 / 2?": "One half, so 0.50",
}


def records(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_last_number_scoring():
    assert last_number("First 3, then 18.", "work\n#### 18")
    assert last_number("$1,234.00", "#### 1234")
    assert not last_number("no number here", "#### 1")
    assert not last_number("17", "#### 18")


def test_run_stores_responses_scores_and_manifest(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: RIGHT[question]
    directory = run(write_spec(repeats=2), tmp_path / "results")

    stored = records(directory)
    assert [(r["repeat"], r["item"]) for r in stored] == [
        (repeat, item) for repeat in range(2) for item in range(4)
    ]
    assert all(r["correct"] for r in stored)
    assert stored[0]["raw"]["choices"][0]["finish_reason"] == "stop"

    request = engine.requests[0]
    assert request["model"] == "fake-model"
    assert request["messages"][0] == {
        "role": "system",
        "content": "Answer with a number.",
    }
    assert request["temperature"] == 0.0 and request["seed"] == 0
    assert "context_length" not in request

    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["unpinned"] == ["dataset.sha256"]
    assert manifest["hermetic"] is False
    assert manifest["engine_reported"] == {"data": [{"id": "fake-model"}]}
    assert manifest["host"]["python"]
    # From a checkout, the commit hermeval runs from (or None outside git).
    assert (
        manifest["hermeval_revision"] is None
        or len(manifest["hermeval_revision"]) >= 40
    )


def test_manifest_records_the_pinned_environment(
    engine, write_spec, tmp_path, monkeypatch
):
    monkeypatch.setenv("HERMEVAL_NIX_REVISION", "abc123")
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "results")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["environment"] == {"nix_revision": "abc123"}


def test_run_continues_where_it_stopped(engine, write_spec, tmp_path):
    def fail_on_third(question, count):
        if count == 3:
            raise RuntimeError("engine stopped")
        return RIGHT[question]

    engine.answer = fail_on_third
    spec = write_spec()
    with pytest.raises(OSError):
        run(spec, tmp_path / "results")

    engine.answer = lambda question, count: RIGHT[question]
    directory = run(spec, tmp_path / "results")
    assert [r["item"] for r in records(directory)] == [0, 1, 2, 3]
    # Two before the failure, the failed one, then two more: not six.
    assert len(engine.requests) == 5


def test_dataset_hash_is_checked(engine, write_spec, tmp_path):
    with pytest.raises(ValueError, match="the spec declares"):
        run(write_spec(dataset_sha256="bb"), tmp_path / "results")

    actual = sha256_file(tmp_path / "data.jsonl")
    directory = run(write_spec(dataset_sha256=actual), tmp_path / "results")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["unpinned"] == []
    # This engine cannot say which weights it loaded, so not verified.
    assert manifest["model"]["served"]["sha256"] is None
    assert manifest["hermetic"] is False and manifest["level"] == "declared"


def hermetic(engine, write_spec, tmp_path, name, **options):
    dataset = sha256_file(tmp_path / "data.jsonl")
    spec = write_spec(name, dataset_sha256=dataset, **options)
    directory = run(spec, tmp_path / "results")
    return json.loads((directory / "manifest.json").read_text())


def test_llama_cpp_weights_are_hashed_from_the_file_it_loaded(
    engine, write_spec, tmp_path
):
    weights = tmp_path / "model.gguf"
    weights.write_bytes(b"weights")
    engine.model_path = str(weights)
    loaded = sha256_file(weights)

    manifest = hermetic(
        engine, write_spec, tmp_path, "a", engine_name="llama.cpp", model_sha256=loaded
    )
    assert manifest["model"]["served"]["sha256"] == loaded
    assert manifest["model"]["verified"] is True

    # The wrong weights: the run is refused, as `hermeval check` refuses it.
    with pytest.raises(ValueError, match="the spec declares"):
        hermetic(
            engine,
            write_spec,
            tmp_path,
            "b",
            engine_name="llama.cpp",
            model_sha256="aa",
        )


def test_ollama_serves_a_reordered_copy_of_the_same_weights(
    engine, write_spec, tmp_path
):
    metadata = {"general.name": "tiny", "tokenizer.chat_template": "{{ x }}"}
    tensors = {"a.weight": b"\x01" * 40, "b.weight": b"\x02" * 64}
    imported = write_gguf(tmp_path / "model.gguf", metadata, tensors)
    # Ollama's copy: the same entries, in another order, named by its hash.
    copy = write_gguf(
        tmp_path / "copy",
        dict(reversed(metadata.items())),
        dict(reversed(tensors.items())),
    )
    blob = copy.rename(tmp_path / f"sha256-{sha256_file(copy)}")
    assert sha256_file(blob) != sha256_file(imported)
    engine.model_path = str(blob)

    manifest = hermetic(
        engine,
        write_spec,
        tmp_path,
        "a",
        engine_name="ollama",
        model_sha256="",
        model_weights_sha256=weights_hash(imported),
    )
    assert manifest["model"]["served"]["sha256"] == sha256_file(blob)
    assert manifest["model"]["verified"] is True

    # Declaring only the hash of the file that was imported is not enough.
    # The wrong weights: the run is refused, as `hermeval check` refuses it.
    with pytest.raises(ValueError, match="the spec declares"):
        hermetic(
            engine,
            write_spec,
            tmp_path,
            "b",
            engine_name="ollama",
            model_sha256=sha256_file(imported),
        )


def test_weights_hash_ignores_order_and_notices_any_change(tmp_path):
    metadata = {"general.name": "tiny", "other": "value"}
    tensors = {"a.weight": b"\x01" * 40, "b.weight": b"\x02" * 64}
    first = weights_hash(write_gguf(tmp_path / "1", metadata, tensors))

    reordered = write_gguf(
        tmp_path / "2",
        dict(reversed(metadata.items())),
        dict(reversed(tensors.items())),
    )
    assert weights_hash(reordered) == first

    changed_weight = {**tensors, "b.weight": b"\x02" * 63 + b"\x03"}
    assert weights_hash(write_gguf(tmp_path / "3", metadata, changed_weight)) != first
    changed_value = {**metadata, "other": "another"}
    assert weights_hash(write_gguf(tmp_path / "4", changed_value, tensors)) != first

    with pytest.raises(ValueError, match="not a GGUF file"):
        (tmp_path / "5").write_bytes(b"something else")
        weights_hash(tmp_path / "5")


def test_vllm_model_directory_is_hashed_whole(engine, write_spec, tmp_path):
    model = tmp_path / "model"
    (model / "nested").mkdir(parents=True)
    (model / "model.safetensors").write_bytes(b"weights")
    (model / "nested" / "tokenizer.json").write_text("{}")
    engine.root = str(model)
    loaded = sha256_path(model)

    manifest = hermetic(
        engine, write_spec, tmp_path, "a", engine_name="vllm", model_sha256=loaded
    )
    assert manifest["model"]["served"]["source"] == "vllm /v1/models"
    assert manifest["model"]["verified"] is True

    # Any file changing changes the directory's hash.
    (model / "nested" / "tokenizer.json").write_text("{ }")
    assert sha256_path(model) != loaded
    # The wrong weights: the run is refused, as `hermeval check` refuses it.
    with pytest.raises(ValueError, match="the spec declares"):
        hermetic(
            engine, write_spec, tmp_path, "b", engine_name="vllm", model_sha256=loaded
        )

    # A model named only by its hub id cannot be verified.
    engine.root = "some-org/some-model"
    manifest = hermetic(
        engine, write_spec, tmp_path, "c", engine_name="vllm", model_sha256=loaded
    )
    assert manifest["model"]["served"]["sha256"] is None
    assert manifest["hermetic"] is False


def test_a_run_can_be_stopped_and_continued(engine, write_spec, tmp_path):
    import threading

    from hermeval.runner import Stopped

    cancel = threading.Event()
    started = []

    def stop_after_two(stored, total, record):
        if stored == 2:
            cancel.set()

    import time

    # Slow enough that the stop comes before the last question is sent.
    engine.answer = lambda question, count: time.sleep(0.2) or "5"
    spec = write_spec()
    with pytest.raises(Stopped):
        run(
            spec,
            tmp_path / "results",
            progress=stop_after_two,
            cancel=cancel,
            on_start=lambda d, s, n: started.append((s, n)),
        )
    assert started == [(0, 4)]
    directory = next((tmp_path / "results").iterdir())
    # The answer already asked for when the stop came is kept too.
    kept = len(records(directory))
    assert 2 <= kept < 4
    assert not (directory / "summary.json").exists()

    run(spec, tmp_path / "results", on_start=lambda d, s, n: started.append((s, n)))
    assert started[-1] == (kept, 4)
    assert len(records(directory)) == 4
    assert (directory / "summary.json").exists()


def test_sglang_weights_are_read_from_its_model_info(engine, write_spec, tmp_path):
    """SGLang's /v1/models gives only the served name as `root`, as real
    SGLang 0.5.23 does; the directory it loaded comes from /get_model_info."""
    directory = tmp_path / "model"
    directory.mkdir()
    (directory / "config.json").write_text("{}")
    (directory / "model.safetensors").write_bytes(b"weights")
    engine.root = "fake-model"
    engine.sglang_model_path = str(directory)
    loaded = sha256_path(directory)
    manifest = hermetic(
        engine, write_spec, tmp_path, "a", engine_name="sglang", model_sha256=loaded
    )
    assert manifest["model"]["served"]["source"] == "sglang /get_model_info"
    assert manifest["model"]["served"]["sha256"] == loaded
    assert manifest["model"]["verified"] is True
