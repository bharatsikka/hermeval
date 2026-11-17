# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Small hardening from the repository review: the GGUF weights hash from
each tensor's own bytes, the model directory's hash over its model files,
the date a chat template sees, GSM8K's scorer by default, and a precision
named by the file's type."""

import json
import struct
from pathlib import Path

from conftest import write_gguf

from hermeval import gguf, machine, manifest, template
from hermeval import task as tasks
from hermeval.spec import sha256_model_directory, sha256_path


def test_padding_and_trailing_bytes_do_not_change_the_weights_hash(tmp_path):
    tensors = {"a.weight": b"\x01" * 40, "b.weight": b"\x02" * 8}
    first = write_gguf(tmp_path / "one", {"general.name": "m"}, tensors)
    second = tmp_path / "two"
    second.write_bytes(first.read_bytes() + b"\0" * 64)  # bytes after the last tensor
    one, two = gguf.weights_hashes(first), gguf.weights_hashes(second)
    assert one["weights_sha256"] == two["weights_sha256"]
    # The hash of 0.1.3 to 0.3 counted them, and is kept to match old pins.
    assert one["weights_sha256_padded"] != two["weights_sha256_padded"]


def test_an_older_weights_hash_still_verifies():
    served = {"weights_sha256": "new", "weights_sha256_padded": "padded"}
    assert manifest.weights_match({"weights_sha256": "padded"}, served) == (
        "weights_sha256_padded"
    )
    assert manifest.weights_match({"weights_sha256": "new"}, served) == "weights_sha256"


def test_tensor_sizes_come_from_type_and_shape():
    assert gguf.tensor_bytes(1, [4096, 1536]) == 4096 * 1536 * 2  # F16
    assert gguf.tensor_bytes(12, [1536, 256]) == 1536 * 144  # Q4_K: 256 per 144 bytes
    assert gguf.tensor_bytes(99, [8]) is None


def test_a_model_directory_is_hashed_over_its_model_files(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    (model / "model.safetensors").write_bytes(b"weights")
    (model / "config.json").write_text("{}")
    (model / "tokenizer.json").write_text("{}")
    before = sha256_model_directory(model)
    all_files = sha256_path(model)
    (model / "README.md").write_text("downloaded on Tuesday")
    (model / ".cache").mkdir()
    (model / ".cache" / "x.json").write_text("{}")
    assert sha256_model_directory(model) == before
    assert sha256_path(model) != all_files
    (model / "config.json").write_text('{"changed": true}')
    assert sha256_model_directory(model) != before
    # A spec pinned with the older all-files hash still verifies.
    served = {"sha256": "filtered", "sha256_all_files": all_files}
    assert manifest.weights_match({"sha256": all_files}, served) == "sha256_all_files"


def test_a_template_s_date_is_the_pinned_one():
    found = {"template": "{{ strftime_now('%d %b %Y') }} {{ messages[0]['content'] }}"}
    messages = [{"role": "user", "content": "hi"}]
    assert template.render(found, messages, "2026-11-17") == "17 Nov 2026 hi"
    assert template.prints_date(found)
    assert template.prompt_date({"prompt": {"date": "2026-01-02"}}) == "2026-01-02"
    assert not template.prints_date({"template": "{{ messages }}"})


def test_gsm8k_gets_the_gsm8k_scorer_suggested_not_imposed():
    gsm8k = {"dataset": {"name": "gsm8k"}, "prompt": {}, "settings": {}}
    # The default stays, so an old spec keeps its meaning under its hash ...
    assert tasks.from_spec(gsm8k).method == "last_number"
    # ... and the checklist suggests the better scorer.
    assert tasks.suggested_method(gsm8k) == "gsm8k"
    assert (
        tasks.suggested_method({**gsm8k, "scoring": {"method": "last_number"}}) is None
    )
    assert tasks.suggested_method({"dataset": {"name": "arithmetic"}}) is None


def _gguf_with_file_type(path: Path, file_type: int) -> Path:
    write_gguf(path, {"general.name": "m"}, {"a": b"1" * 64, "b": b"2" * 8})
    data = bytearray(path.read_bytes())
    # Add general.file_type (uint32, kind 4) to the metadata.
    tensors, count = struct.unpack_from("<QQ", data, 8)
    key = b"general.file_type"
    entry = struct.pack("<Q", len(key)) + key + struct.pack("<II", 4, file_type)
    struct.pack_into("<QQ", data, 8, tensors, count + 1)
    data[24:24] = entry
    path.write_bytes(bytes(data))
    return path


def test_precision_is_named_by_the_file_type(tmp_path):
    found = machine.weights_precision(_gguf_with_file_type(tmp_path / "m.gguf", 15))
    assert found["main"] == "Q4_K_M" and found["file_type"] == 15
    # Shares by bytes: 64 bytes against 8 of the same type, so one type at 100%.
    assert found["shares"] == {"type 24": 1.0}
    json.dumps(found)
