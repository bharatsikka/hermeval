import json

import pytest

from hermeval.cli import main


def test_check_prints_the_checklist_and_fails_when_blocked(write_spec, engine, capsys):
    spec = write_spec(engine_name="llama.cpp")
    engine.server.shutdown()
    engine.server.server_close()
    with pytest.raises(SystemExit) as stopped:
        main(["check", str(spec)])
    assert stopped.value.code == 1
    output = capsys.readouterr().out
    assert "BLOCKED  engine: cannot reach" in output
    assert "-> Start the engine, for example: llama-server" in output
    assert output.rstrip().endswith("hermetic: no")


def test_check_as_json(write_spec, engine, capsys):
    main(["check", str(write_spec()), "--json"])
    result = json.loads(capsys.readouterr().out)
    assert result["blocked"] is False and result["hermetic"] is False
    assert {"name", "status", "message", "fix", "apply"} == set(result["checks"][0])


def test_run_with_a_wrong_hash_is_one_line(write_spec, engine, tmp_path):
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(write_spec(dataset_sha256="bb")), "--out", str(tmp_path)])
    assert str(stopped.value).startswith("hermeval: ")
    assert "the spec declares bb" in str(stopped.value)


def test_run_shows_progress(write_spec, engine, tmp_path, capsys):
    engine.answer = lambda question, count: "5"
    main(["run", str(write_spec()), "--out", str(tmp_path / "results")])
    captured = capsys.readouterr()
    assert captured.err.splitlines() == [
        "1/4  right",
        "2/4  wrong",
        "3/4  wrong",
        "4/4  wrong",
    ]
    assert "example-" in captured.out


def test_hash_prints_what_is_not_pinned(write_spec, engine, capsys):
    main(["hash", str(write_spec())])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines[0]) == 64
    assert lines[1] == "not pinned: dataset.sha256"
