# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import json
import tomllib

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
    assert stopped.value.code == 0
    assert "hermeval guide" in capsys.readouterr().out


def test_set_in_text_keeps_comments_and_layout():
    from hermeval.spec import set_in_text

    text = '# my spec\n[dataset]\nname = "x"  # the name\nsha256 = ""   # pin\n\n[prompt]\n'
    text = set_in_text(text, "dataset", "sha256", "abc")
    assert 'sha256 = "abc"   # pin' in text and "# my spec" in text
    text = set_in_text(text, "dataset", "items", 10)
    assert text.index("items = 10") < text.index("[prompt]")
    text = set_in_text(text, "hardware", "gpu_count", 0)
    assert text.rstrip().endswith("[hardware]\ngpu_count = 0")
    assert tomllib.loads(text)["dataset"] == {"name": "x", "sha256": "abc", "items": 10}


def test_pin_fills_in_what_the_checklist_offers(write_spec, engine, capsys):
    spec = write_spec(dataset_sha256="")
    main(["pin", str(spec), "--dry-run"])
    assert "would set [dataset] sha256" in capsys.readouterr().out
    assert 'sha256 = ""' in spec.read_text()
    main(["pin", str(spec)])
    out = capsys.readouterr().out
    assert "set [dataset] sha256" in out
    assert tomllib.loads(spec.read_text())["dataset"]["sha256"]


def test_a_pin_over_the_whole_file_verifies_a_smaller_run(write_spec, engine, tmp_path):
    from hermeval import preflight, run

    engine.answer = lambda question, count: "5"
    spec = write_spec(engine_name="llama.cpp", model_sha256="")
    text = spec.read_text().replace('tokens_sha256 = ""\n', "")
    spec.write_text(text)
    whole = [c for c in preflight.preflight(spec) if c.name == "prompt"][0]
    pinned = whole.apply[0][2]
    spec.write_text(
        text.replace("[prompt]\n", f'[prompt]\ntokens_sha256 = "{pinned}"\n', 1)
    )
    assert [c.status for c in preflight.preflight(spec) if c.name == "prompt"] == ["ok"]
    # The first two questions only: the pin over all four still verifies.
    spec.write_text(
        spec.read_text().replace("[dataset]\n", "[dataset]\nitems = 2\n", 1)
    )
    (found,) = [c for c in preflight.preflight(spec) if c.name == "prompt"]
    assert found.status == "ok" and "first 2 of the dataset file" in found.message
    directory = run(spec, tmp_path / "small")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["prompts"]["tokens_sha256_whole_file"] == pinned


def test_pin_does_not_overwrite_a_pin_that_no_longer_matches(
    write_spec, engine, capsys
):
    spec = write_spec(engine_name="llama.cpp", model_sha256="")
    main(["pin", str(spec)])
    pinned = tomllib.loads(spec.read_text())["prompt"]["tokens_sha256"]
    spec.write_text(spec.read_text().replace("Question: {question}", "Q: {question}"))
    capsys.readouterr()
    with pytest.raises(SystemExit):
        main(["pin", str(spec)])
    out = capsys.readouterr().out
    assert "not set: prompt" in out and "--accept" in out
    assert tomllib.loads(spec.read_text())["prompt"]["tokens_sha256"] == pinned
    main(["pin", str(spec), "--accept"])
    assert tomllib.loads(spec.read_text())["prompt"]["tokens_sha256"] != pinned


def test_pin_updates_a_changed_engine_version_only_when_accepted(
    write_spec, engine, capsys
):
    from hermeval import preflight

    spec = write_spec(engine_name="llama.cpp", model_sha256="", engine_version="9190")
    with pytest.raises(SystemExit):
        main(["pin", str(spec)])
    out = capsys.readouterr().out
    assert "not set: engine version" in out and "--accept" in out
    assert tomllib.loads(spec.read_text())["engine"]["version"] == "9190"
    main(["pin", str(spec), "--accept"])
    assert tomllib.loads(spec.read_text())["engine"]["version"] == "b77-test"
    (found,) = [c for c in preflight.preflight(spec) if c.name == "engine version"]
    assert found.status == "ok"


def test_pin_writes_observations_not_settings(write_spec, engine, capsys):
    spec = write_spec(engine_name="llama.cpp", model_sha256="")
    spec.write_text(spec.read_text().replace("temperature = 0.0\n", ""))
    main(["pin", str(spec)])
    out = capsys.readouterr().out
    written = tomllib.loads(spec.read_text())
    assert "temperature" not in written["settings"]
    assert "cache_prompt" not in written["settings"]
    assert written["dataset"]["sha256"]
    assert "suggested settings, not set" in out and "cache_prompt" in out
    main(["pin", str(spec), "--settings"])
    assert tomllib.loads(spec.read_text())["settings"]["cache_prompt"] is False
    assert "temperature" not in tomllib.loads(spec.read_text())["settings"]


def test_the_scoring_method_is_a_setting_not_an_observation(write_spec, engine, capsys):
    from hermeval import preflight

    assert preflight.is_setting("scoring", "method")
    assert preflight.is_setting("batching", "concurrency")
    assert preflight.is_setting("prompt", "render")
    assert not preflight.is_setting("prompt", "tokens_sha256")
    assert not preflight.is_setting("settings", "context_length")
    # GSM8K without [scoring]: the checklist suggests the gsm8k reader, which
    # changes scores, so plain `pin` only lists it.
    spec = write_spec(engine_name="llama.cpp", model_sha256="")
    spec.write_text(spec.read_text().replace('name = "sums"', 'name = "gsm8k"'))
    main(["pin", str(spec)])
    out = capsys.readouterr().out
    assert "scoring" not in tomllib.loads(spec.read_text())
    assert "[scoring] method" in out
