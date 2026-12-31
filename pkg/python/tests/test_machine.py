# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Finding the engine's process on this machine, and what the machine is."""

from hermeval import machine


def _fake_proc(tmp_path, port, inode="4242", state="0A", pid="321"):
    proc = tmp_path / "proc"
    (proc / "net").mkdir(parents=True)
    header = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"
    row = f"   0: 0100007F:{port:04X} 00000000:0000 {state} 00000000:00000000 00:00000000 00000000     0        0 {inode} 1\n"
    (proc / "net" / "tcp").write_text(header + row)
    (proc / "net" / "tcp6").write_text(header)
    fd = proc / pid / "fd"
    fd.mkdir(parents=True)
    (fd / "3").symlink_to(f"socket:[{inode}]")
    (proc / "self").mkdir()
    other = proc / "77" / "fd"
    other.mkdir(parents=True)
    (other / "0").symlink_to("/dev/null")
    return proc


def test_the_engine_is_found_from_proc_without_lsof(tmp_path):
    proc = _fake_proc(tmp_path, 9100)
    assert machine._listening_pid_proc(9100, proc) == 321
    # Another port, or a socket that is not listening, is not the engine.
    assert machine._listening_pid_proc(9101, proc) is None
    assert (
        machine._listening_pid_proc(9100, _fake_proc(tmp_path / "b", 9100, state="01"))
        is None
    )


def _program(folder, name, output):
    """A stand-in for a system program that prints `output`."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f"#!/bin/sh\necho '{output}'\n")
    path.chmod(0o755)
    return str(path)


def test_a_system_program_off_path_is_run_from_its_fixed_place(tmp_path, monkeypatch):
    # A Nix build or launchd has no /usr/sbin on PATH, where macOS keeps
    # sysctl; hermeval still finds the processor through the fixed path.
    from hermeval import manifest

    sysctl = _program(tmp_path / "usr-sbin", "sysctl", "Apple M2")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setitem(
        machine.SYSTEM_PROGRAMS, "sysctl", (str(tmp_path / "no"), sysctl)
    )
    assert machine.program("sysctl") == sysctl
    assert machine._run("sysctl", "-n", "machdep.cpu.brand_string") == "Apple M2"
    assert manifest._command("sysctl", "-n", "machdep.cpu.brand_string") == "Apple M2"


def test_a_program_on_path_wins_and_a_missing_one_still_fails(tmp_path, monkeypatch):
    on_path = tmp_path / "bin"
    _program(on_path, "sysctl", "from PATH")
    fixed = _program(tmp_path / "usr-sbin", "sysctl", "fixed place")
    monkeypatch.setenv("PATH", str(on_path))
    monkeypatch.setitem(machine.SYSTEM_PROGRAMS, "sysctl", (fixed,))
    assert machine._run("sysctl") == "from PATH"
    # Neither on PATH nor at a fixed place: None, as before.
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setitem(machine.SYSTEM_PROGRAMS, "lsof", (str(tmp_path / "none"),))
    assert machine.program("lsof") == "lsof"
    assert machine._run("lsof", "-t") is None
    assert machine._run("no-such-program") is None


X86 = """processor\t: 0
vendor_id\t: AuthenticAMD
model name\t: AMD EPYC 4564P 16-Core Processor
flags\t\t: fpu sse4_2 avx avx2
"""

# GitHub's ARM runner and an AWS Graviton: no `model name`.
ARM = """processor\t: 0
BogoMIPS\t: 2000.00
Features\t: fp asimd sve i8mm bf16
CPU implementer\t: 0x41
CPU architecture: 8
CPU variant\t: 0x0
CPU part\t: 0xd49
CPU revision\t: 0

processor\t: 1
Features\t: fp asimd sve i8mm bf16
CPU implementer\t: 0x41
CPU architecture: 8
CPU variant\t: 0x0
CPU part\t: 0xd49
CPU revision\t: 0
"""

# Cores of two kinds (big.LITTLE).
MIXED = """processor\t: 0
CPU implementer\t: 0x41
CPU part\t: 0xd0b

processor\t: 4
CPU implementer\t: 0x41
CPU part\t: 0xd08
"""


def test_the_processor_is_named_on_x86_and_on_arm():
    from hermeval import manifest

    # x86: its model name, unchanged, so earlier runs' names still match.
    assert manifest.cpu_name(X86) == "AMD EPYC 4564P 16-Core Processor"
    assert manifest.cpu_name(ARM) == "Arm implementer 0x41 part 0xd49"
    assert manifest.cpu_name(MIXED) == (
        "Arm implementer 0x41 part 0xd08 + Arm implementer 0x41 part 0xd0b"
    )
    # Nothing to name it by: None, and the checklist says so.
    assert manifest.cpu_name("processor\t: 0\nFeatures\t: fp asimd\n") is None
    assert manifest.cpu_name("model name\t:\n") is None
