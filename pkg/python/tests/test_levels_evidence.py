# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The hermetic level's checks ask for evidence, not an installer: exact
GPU names, the processor on a CPU, this flake's own engine build, a
container image by digest, and an environment hermeval runs from."""

import pytest

from hermeval import machine, preflight


def named(checks, name):
    return [c for c in checks if c.name == name]


@pytest.mark.parametrize(
    ("declared", "seen", "matches"),
    [
        ("RTX 4090", "NVIDIA GeForce RTX 4090", True),
        ("RTX 4090", "NVIDIA GeForce RTX 4090 D", False),
        ("A40", "NVIDIA A40", True),
        ("A40", "NVIDIA RTX A400", False),
        ("NVIDIA A40", "NVIDIA A40", True),
    ],
)
def test_gpu_names_match_by_their_last_words(declared, seen, matches):
    assert preflight.gpu_matches(declared, seen) is matches


def _hardware(monkeypatch, cpu="Intel Core i7", features=("avx", "avx2")):
    monkeypatch.setattr(
        preflight,
        "observed_hardware",
        lambda: {"gpus": [], "drivers": [], "cpu": cpu, "cpu_features": list(features)},
    )


def test_on_a_cpu_the_processor_must_be_named(engine, write_spec, monkeypatch):
    _hardware(monkeypatch)
    path = write_spec()
    path.write_text(path.read_text() + "\n[hardware]\ngpu_count = 0\n")
    (found,) = named(preflight.preflight(path), "hardware")
    assert found.status == "warning" and "instruction sets" in found.message
    assert ("hardware", "cpu", "Intel Core i7") in found.apply
    assert ("hardware", "cpu_features", ["avx", "avx2"]) in found.apply


def test_instruction_sets_are_compared_when_declared(engine, write_spec, monkeypatch):
    _hardware(monkeypatch, features=("avx", "avx2"))
    path = write_spec()
    path.write_text(
        path.read_text()
        + '\n[hardware]\ngpu_count = 0\ncpu = "Intel Core i7"\n'
        + 'cpu_features = ["avx", "avx2", "avx512f"]\n'
    )
    (found,) = named(preflight.preflight(path), "hardware")
    assert found.status == "blocked" and "instruction sets" in found.message
    path.write_text(path.read_text().replace(', "avx512f"', ""))
    (found,) = named(preflight.preflight(path), "hardware")
    assert found.status == "ok"


def _process(monkeypatch, executable):
    monkeypatch.setattr(
        machine,
        "engine_process",
        lambda endpoint: {
            "executable": executable,
            "interpreter": None,
            "nix_store": executable.startswith("/nix/store/"),
            "python_module": None,
            "variables": {},
        },
    )
    monkeypatch.setattr(machine, "container_image", lambda endpoint: None)


def test_this_flakes_build_of_the_engine(engine, write_spec, monkeypatch):
    ours = "/nix/store/aaaa-llama-cpp-9190"
    _process(monkeypatch, ours + "/bin/llama-server")
    monkeypatch.setenv("HERMEVAL_NIX_ENGINES", f"{ours} /nix/store/bbbb-ollama-1")
    spec = write_spec(engine_name="llama.cpp")
    (found,) = named(preflight.preflight(spec), "engine build")
    assert found.status == "ok" and "this flake's build" in found.message
    _process(monkeypatch, "/nix/store/cccc-llama-cpp-9190/bin/llama-server")
    (found,) = named(preflight.preflight(spec), "engine build")
    assert found.status == "warning" and "not this shell's build" in found.message


def test_a_container_image_by_digest(engine, write_spec, monkeypatch):
    digest = "vllm/vllm-openai@sha256:" + "a" * 64
    container = {
        "tool": "docker",
        "container": "abc",
        "image": "vllm/vllm-openai:v0.33.0",
        "image_id": "sha256:" + "b" * 64,
        "digests": [digest],
    }
    monkeypatch.setattr(machine, "container_image", lambda endpoint: container)
    monkeypatch.setattr(machine, "engine_process", lambda endpoint: None)
    path = write_spec(engine_name="vllm")
    (found,) = named(preflight.preflight(path), "engine build")
    assert found.status == "warning" and found.apply == [("engine", "image", digest)]
    path.write_text(
        path.read_text().replace("[engine]\n", f'[engine]\nimage = "{digest}"\n', 1)
    )
    (found,) = named(preflight.preflight(path), "engine build")
    assert found.status == "ok" and found.basis == "verified"
    other = "vllm/vllm-openai@sha256:" + "c" * 64
    path.write_text(path.read_text().replace(digest, other))
    (found,) = named(preflight.preflight(path), "engine build")
    assert found.status == "blocked"


def test_installed_packages_are_compared_with_the_lock(tmp_path):
    lock = tmp_path / "uv.lock"
    lock.write_text(
        'version = 1\n[[package]]\nname = "vllm"\nversion = "0.33.0"\n'
        '[[package]]\nname = "Torch"\nversion = "2.9.0"\n'
        '[[package]]\nname = "engine"\nversion = "0"\nsource = { virtual = "." }\n'
    )
    site = tmp_path / ".venv/lib/python3.12/site-packages"
    (site / "vllm-0.33.0.dist-info").mkdir(parents=True)
    (site / "torch-2.9.1.dist-info").mkdir()
    assert machine.lock_mismatches(lock, tmp_path / ".venv") == ["torch 2.9.0 -> 2.9.1"]
    (site / "torch-2.9.1.dist-info").rename(site / "torch-2.9.0.dist-info")
    assert machine.lock_mismatches(lock, tmp_path / ".venv") == []


@pytest.mark.parametrize(
    ("declared", "seen", "matches"),
    [
        (
            "Intel(R) Core(TM) i5-8257U",
            "Intel(R) Core(TM) i5-8257U CPU @ 1.40GHz",
            True,
        ),
        ("i5-8257U", "Intel(R) Core(TM) i5-8257U CPU @ 1.40GHz", False),
        ("Apple M2", "Apple M2 Pro", False),
        ("apple  m2 pro", "Apple M2 Pro", True),
    ],
)
def test_the_processor_matches_by_its_whole_name(declared, seen, matches):
    assert preflight.cpu_matches(declared, seen) is matches


def test_no_temperature_is_a_hidden_default(engine, write_spec):
    path = write_spec()
    path.write_text(path.read_text().replace("temperature = 0.0\n", ""))
    found = [c for c in preflight.preflight(path) if "temperature" in c.message]
    assert found and found[0].status == "warning"
    # Advice only: a temperature is a choice, never filled in.
    assert found[0].apply == []
