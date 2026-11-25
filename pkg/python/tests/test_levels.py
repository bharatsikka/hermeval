# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The levels a run reaches (declared, verified, hermetic, reproduced) and
the checks that decide them: hardware, the engine's build, deterministic
modes, precision."""

import json
import tomllib
import re
import struct
from pathlib import Path

import pytest
from conftest import write_gguf

from hermeval import machine, manifest, metrics, preflight, report, run


def by_name(checks):
    found = {}
    for check in checks:
        found.setdefault(check.name, []).append(check)
    return found


# ---- the machine


def test_weights_precision_is_read_from_the_files(tmp_path):
    gguf = write_gguf(tmp_path / "m.gguf", {"general.name": "x"}, {"a": b"1" * 8})
    found = machine.weights_precision(gguf)
    assert found["source"] == "gguf" and found["shares"] == {"type 24": 1.0}

    directory = tmp_path / "model"
    directory.mkdir()
    header = json.dumps(
        {
            "__metadata__": {"format": "pt"},
            "a": {"dtype": "BF16", "shape": [4, 4], "data_offsets": [0, 32]},
            "b": {"dtype": "F32", "shape": [16], "data_offsets": [32, 96]},
        }
    ).encode()
    (directory / "model.safetensors").write_bytes(
        struct.pack("<Q", len(header)) + header + b"\0" * 96
    )
    found = machine.weights_precision(directory)
    assert found == {
        "source": "safetensors",
        "main": "BF16",
        "shares": {"BF16": 0.5, "F32": 0.5},
    }
    assert machine.weights_precision(tmp_path / "nothing") is None
    (tmp_path / "broken.gguf").write_bytes(b"GGUF\x03")
    assert machine.weights_precision(tmp_path / "broken.gguf") is None


def test_the_machine_describes_itself_without_naming_itself(tmp_path):
    assert re.fullmatch(r"[0-9a-f]{16}", machine.fingerprint())
    assert machine.fingerprint() == machine.fingerprint()
    memory = machine.memory_mib()
    assert memory is None or memory > 0
    storage = machine.storage(tmp_path)
    assert storage is None or storage["filesystem"]


def test_only_the_listed_environment_variables_are_read(monkeypatch, tmp_path):
    environ = tmp_path / "environ"
    environ.write_bytes(b"VLLM_BATCH_INVARIANT=1\0SECRET_KEY=abc\0HOME=/x\0")
    original = Path.read_bytes
    monkeypatch.setattr(
        Path,
        "read_bytes",
        lambda self: (
            original(environ) if str(self) == "/proc/7/environ" else original(self)
        ),
    )
    assert machine.engine_variables(7) == {"VLLM_BATCH_INVARIANT": "1"}


def test_an_engine_elsewhere_has_no_process_here():
    assert machine.engine_process("https://api.example.com/v1") is None
    assert machine.listening_pid("http://10.1.2.3:8000/v1") is None


# ---- the checks


def test_hardware_unpinned_is_a_warning_with_the_values_to_pin(
    engine, write_spec, monkeypatch
):
    monkeypatch.setattr(
        preflight,
        "observed_hardware",
        lambda: {
            "gpus": ["NVIDIA GeForce RTX 4090"],
            "drivers": ["595.91.07"],
            "cpu": "x",
        },
    )
    checks = by_name(preflight.preflight(write_spec()))
    (hardware,) = checks["hardware"]
    assert hardware.status == "warning"
    assert ("hardware", "gpu", "NVIDIA GeForce RTX 4090") in hardware.apply
    assert ("hardware", "gpu_count", 1) in hardware.apply


def test_hardware_pinned_is_checked(engine, write_spec, monkeypatch):
    monkeypatch.setattr(
        preflight,
        "observed_hardware",
        lambda: {
            "gpus": ["NVIDIA GeForce RTX 4090"],
            "drivers": ["595.91.07"],
            "cpu": "x",
        },
    )
    spec = write_spec()
    text = spec.read_text()
    spec.write_text(text + '\n[hardware]\ngpu = "RTX 4090"\ngpu_count = 1\n')
    (hardware,) = by_name(preflight.preflight(spec))["hardware"]
    assert hardware.status == "ok" and hardware.basis == "verified"

    spec.write_text(text + '\n[hardware]\ngpu = "H100"\ngpu_count = 2\n')
    checks = preflight.preflight(spec)
    (hardware,) = by_name(checks)["hardware"]
    assert hardware.status == "blocked" and "not H100" in hardware.message
    assert "2" in hardware.message and preflight.level(checks) is None


def test_the_engine_build_is_identified_from_its_process(
    engine, write_spec, monkeypatch
):
    spec = write_spec(engine_name="llama.cpp")
    for process, status in (
        (None, "warning"),
        ({"executable": "/usr/local/bin/llama-server", "nix_store": False}, "warning"),
        (
            {
                "executable": "/nix/store/abc-llama-cpp-9190/bin/llama-server",
                "nix_store": True,
            },
            "ok",
        ),
    ):
        monkeypatch.setattr(machine, "engine_process", lambda endpoint, p=process: p)
        (build,) = by_name(preflight.preflight(spec))["engine build"]
        assert build.status == status
    assert "/nix/store/abc-llama-cpp-9190" in build.message


def test_a_python_engine_is_identified_by_the_environment_it_started_from(
    engine, write_spec, monkeypatch, tmp_path
):
    # As found on a GPU machine: the process's executable is the Python from
    # the Nix store that the uv environment links to; argv[0] is the
    # environment's own bin/python. Only the environment pins the engine.
    lock = tmp_path / "engines" / "vllm" / "uv.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("")
    monkeypatch.setattr(
        manifest,
        "engine_lock",
        lambda name, start, process=None: {"path": str(lock), "sha256": "a" * 64},
    )
    spec = write_spec(engine_name="vllm")
    nix_python = "/nix/store/abc-python3-3.12.14/bin/python3.12"
    for interpreter, status, words in (
        (str(lock.parent / ".venv" / "bin" / "python"), "ok", "vllm/uv.lock"),
        ("/home/someone/env/bin/python", "warning", "/home/someone/env/bin/python"),
        ("/nix/store/def-python3-env/bin/python3", "ok", "/nix/store/def-python3-env"),
        (None, "ok", "/nix/store/abc-python3-3.12.14"),
    ):
        process = {
            "executable": nix_python,
            "interpreter": interpreter,
            "nix_store": True,
        }
        monkeypatch.setattr(machine, "engine_process", lambda endpoint, p=process: p)
        (build,) = by_name(preflight.preflight(spec))["engine build"]
        assert build.status == status, interpreter
        assert words in build.message


def test_the_interpreter_is_argv0_as_started(monkeypatch):
    monkeypatch.setattr(machine, "listening_pid", lambda endpoint: 7)
    monkeypatch.setattr(
        machine, "executable", lambda pid: "/nix/store/x-python3/bin/python3.12"
    )
    monkeypatch.setattr(
        machine,
        "command_line",
        lambda pid: [
            "/w/engines/sglang/.venv/bin/python",
            "-m",
            "sglang.launch_server",
        ],
    )
    monkeypatch.setattr(machine, "engine_variables", lambda pid: {})
    found = machine.engine_process("http://127.0.0.1:30000/v1")
    assert found["interpreter"] == "/w/engines/sglang/.venv/bin/python"
    assert found["python_module"] == "sglang.launch_server"
    monkeypatch.setattr(
        machine, "command_line", lambda pid: ["llama-server", "-m", "x"]
    )
    assert machine.engine_process("http://127.0.0.1:8080/v1")["interpreter"] is None


def test_sglang_deterministic_mode_is_read_from_the_engine(engine, write_spec):
    spec = write_spec(engine_name="sglang", concurrency=4)
    found = {"reported": {"enable_deterministic_inference": True}}
    assert preflight.deterministic_mode(
        preflight.tomllib.loads(spec.read_text()), found
    ) == (True, "verified")
    # Declared in engine.flags but off in the engine: off, and verified so.
    declared = write_spec(
        "b",
        engine_name="sglang",
        concurrency=4,
        engine_extra='flags = "--enable-deterministic-inference"',
    )
    loaded = preflight.tomllib.loads(declared.read_text())
    off = {"reported": {"enable_deterministic_inference": False}}
    assert preflight.deterministic_mode(loaded, off) == (False, "verified")
    # Nothing reported: taken from engine.flags, as declared.
    assert preflight.deterministic_mode(loaded, {}) == (True, "declared")


def test_vllm_batch_invariance_is_read_from_its_process(engine, write_spec):
    spec = preflight.tomllib.loads(
        write_spec(engine_name="vllm", concurrency=4).read_text()
    )
    process = {"variables": {"VLLM_BATCH_INVARIANT": "1"}}
    assert preflight.deterministic_mode(spec, None, process) == (True, "verified")
    assert preflight.deterministic_mode(spec, None, {"variables": {}}) == (
        False,
        "verified",
    )
    assert preflight.deterministic_mode(spec, None, {"variables": None}) == (
        False,
        "declared",
    )


def test_a_declared_deterministic_mode_is_said_to_be_declared(
    engine, write_spec, monkeypatch
):
    monkeypatch.setattr(machine, "engine_process", lambda endpoint: None)
    spec = write_spec(
        engine_name="sglang",
        concurrency=4,
        engine_extra='flags = "--enable-deterministic-inference"',
    )
    checks = preflight.preflight(spec)
    (mode,) = by_name(checks)["deterministic mode"]
    assert mode.basis == "declared" and "declared, not verified" in mode.message
    assert "deterministic mode" in preflight.missing_for(checks, "hermetic")


def test_the_weights_precision_shows_in_the_checklist(engine, write_spec, tmp_path):
    weights = write_gguf(tmp_path / "model.gguf", {"general.name": "x"}, {"a": b"1"})
    spec = write_spec(local_extra='model_path = "model.gguf"')
    (precision,) = by_name(preflight.preflight(spec))["precision"]
    assert precision.status == "ok" and "read from the model file" in precision.message
    assert weights.exists()


# ---- levels of finished runs


def _passes(texts_by_pass):
    return {
        "manifest": {"level": "hermetic"},
        "passes": [
            {"seed": None, "repeat": r, "records": [{"text": t} for t in texts]}
            for r, texts in enumerate(texts_by_pass)
        ],
    }


def test_hermetic_needs_repeats_that_agree():
    assert metrics.final_level(_passes([["a", "b"], ["a", "b"]])) == ("hermetic", None)
    level, reason = metrics.final_level(_passes([["a", "b"]]))
    assert level == "verified" and "not seen to repeat" in reason
    level, reason = metrics.final_level(_passes([["a", "b"], ["a", "c"]]))
    assert level == "verified" and "changed" in reason
    assert metrics.final_level({"manifest": {}, "passes": []}) == (None, None)
    verified = {"manifest": {"level": "verified"}, "passes": []}
    assert metrics.final_level(verified) == ("verified", None)


def _as_hermetic(directory, machine_id, gpus=None):
    path = directory / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest.update(level="hermetic", hermetic=True, machine=machine_id)
    if gpus is not None:
        manifest["gpus"] = gpus
    path.write_text(json.dumps(manifest))


def test_report_awards_reproduced_to_identical_answers_on_another_machine(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "5"
    spec = write_spec(repeats=2)
    first = run(spec, tmp_path / "one")
    second = run(spec, tmp_path / "two")
    _as_hermetic(first, "aaaa", ["NVIDIA GeForce RTX 4090, 595.91.07, 24564 MiB"])
    _as_hermetic(second, "bbbb", ["NVIDIA GeForce RTX 4090, 595.112.07, 24564 MiB"])
    found = report.analyse([first, second])
    one, two = found["runs"]
    assert one["level"] == two["level"] == "reproduced"
    assert one["reproduced_with"] == [two["name"]]
    assert two["hardware_differs"] is True
    text = report.table([first, second])
    assert "is reproduced: the same spec on another machine" in text
    assert "driver 595.112.07" in text
    assert "Different hardware from the baseline" in text

    # The same machine twice is not a reproduction.
    _as_hermetic(second, "aaaa")
    one, two = report.analyse([first, second])["runs"]
    assert one["level"] == two["level"] == "hermetic"


def test_reproduced_on_other_hardware_with_its_own_hardware_table(
    engine, write_spec, tmp_path
):
    # The same evaluation on an A40 and an RTX 4090: each spec pins its own
    # GPU, so their hashes differ only in [hardware], which a reproduction
    # leaves out. It is the strongest kind.
    engine.answer = lambda question, count: "5"
    spec = write_spec(repeats=2)
    a40 = tmp_path / "a40.toml"
    a40.write_text(spec.read_text() + '\n[hardware]\ngpu = "A40"\ngpu_count = 1\n')
    ada = tmp_path / "ada.toml"
    ada.write_text(spec.read_text() + '\n[hardware]\ngpu = "RTX 4090"\ngpu_count = 1\n')
    first = run(spec, tmp_path / "one")
    second = run(spec, tmp_path / "two")
    for directory, path, machine_id, gpu in (
        (first, a40, "aaaa", "NVIDIA A40, 595.91.07, 46068 MiB"),
        (second, ada, "bbbb", "NVIDIA GeForce RTX 4090, 595.91.07, 24564 MiB"),
    ):
        _as_hermetic(directory, machine_id, [gpu])
        manifest = json.loads((directory / "manifest.json").read_text())
        manifest["spec"]["hardware"] = tomllib.loads(path.read_text())["hardware"]
        manifest["spec_hash"] = machine_id  # the hashes differ
        (directory / "manifest.json").write_text(json.dumps(manifest))
    one, two = report.analyse([first, second])["runs"]
    assert one["level"] == two["level"] == "reproduced"
    assert one["reproduced_on"] == (
        "other hardware (NVIDIA A40 and NVIDIA GeForce RTX 4090)"
    )


def test_answers_that_differ_are_not_reproduced(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    spec = write_spec(repeats=2)
    first = run(spec, tmp_path / "one")
    engine.answer = lambda question, count: "6"
    second = run(spec, tmp_path / "two")
    _as_hermetic(first, "aaaa")
    _as_hermetic(second, "bbbb")
    one, two = report.analyse([first, second])["runs"]
    assert one["level"] == two["level"] == "hermetic"


def test_runs_from_before_levels_show_what_hermetic_meant(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "r")
    path = directory / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest.pop("level")
    manifest["hermetic"] = True
    path.write_text(json.dumps(manifest))
    (one,) = report.analyse([directory])["runs"]
    assert one["level"] is None and one["hermetic"] is True
    assert "inputs verified (0.3)" in report.table([directory])


def test_a_run_records_its_level_and_the_machine(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "r")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["level"] == "declared" and manifest["hermetic"] is False
    assert manifest["checklist"]["level"] == "declared"
    assert re.fullmatch(r"[0-9a-f]{16}", manifest["machine"])
    assert "memory_mib" in manifest["host"]
    summary = json.loads((directory / "summary.json").read_text())
    assert summary["level"] == "declared"


@pytest.mark.parametrize("name", ["hardware", "engine build", "environment", "repeats"])
def test_each_hermetic_need_is_named_when_missing(name):
    checks = [
        preflight.Check(n, "ok", "")
        for n in (
            "dataset",
            "weights",
            "prompt",
            "hardware",
            "engine build",
            "environment",
            "repeats",
        )
        if n != name
    ]
    assert preflight.level(checks) == "verified"
    assert preflight.missing_for(checks, "hermetic") == [name]


def test_the_installation_id_is_random_stored_and_names_nothing(tmp_path, monkeypatch):
    import platform

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "a"))
    first = machine.fingerprint()
    assert first == machine.fingerprint()
    assert (tmp_path / "a" / "hermeval" / "machine-id").read_text().strip() == first
    host = platform.node().lower()
    parts = [p for p in re.split(r"[^0-9a-z]+", host) if len(p) >= 3]
    assert not any(part in first for part in parts)
    # Another installation (another cache) gets another id.
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "b"))
    assert machine.fingerprint() != first
    # A cache that cannot be written: no id, and the checklist says so.
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    monkeypatch.setenv("XDG_CACHE_HOME", str(blocked))
    assert machine.fingerprint() is None


def test_no_installation_id_is_pointed_out(engine, write_spec, tmp_path, monkeypatch):
    monkeypatch.setattr(machine, "fingerprint", lambda: None)
    (found,) = by_name(preflight.preflight(write_spec()))["installation id"]
    assert found.status == "warning" and "reproduced" in found.message


def test_two_installations_on_one_machine_are_not_another_machine(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "5"
    spec = write_spec(repeats=2)
    first = run(spec, tmp_path / "one")
    second = run(spec, tmp_path / "two")
    # Another installation id, the same hardware: another cache folder.
    _as_hermetic(first, "aaaa")
    _as_hermetic(second, "bbbb")
    one, two = report.analyse([first, second])["runs"]
    assert one["level"] == two["level"] == "reproduced"
    assert one["reproduced_on"] == "another installation (same hardware type)"
    text = report.table([first, second])
    assert "on another installation (same hardware type)" in text
    assert "on another machine" not in text


def test_the_executable_is_a_full_path_on_macos(monkeypatch):
    """`ps -o comm=` gives only the name a program was started by; lsof's
    text file is its full path."""
    calls = []

    def fake(*arguments):
        calls.append(arguments)
        if arguments[0] == "lsof":
            return "p123\nftxt\nn/nix/store/abc-llama-cpp-9190/bin/llama-server\nn/usr/lib/dyld"
        return "llama-server"

    monkeypatch.setattr(machine, "_run", fake)
    monkeypatch.setattr(
        machine.os, "readlink", lambda path: (_ for _ in ()).throw(OSError())
    )
    assert machine.executable(123) == "/nix/store/abc-llama-cpp-9190/bin/llama-server"
    assert calls[0][:5] == ("lsof", "-a", "-p", "123", "-d")


def test_ps_is_the_last_resort(monkeypatch):
    monkeypatch.setattr(
        machine, "_run", lambda *a: None if a[0] == "lsof" else "llama-server"
    )
    monkeypatch.setattr(
        machine.os, "readlink", lambda path: (_ for _ in ()).throw(OSError())
    )
    assert machine.executable(1) == "llama-server"
