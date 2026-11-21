# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Stopping a run with Ctrl-C, and continuing one only on the setup that
started it."""

import json
import os
import signal
import subprocess
import sys
import time

import pytest

from hermeval import run, runner


def _sigint_by_default() -> None:
    """In the child, before hermeval starts: SIGINT handled normally. A
    process started with SIGINT ignored (by nohup, or as a background job of
    a non-interactive shell) passes that on to its children, and hermeval
    would then never see the Ctrl-C these tests send."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


def test_ctrl_c_stops_sending_and_says_so_in_one_line(engine, write_spec, tmp_path):
    if os.name != "posix":
        pytest.skip("SIGINT")
    engine.answer = lambda question, count: time.sleep(0.3) or "5"
    spec = write_spec(repeats=20)  # 80 questions, about 24 seconds
    out = tmp_path / "results"
    process = subprocess.Popen(
        [sys.executable, "-m", "hermeval", "run", str(spec), "--out", str(out)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        preexec_fn=_sigint_by_default,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        found = list(out.glob("*/responses.jsonl"))
        if found and found[0].read_text().count("\n") >= 2:
            break
        time.sleep(0.05)
    process.send_signal(signal.SIGINT)
    _, error = process.communicate(timeout=10)
    asked_at_stop = len(engine.requests)
    time.sleep(1)
    assert process.returncode == 130
    assert "Traceback" not in error
    assert "stopped after" in error and "run the same command to continue" in error
    # Nothing more was sent after the stop.
    assert len(engine.requests) == asked_at_stop
    stored = found[0].read_text().count("\n")
    assert 2 <= stored < 80


def test_ctrl_c_with_several_in_flight_sends_nothing_more(engine, write_spec, tmp_path):
    """With 4 in flight, answers that arrive after Ctrl-C must not send the
    next questions: only the requests already sent are waited for."""
    if os.name != "posix":
        pytest.skip("SIGINT")
    engine.answer = lambda question, count: time.sleep(0.4) or "5"
    spec = write_spec(repeats=20, concurrency=4)
    out = tmp_path / "results"
    process = subprocess.Popen(
        [sys.executable, "-m", "hermeval", "run", str(spec), "--out", str(out)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        preexec_fn=_sigint_by_default,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        found = list(out.glob("*/responses.jsonl"))
        if found and found[0].read_text().count("\n") >= 4:
            break
        time.sleep(0.05)
    sent_before = len(engine.requests)
    process.send_signal(signal.SIGINT)
    _, error = process.communicate(timeout=15)
    time.sleep(1)
    assert process.returncode == 130
    assert "Traceback" not in error and "stopped after" in error
    # Answers that arrive after the signal must not send the next questions.
    # Between counting the requests and Python handling the signal, a slot
    # whose answer has just arrived may already have sent its next request
    # (two did on a busy CI machine), so up to one per slot is allowed;
    # carrying on would send the remaining questions, far more.
    assert len(engine.requests) - sent_before <= 4


def test_only_concurrency_requests_are_in_flight(engine, write_spec, tmp_path):
    import threading

    cancel = threading.Event()

    def stop_after_one(stored, total, record):
        cancel.set()

    engine.answer = lambda question, count: time.sleep(0.1) or "5"
    spec = write_spec(repeats=5, concurrency=2)
    with pytest.raises(runner.Stopped):
        run(spec, tmp_path / "r", progress=stop_after_one, cancel=cancel)
    # One answer, then at most the two in flight; not the other 17.
    assert len(engine.requests) <= 4


def _manifest(directory):
    return json.loads((directory / "manifest.json").read_text())


def test_resuming_on_another_setup_is_refused(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    spec = write_spec(repeats=2)
    directory = run(spec, tmp_path / "r")
    # Pretend the run stopped half-way on another engine version and GPU.
    lines = (directory / "responses.jsonl").read_text().splitlines()
    (directory / "responses.jsonl").write_text("\n".join(lines[:4]) + "\n")
    (directory / "summary.json").unlink()
    stored = _manifest(directory)
    stored["engine_observed"]["version"] = "b1-other"
    stored["gpus"] = ["NVIDIA A100-SXM4-80GB, 595.91.07, 81920 MiB"]
    (directory / "manifest.json").write_text(json.dumps(stored))

    with pytest.raises(ValueError, match="another setup: engine version") as refused:
        run(spec, tmp_path / "r")
    assert "GPUs and driver" in str(refused.value)

    run(spec, tmp_path / "r", resume_anyway=True)
    (entry,) = _manifest(directory)["resumed_anyway"]
    assert any("engine version" in d for d in entry["differences"])


def test_growing_counters_are_not_a_different_setup():
    before = {
        "engine_configuration": {
            "reported": {"block_size": 16, "prefix_cache_hits": 1}
        },
        "gpus": ["X, 1.0, 24 GiB"],
    }
    now = {
        "engine_configuration": {
            "reported": {"block_size": 16, "prefix_cache_hits": 9}
        },
        "gpus": ["X, 1.0, 24 GiB"],
    }
    assert runner.setup_differences(before, now) == []
    now["engine_configuration"]["reported"]["block_size"] = 32
    assert runner.setup_differences(before, now)[0].startswith("engine configuration")


def test_a_cut_off_stream_is_asked_again(engine, write_spec, tmp_path):
    from hermeval import metrics

    engine.answer = lambda question, count: "The answer is 5"
    engine.cut_streams = 1
    directory = run(write_spec(settings="stream = true"), tmp_path / "r")
    records = metrics.load(directory)["passes"][0]["records"]
    assert all(r["finish_reason"] == "stop" for r in records)
    assert all(r["text"] == "The answer is 5" for r in records)
    assert sum(r.get("retries", 0) for r in records) == 1
    assert metrics.measure(metrics.load(directory))["retried"] == 1


def test_a_stream_cut_off_every_time_stops_the_run_unstored(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "The answer is 5"
    engine.cut_streams = 3
    spec = write_spec(settings="stream = true")
    with pytest.raises(Exception, match="finish reason"):
        run(spec, tmp_path / "r")
    directory = next((tmp_path / "r").iterdir())
    stored = (
        (directory / "responses.jsonl").read_text()
        if (directory / "responses.jsonl").exists()
        else ""
    )
    assert stored == ""
    # A resume asks it again, and the run completes.
    run(spec, tmp_path / "r")


def test_answers_stored_cut_off_by_0_6_0_are_asked_again(engine, write_spec, tmp_path):
    import json

    from hermeval import metrics

    engine.answer = lambda question, count: "The answer is 5"
    spec = write_spec(settings="stream = true")
    directory = run(spec, tmp_path / "r")
    path = directory / "responses.jsonl"
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    lines[1].update(finish_reason=None, text="The ans")
    path.write_text("".join(json.dumps(r) + "\n" for r in lines))
    (directory / "summary.json").unlink()
    asked = len(engine.requests)
    run(spec, tmp_path / "r")
    assert len(engine.requests) == asked + 1
    records = metrics.load(directory)["passes"][0]["records"]
    assert records[1]["text"] == "The answer is 5"
