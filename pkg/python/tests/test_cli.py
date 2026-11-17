# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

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
    assert output.rstrip().endswith("level: none (1 to fix before a run)")


def test_check_as_json(write_spec, engine, capsys):
    main(["check", str(write_spec()), "--json"])
    result = json.loads(capsys.readouterr().out)
    assert result["blocked"] is False and result["hermetic"] is False
    assert result["level"] == "declared"
    assert {"name", "status", "message", "fix", "apply", "basis"} == set(
        result["checks"][0]
    )


def test_run_with_a_wrong_hash_is_one_line(write_spec, engine, tmp_path):
    with pytest.raises(SystemExit) as stopped:
        main(["run", str(write_spec(dataset_sha256="bb")), "--out", str(tmp_path)])
    assert str(stopped.value).startswith("hermeval: ")
    assert "the spec declares bb" in str(stopped.value)


def test_run_shows_progress(write_spec, engine, tmp_path, capsys):
    engine.answer = lambda question, count: "5"
    main(["run", str(write_spec()), "--out", str(tmp_path / "results")])
    captured = capsys.readouterr()
    *answers, outcome = captured.err.splitlines()
    progress = [line.rsplit("  ", 1)[0] for line in answers]
    assert progress == ["1/4  right", "2/4  wrong", "3/4  wrong", "4/4  wrong"]
    assert outcome.startswith("score 25.0% (95% interval ")
    assert outcome.endswith("on 4 questions, 1 pass; level: declared")
    assert captured.err.splitlines()[0].endswith("s")
    assert "example-" in captured.out


def test_hash_prints_what_is_not_pinned(write_spec, engine, capsys):
    main(["hash", str(write_spec())])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines[0]) == 64
    assert lines[1] == "not pinned: dataset.sha256"


def test_report_formats(write_spec, engine, tmp_path, capsys):
    engine.answer = lambda question, count: "5"
    first = tmp_path / "results"
    main(["run", str(write_spec("a")), "--out", str(first)])
    main(["run", str(write_spec("b", engine_version="2")), "--out", str(first)])
    runs = sorted(str(path) for path in first.iterdir())
    capsys.readouterr()

    main(["report", *runs, "--format", "json"])
    found = json.loads(capsys.readouterr().out)
    assert [run["items"] for run in found["runs"]] == [4, 4]
    assert found["comparisons"][0]["difference"] == 0.0

    main(["report", *runs, "--format", "csv"])
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("name,items,seeds,passes,score,")
    assert any(line.startswith("name,baseline,difference,") for line in lines)

    main(["report", *runs])
    markdown = capsys.readouterr().out
    assert "Token level, against" in markdown
    # The legend comes after the tables, in Markdown only.
    assert markdown.rstrip().splitlines()[-1].endswith("explains more.")
    assert "How to read this" in markdown


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    from hermeval import __version__

    assert capsys.readouterr().out == f"hermeval {__version__}\n"


def test_help_has_examples_and_every_command_explains_itself(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    output = capsys.readouterr().out
    assert "examples:" in output and "hermeval COMMAND --help" in output
    assert "hermeval guide" in output
    for command in ["guide", "run", "check", "ui", "weights", "report", "hash"]:
        with pytest.raises(SystemExit) as stopped:
            main([command, "--help"])
        assert stopped.value.code == 0
        assert len(capsys.readouterr().out.split("\n\n")[1]) > 40, command


def test_ui_edits_run_toml_by_default(monkeypatch, tmp_path, capsys):
    shiny = pytest.importorskip("shiny")
    monkeypatch.chdir(tmp_path)

    started = {}
    monkeypatch.setattr(
        shiny, "run_app", lambda app, **options: started.update(options)
    )
    main(["ui", "--no-browser", "--port", "8799"])
    assert "hermeval UI for run.toml" in capsys.readouterr().out
    assert started == {"port": 8799, "launch_browser": False}


def test_guide_starts_here(capsys):
    main(["guide"])
    output = capsys.readouterr().out
    for title in [
        "The steps",
        "What hermetic means",
        "Why a run repeats its questions",
        "Reading a comparison",
    ]:
        assert title in output
    assert "does not mean the answers repeat" in output
    assert max(len(line) for line in output.splitlines()) <= 120


def test_no_command_prints_the_help_with_the_guide(capsys):
    with pytest.raises(SystemExit) as stopped:
        main([])
    assert stopped.value.code == 2
    assert "hermeval guide" in capsys.readouterr().out
