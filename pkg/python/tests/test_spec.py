import pytest

from hermetic_eval import load_spec, spec_hash, unpinned

SPEC = """
[run]
name = "example"

[engine]
name = "llama.cpp"
version = "9190"

[model]
name = "example-model"
format = "gguf"
sha256 = "aa"

[dataset]
name = "example-set"
sha256 = ""

[settings]
temperature = 0.0
seed = 0
"""


@pytest.fixture
def spec(tmp_path):
    path = tmp_path / "spec.toml"
    path.write_text(SPEC)
    return load_spec(path)


def test_hash_ignores_key_order_and_run_label(spec):
    reordered = dict(reversed(list(spec.items())))
    reordered["run"] = {"name": "another label"}
    assert spec_hash(reordered) == spec_hash(spec)


def test_hash_changes_with_any_declared_value(spec):
    before = spec_hash(spec)
    spec["engine"]["version"] = "9191"
    assert spec_hash(spec) != before


def test_unpinned_lists_empty_hashes(spec):
    assert unpinned(spec) == ["dataset.sha256"]


def test_missing_table_is_an_error(tmp_path):
    path = tmp_path / "spec.toml"
    path.write_text('[engine]\nname = "x"\n')
    with pytest.raises(ValueError, match="model, dataset, settings"):
        load_spec(path)
