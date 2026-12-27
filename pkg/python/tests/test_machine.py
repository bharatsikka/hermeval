# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Finding the engine's process on this machine."""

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
