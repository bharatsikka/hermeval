# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import pytest

from hermeval import load_spec, spec_hash, unpinned


def test_hash_ignores_key_order_labels_and_local_paths(write_spec):
    spec = load_spec(write_spec())
    reordered = dict(reversed(list(spec.items())))
    reordered["run"] = {"name": "another label"}
    reordered["local"] = {"endpoint": "http://elsewhere/v1"}
    assert spec_hash(reordered) == spec_hash(spec)


def test_hash_changes_with_any_declared_value(write_spec):
    spec = load_spec(write_spec())
    before = spec_hash(spec)
    spec["engine"]["version"] = "2"
    assert spec_hash(spec) != before


def test_unpinned_lists_empty_hashes(write_spec):
    assert unpinned(load_spec(write_spec())) == ["dataset.sha256"]
    spec = load_spec(write_spec(model_sha256=""))
    assert unpinned(spec) == ["model.sha256 or model.weights_sha256", "dataset.sha256"]
    spec = load_spec(write_spec(model_sha256="", model_weights_sha256="bb"))
    assert unpinned(spec) == ["dataset.sha256"]


def test_missing_table_is_an_error(tmp_path):
    path = tmp_path / "spec.toml"
    path.write_text('[engine]\nname = "x"\n')
    with pytest.raises(ValueError, match="model, dataset, prompt, settings"):
        load_spec(path)


def test_a_hash_field_refuses_a_path():
    """A model's location pasted into its hash field is caught, with where
    it belongs."""
    from hermeval.spec import problems

    errors, _ = problems(
        {"model": {"sha256": "/Users/someone/.ollama/models/blobs/sha256-7cd4"}}
    )
    assert any("model.sha256 must be a sha256" in e and "local.model_path" in e
               for e in errors), errors  # fmt: skip
    assert not problems({"model": {"weights_sha256": "f7b3" * 16}})[0]
