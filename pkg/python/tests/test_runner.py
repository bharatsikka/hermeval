import json

import pytest

from hermetic_eval import run
from hermetic_eval.scoring import last_number
from hermetic_eval.spec import sha256_file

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
    # This engine cannot say which weights it loaded, so still not hermetic.
    assert manifest["model"]["served"]["sha256"] is None
    assert manifest["hermetic"] is False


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
    assert manifest["hermetic"] is True

    manifest = hermetic(
        engine, write_spec, tmp_path, "b", engine_name="llama.cpp", model_sha256="aa"
    )
    assert manifest["hermetic"] is False


def test_ollama_weights_are_the_blob_it_serves(engine, write_spec, tmp_path):
    blob = "9" * 64
    engine.model_path = f"/store/blobs/sha256-{blob}"
    manifest = hermetic(
        engine, write_spec, tmp_path, "a", engine_name="ollama", model_sha256=blob
    )
    assert manifest["model"]["served"] == {
        "source": "ollama /api/show",
        "sha256": blob,
    }
    assert manifest["hermetic"] is True

    # Declaring the hash of the file that was imported is not enough.
    manifest = hermetic(
        engine, write_spec, tmp_path, "b", engine_name="ollama", model_sha256="aa"
    )
    assert manifest["hermetic"] is False
