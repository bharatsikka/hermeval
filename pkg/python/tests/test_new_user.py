# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""What a new user runs into: a run that would not pass the checklist,
typos in a spec, and the messages for common mistakes."""

import json

import pytest

from hermeval import preflight
from hermeval.cli import _summary_line, main
from hermeval.runner import run
from hermeval.spec import problems
from hermeval.ui import _logic as L


def by_name(checks):
    found = {}
    for check in checks:
        found.setdefault(check.name, check)
    return found


def test_a_run_is_refused_whenever_the_checklist_blocks(engine, write_spec, tmp_path):
    # The engine serves fake-model; a misspelt name is blocked by `check`
    # and must stop `run` too, before any question is sent.
    spec = write_spec(engine_extra="")
    text = spec.read_text().replace('name = "fake-model"', 'name = "fake-modle"')
    spec.write_text(text)
    assert preflight.blocked(preflight.preflight(spec))
    with pytest.raises(ValueError, match="served model"):
        run(spec, tmp_path / "results")
    assert not engine.requests


def test_a_run_records_what_the_checklist_left_open(engine, write_spec, tmp_path):
    directory = run(write_spec(), tmp_path / "results")
    manifest = json.loads((directory / "manifest.json").read_text())
    open_ = {item["name"] for item in manifest["checklist"]["open"]}
    assert "dataset" in open_ and manifest["checklist"]["hermetic"] is False


@pytest.mark.parametrize(
    ("toml", "expected"),
    [
        ("[settings]\ntemprature = 0.0", "Did you mean temperature?"),
        ('[settings]\ntemperature = "zero"', "must be a number"),
        ('[engine]\nname = "llamacpp"', "Did you mean llama.cpp?"),
        ("[setings]\nseed = 0", "Did you mean settings?"),
        ("[dataset]\nitems = 0", "leave it out to use every question"),
        ("[determinism]\nseeds = []", "list at least one seed"),
        ("[determinism]\nseeds = [0, 1.5]", "a list of whole numbers"),
        ('[prompt]\nrender = "hermetic"', "must be one of engine, hermeval"),
        ("[settings]\ncache_prompt = 1", "true or false"),
        ("[batching]\nconcurrency = 0", "at least 1"),
        ("[model]\nhash = 'x'", "is not a key hermeval knows"),
    ],
)
def test_spec_mistakes_are_named(toml, expected):
    import tomllib

    errors, _ = problems(tomllib.loads(toml))
    assert any(expected in error for error in errors), errors


def test_an_engine_setting_hermeval_does_not_know_is_sent_with_a_warning():
    errors, warnings = problems({"settings": {"repeat_last_n": 64}})
    assert not errors and "sent to the engine as it is" in warnings[0]


def test_a_spec_mistake_blocks_the_checklist_first(engine, write_spec):
    spec = write_spec(settings="temprature = 0.5")
    checks = preflight.preflight(spec)
    assert checks[0].status == "blocked" and "temperature" in checks[0].message
    assert len(checks) == 1


def test_asking_for_more_items_than_the_file_has_is_said(engine, write_spec):
    spec = write_spec()
    spec.write_text(
        spec.read_text().replace('name = "sums"', 'name = "sums"\nitems = 99')
    )
    size = by_name(preflight.preflight(spec))["dataset size"]
    assert size.status == "warning" and "the file has 4 questions" in size.message
    assert size.apply == [("dataset", "items", 4)]


def test_required_determinism_turns_repeatability_warnings_into_blockers(
    engine, write_spec
):
    spec = write_spec(engine_name="llama.cpp")
    spec.write_text(
        spec.read_text().replace("[determinism]", "[determinism]\nrequired = true")
    )
    repeatability = by_name(preflight.preflight(spec))["repeatability"]
    assert repeatability.status == "blocked"


def test_the_level_line_says_what_is_missing_for_the_next_level():
    checks = [
        preflight.Check("dataset", "ok", ""),
        preflight.Check("weights", "ok", ""),
        preflight.Check("repeatability", "warning", "x"),
    ]
    line = preflight.summary_line(checks)
    assert line.startswith("level: declared (for verified: prompt)")
    assert "may not repeat" in line
    verified = checks[:2] + [preflight.Check("prompt", "ok", "")]
    line = preflight.summary_line(verified)
    assert line.startswith("level: verified (for hermetic: hardware, engine build")
    hermetic = verified + [
        preflight.Check(name, "ok", "", basis="verified")
        for name in ("hardware", "engine build", "environment", "repeats")
    ]
    assert preflight.summary_line(hermetic) == (
        "level: hermetic (if its repeats give identical answers)"
    )
    # One pass cannot show that answers repeat: the level says so up front.
    once = hermetic[:-1] + [preflight.Check("repeats", "warning", "")]
    assert preflight.summary_line(once).startswith(
        "level: verified (for hermetic: repeats)"
    )
    # A deterministic mode only declared keeps a run below hermetic.
    declared = hermetic + [
        preflight.Check("deterministic mode", "ok", "", basis="declared")
    ]
    assert preflight.level(declared) == "verified"
    assert "Declared, not verified: deterministic mode." in preflight.summary_line(
        declared
    )


def test_report_on_a_folder_of_runs_names_the_runs_inside(engine, write_spec, tmp_path):
    run(write_spec(), tmp_path / "results")
    with pytest.raises(SystemExit) as stopped:
        main(["report", str(tmp_path / "results")])
    assert "holds runs, but is not one" in str(stopped.value)
    with pytest.raises(SystemExit) as stopped:
        main(["report", str(tmp_path)])
    assert "has no manifest.json" in str(stopped.value)


def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(SystemExit) as stopped:
        main(["weights", str(tmp_path / "nope.gguf")])
    assert str(stopped.value) == f"hermeval: {tmp_path / 'nope.gguf'} does not exist"


def test_a_finished_run_says_so_when_run_again(engine, write_spec, tmp_path, capsys):
    spec = str(write_spec())
    main(["run", spec, "--out", str(tmp_path / "r")])
    capsys.readouterr()
    main(["run", spec, "--out", str(tmp_path / "r")])
    assert "already stored" in capsys.readouterr().err


def test_the_summary_line():
    line = _summary_line(
        {
            "score": 0.4,
            "interval_low": 0.2,
            "interval_high": 0.6,
            "items": 20,
            "passes": 3,
            "hermetic": True,
        }  # fmt: skip
    )
    assert (
        line
        == "score 40.0% (95% interval 20.0% to 60.0%) on 20 questions, 3 passes; hermetic: yes"
    )


def test_the_ui_refuses_a_broken_spec_in_one_line(tmp_path):
    broken = tmp_path / "bad.toml"
    broken.write_text("[engine\nname = 1\n")
    with pytest.raises(ValueError, match="is not valid TOML"):
        L.read_or_new(broken)
    with pytest.raises(SystemExit) as stopped:
        pytest.importorskip("shiny")
        main(["ui", str(broken), "--no-browser"])
    assert "is not valid TOML" in str(stopped.value)


def test_the_ui_starts_without_example_values_posing_as_facts():
    assert "flags" not in L.NEW_SPEC["engine"]
    assert L.NEW_SPEC["dataset"]["items"] == 20
    errors, warnings = problems(L.NEW_SPEC)
    assert not errors and not warnings


def test_comments_are_noticed_before_the_ui_saves(tmp_path):
    plain, commented = tmp_path / "a.toml", tmp_path / "b.toml"
    plain.write_text('[run]\nname = "a"\n')
    commented.write_text('# mine\n[run]\nname = "a"  # label\n')
    assert not L.has_comments(plain) and L.has_comments(commented)
