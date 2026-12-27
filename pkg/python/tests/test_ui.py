# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import tomllib

import pytest

from hermeval import preflight
from hermeval.spec import dump_spec, load_spec, spec_hash
from hermeval.ui import _logic as L


def test_a_new_spec_is_complete_and_asks_for_repeatable_answers(tmp_path):
    spec = L.read_or_new(tmp_path / "new.toml")
    assert spec["engine"]["name"] == "llama.cpp"
    assert spec["settings"]["cache_prompt"] is False
    # ... and starts small: one pass, no token probabilities (slow on CPU).
    assert "logprobs" not in spec["settings"]
    assert "step by step" in spec["prompt"]["system"]
    assert spec.get("determinism", {}).get("repeats", 1) == 1
    # The starting spec survives the form unchanged, apart from empty values.
    saved = L.from_form(spec, L.to_form(spec))
    assert "version" not in saved["engine"]
    assert saved["settings"] == spec["settings"]
    assert tomllib.loads(dump_spec(saved)) == saved


def test_opening_and_saving_a_spec_keeps_its_hash(write_spec):
    spec = load_spec(write_spec(model_weights_sha256="aa", dataset_sha256="bb"))
    saved = L.from_form(spec, L.to_form(spec))
    # Empty values go; nothing that is declared changes.
    assert spec_hash(saved) == spec_hash(
        {t: {k: v for k, v in c.items() if v != ""} for t, c in spec.items()}
    )
    assert saved["model"]["weights_sha256"] == "aa"


def test_form_values_become_typed_spec_values(write_spec):
    spec = load_spec(write_spec())
    values = L.to_form(spec)
    values.update(
        {
            "settings__temperature": 0,
            "settings__max_tokens": 256.0,
            "dataset__items": 50,
            "batching__concurrency": 8,
            "model__sha256": "  ",
            "prompt__system": "",
        }
    )
    saved = L.from_form(spec, values)
    assert saved["settings"]["temperature"] == 0.0
    assert saved["settings"]["max_tokens"] == 256
    assert isinstance(saved["settings"]["max_tokens"], int)
    assert saved["dataset"]["items"] == 50
    assert saved["batching"]["concurrency"] == 8
    assert "sha256" not in saved["model"] and "system" not in saved["prompt"]


def test_engine_specific_settings(write_spec):
    spec = load_spec(write_spec(engine_name="llama.cpp"))
    values = L.to_form(spec)
    values["settings__cache_prompt"] = False
    assert L.from_form(spec, values)["settings"]["cache_prompt"] is False
    # The llama.cpp setting does not follow the spec to another engine.
    values["engine__name"] = "ollama"
    values["determinism__cold_start"] = True
    saved = L.from_form(spec, values)
    assert "cache_prompt" not in saved["settings"]
    assert saved["determinism"]["cold_start"] is True


def test_fill_in_suggested_values(engine, write_spec, tmp_path):
    path = write_spec(engine_name="llama.cpp", model_sha256="")
    checks = preflight.preflight(path)
    spec, count = L.apply_fixes(load_spec(path), checks)
    assert count >= 2
    assert len(spec["dataset"]["sha256"]) == 64
    # Settings change the experiment: Fill them in leaves them alone, and
    # the settings button applies them.
    assert "cache_prompt" not in spec["settings"]
    spec, count = L.apply_fixes(spec, checks, settings=True)
    assert spec["settings"]["cache_prompt"] is False
    assert len(spec["prompt"]["tokens_sha256"]) == 64


def test_preview_items(tmp_path):
    path = tmp_path / "data.jsonl"
    path.write_text('{"question": "a"}\n\n{"question": "b"}\n[1]\n{"question": "c"}\n')
    assert [item["question"] for item in L.preview_items(path, 2)] == ["a", "b"]
    assert L.preview_items(tmp_path / "none.jsonl") == []


def test_preview_shows_choices_for_multiple_choice():
    assert L.preview_fields("last_number", "question", "answer", "choices") == [
        "question",
        "answer",
    ]
    for method in ("multiple_choice", "choice_logprob"):
        assert L.preview_fields(method, "q", "a", " options ") == ["q", "options", "a"]
    assert L.preview_fields("multiple_choice", "", "", "") == [
        "question",
        "choices",
        "answer",
    ]
    item = {"question": "Q?", "choices": ["Mars", "Venus"], "answer": "A"}
    assert L.preview_cell(item, "choices") == "Mars; Venus"
    assert L.preview_cell(item, "missing") == "(no such field)"
    assert L.preview_cell({"q": "x" * 300}, "q").endswith("…")


def test_elapsed_never_negative():
    # "now" read a hair before "started" used to show as "-0 s"
    assert L.elapsed_seconds(10.0, None, 9.999) == 0.0
    assert L.elapsed_seconds(10.0, None, 12.5) == 2.5
    assert L.elapsed_seconds(10.0, 11.0, 99.0) == 1.0
    assert L.elapsed_seconds(None, None, 5.0) == 0.0


def test_the_app_builds(tmp_path):
    pytest.importorskip("shiny")
    from hermeval.ui import make_app

    app = make_app(tmp_path / "new.toml")
    assert type(app).__name__ == "App"
    # Building the app does not create the file; saving does.
    assert not (tmp_path / "new.toml").exists()


def test_token_probabilities_and_seeds_in_the_form(write_spec):
    spec = load_spec(write_spec())
    values = L.to_form(spec)
    assert values["settings__logprobs"] is False and values["determinism__seeds"] == ""
    values["settings__logprobs"] = True
    values["determinism__seeds"] = "0, 1,2"
    saved = L.from_form(spec, values)
    assert saved["settings"]["logprobs"] is True
    assert saved["settings"]["top_logprobs"] == 5
    assert saved["determinism"]["seeds"] == [0, 1, 2]
    assert L.to_form(saved)["determinism__seeds"] == "0, 1, 2"

    values["settings__logprobs"] = False
    values["determinism__seeds"] = ""
    saved = L.from_form(saved, values)
    assert "logprobs" not in saved["settings"]
    assert "top_logprobs" not in saved["settings"]
    assert "seeds" not in saved["determinism"]


def test_streaming_and_hosted_fields(write_spec):
    spec = load_spec(write_spec())
    values = L.to_form(spec)
    assert values["settings__stream"] is False
    values.update(
        {
            "settings__stream": True,
            "engine__name": "hosted",
            "engine__provider": "example",
            "local__api_key_env": "MY_KEY",
        }
    )
    saved = L.from_form(spec, values)
    assert saved["settings"]["stream"] is True
    assert saved["engine"]["provider"] == "example"
    assert saved["local"]["api_key_env"] == "MY_KEY"
    # A provider means nothing for a local engine and is not written.
    values["engine__name"] = "llama.cpp"
    values["settings__stream"] = False
    saved = L.from_form(spec, values)
    assert "provider" not in saved["engine"] and "stream" not in saved["settings"]


def test_who_renders_the_template(write_spec):
    spec = load_spec(write_spec())
    values = L.to_form(spec)
    assert values["prompt__render"] == "engine"
    # The default is not written into a spec that did not have it.
    assert "render" not in L.from_form(spec, values)["prompt"]
    values["prompt__render"] = "hermeval"
    values["prompt__chat_template_path"] = "t.jinja"
    saved = L.from_form(spec, values)
    assert saved["prompt"]["render"] == "hermeval"
    assert saved["prompt"]["chat_template_path"] == "t.jinja"


def test_runs_are_listed_and_compared_side_by_side(engine, write_spec, tmp_path):
    from hermeval import run

    engine.answer = lambda question, count: "It is 5"
    first = run(write_spec("first"), tmp_path / "results")
    engine.answer = lambda question, count: "It is 5" if "2 + 3" in question else "6"
    second = run(write_spec("second", engine_version="78"), tmp_path / "results")
    (tmp_path / "results" / "not-a-run").mkdir()

    listed = L.list_runs(tmp_path / "results")
    assert {r["name"] for r in listed} == {first.name, second.name}
    assert all(r["finished"] and r["answers"] == 4 for r in listed)
    assert L.list_runs(tmp_path / "nowhere") == []

    rows = L.side_by_side(first, second)
    assert [r["item"] for r in rows] == [1, 2, 3]
    assert rows[0]["question"] == "What is 10 * 100?"
    assert rows[0]["shared"] == 0 and rows[0]["baseline"] == "It is 5"
    assert len(L.side_by_side(first, second, only_different=False)) == 4


def test_the_report_becomes_html_tables(engine, write_spec, tmp_path):
    pytest.importorskip("shiny")
    from hermeval import report, run
    from hermeval.ui._app import _pair, _report_table

    engine.answer = lambda question, count: "5"
    one = run(write_spec("a"), tmp_path / "results")
    two = run(write_spec("b", engine_version="78"), tmp_path / "results")
    html = str(_report_table(report.table([one, two])))
    assert html.count("<table") >= 5 and "Against" in html and "|" not in html
    assert (
        str(_pair("It is 5", 6)) == '<div class="hv-answer">It is <mark>5</mark></div>'
    )


def test_every_field_button_and_report_column_has_a_tooltip(
    engine, write_spec, tmp_path
):
    pytest.importorskip("shiny")
    import re

    from hermeval import report, run
    from hermeval.ui import _tips as TIPS
    from hermeval.ui._app import _page

    page = str(
        _page(tmp_path / "new.toml", L.to_form(L.read_or_new(tmp_path / "new.toml")))
    )
    ids = set(re.findall(r'\bid="([a-z0-9_]+)"', page))
    # Every field in the form explains itself ...
    assert L.FORM_IDS <= set(TIPS.FIELDS), L.FORM_IDS - set(TIPS.FIELDS)
    # ... and every tip belongs to something on the page.
    assert set(TIPS.FIELDS) <= ids, set(TIPS.FIELDS) - ids
    # The two fill-in buttons appear only when the checklist offers values.
    assert set(TIPS.BUTTONS) - {"apply", "apply_settings"} <= ids, (
        set(TIPS.BUTTONS) - ids
    )
    assert page.count('class="hv-tip"') >= len(TIPS.FIELDS)

    # Every column heading the report can produce is explained.
    engine.answer = lambda question, count: "5"
    settings = "logprobs = true\ntop_logprobs = 5\nstream = true"
    runs = [
        run(
            write_spec(name, repeats=2, settings=settings, engine_version=v),
            tmp_path / "r",
        )
        for name, v in (("a", "77"), ("b", "78"), ("c", "79"))
    ]
    lines = report.table(runs, margin=0.02).splitlines()
    headings = set()
    for line, after in zip(lines, lines[1:], strict=False):
        # A heading row is the one just above the |---| separator.
        if line.startswith("|") and set(after) <= {"|", "-"} and after:
            headings |= {cell.strip() for cell in line.strip("|").split("|")}
    unexplained = {
        h
        for h in headings
        if h not in TIPS.COLUMNS and h != "Run" and not h.startswith("pass@")
    }
    assert not unexplained, unexplained


def test_the_checks_on_reported_configuration_show_on_their_tabs(engine, write_spec):
    pytest.importorskip("shiny")
    from hermeval.ui._app import TAB_CHECKS, _check_card

    engine.slot = {"n_ctx": 2048}
    engine.props_extra = {"total_slots": 1}
    spec = write_spec(
        engine_name="llama.cpp",
        engine_extra='flags = "-c 4096 -np 1"',
        settings="logprobs = true",
    )
    checks = {c.name: c for c in preflight.preflight(spec)}
    assert checks["context length"].status == "blocked"
    assert checks["engine flags"].status == "blocked"
    assert checks["speed"].status == "warning"
    assert "engine flags" in TAB_CHECKS["Engine"]
    assert {"context length", "speed"} <= set(TAB_CHECKS["Settings"])
    card = str(_check_card(checks["engine flags"]))
    assert "engine.flags has -c 4096, but llama.cpp reports n_ctx = 2048" in card


def test_the_task_fields_of_the_form():
    from hermeval.spec import problems, spec_hash

    # A new spec scores the quick start's GSM8K questions as GSM8K's study.
    new = L.read_or_new("does-not-exist.toml")
    assert L.to_form(new)["scoring__method"] == "gsm8k"
    base = {k: v for k, v in new.items() if k != "scoring"}
    form = L.to_form(base)
    assert form["scoring__method"] == "last_number" and form["scoring__normalise"] == ""
    # The default method is not written into a spec that did not have it.
    assert "scoring" not in L.from_form(base, form)
    form.update(
        scoring__method="token_f1",
        scoring__normalise="case, punctuation",
        scoring__threshold=0.5,
        dataset__licence="MIT",
    )
    spec = L.from_form(base, form)
    assert spec["scoring"] == {
        "method": "token_f1",
        "normalise": ["case", "punctuation"],
        "threshold": 0.5,
    }
    assert spec["dataset"]["licence"] == "MIT"
    assert L.to_form(spec)["scoring__normalise"] == "case, punctuation"
    # Saved again unchanged, the spec keeps its hash.
    assert spec_hash(L.from_form(spec, L.to_form(spec))) == spec_hash(spec)

    # A harness task file makes a [task]; removing it removes the table.
    form = L.to_form(base)
    form.update(
        local__task_path="arc_easy.yaml", task__name="arc_easy", task__num_fewshot=0
    )
    spec = L.from_form(base, form)
    assert spec["task"] == {
        "name": "arc_easy",
        "num_fewshot": 0,
        "source": "lm-evaluation-harness",
    }
    assert not [e for e in problems(spec)[0] if "task" in e]
    form = L.to_form(spec)
    form["local__task_path"] = ""
    assert "task" not in L.from_form(spec, form)


def test_start_here_tab_has_the_guide(tmp_path):
    pytest.importorskip("shiny")
    from hermeval import guide
    from hermeval.ui._app import _page

    form = L.to_form(L.read_or_new(tmp_path / "new.toml"))
    page = str(_page(tmp_path / "new.toml", form, new=True))
    for title, _ in guide.SECTIONS:
        assert title in page
    assert "does not mean the answers repeat" in page
    # A new spec opens on Start here, an existing one on its engine.
    assert 'data-value="Start here"' in page
    assert str(_page(tmp_path / "new.toml", form, new=False)).count("Start here") >= 1


def test_checklist_by_level():
    from hermeval.preflight import BLOCKED, OK, WARNING, Check

    def c(name, status=OK, basis=""):
        return Check(name, status, name, basis=basis)

    everything_ok = [
        c("spec"), c("engine"), c("dataset"), c("weights"), c("prompt"),
        c("hardware"), c("engine build"), c("environment"), c("repeats"),
        c("repeatability"),
    ]  # fmt: skip
    groups = L.level_groups(everything_ok)
    assert [g["level"] for g in groups] == [
        "declared",
        "verified",
        "hermetic",
        "reproduced",
    ]
    assert [g["state"] for g in groups] == ["reached"] * 3 + ["compare"]
    names = {g["level"]: [x.name for x in g["items"]] for g in groups}
    assert names["declared"] == ["spec", "engine"]
    assert names["verified"] == ["dataset", "weights", "prompt"]
    assert "hardware" in names["hermetic"] and "repeats" in names["hermetic"]
    assert names["reproduced"] == []

    # Weights not pinned: verified is next, with one item to review.
    unpinned = [
        x if x.name != "weights" else c("weights", WARNING) for x in everything_ok
    ]
    groups = {g["level"]: g for g in L.level_groups(unpinned)}
    assert groups["declared"]["state"] == "reached"
    assert groups["verified"]["state"] == "next"
    assert groups["verified"]["todo"] == 1
    assert groups["hermetic"]["state"] == "later"

    # The engine not answering blocks the run at declared.
    stopped = [x if x.name != "engine" else c("engine", BLOCKED) for x in everything_ok]
    groups = {g["level"]: g for g in L.level_groups(stopped)}
    assert groups["declared"]["state"] == "blocked"
    assert groups["declared"]["blocked"] == 1

    # A deterministic mode only declared counts as one to review for hermetic.
    declared_mode = everything_ok + [c("deterministic mode", OK, basis="declared")]
    groups = {g["level"]: g for g in L.level_groups(declared_mode)}
    assert groups["hermetic"]["todo"] == 1
    assert groups["hermetic"]["state"] == "next"


def test_hub_source_is_split_into_its_parts():
    assert L.hub_parts("hf://openai/gsm8k@abc/main/test") == (
        "openai/gsm8k",
        "abc",
        "main",
        "test",
    )
    assert L.hub_parts("hf://cais/mmlu@abc/test") == ("cais/mmlu", "abc", "", "test")
    assert L.hub_parts("my own file") == ("", "", "", "")


def test_one_job_at_a_time_across_run_and_suite():
    """Run refuses while the suite runs, and the suite while a run does."""
    import threading

    gate = threading.Event()
    job = threading.Thread(target=gate.wait, daemon=True)
    job.start()
    try:
        assert L.running_job({"thread": None}, {"thread": job}) == "suite"
        assert L.running_job({"thread": job}, {}) == "run"
    finally:
        gate.set()
        job.join()
    assert L.running_job({"thread": job}, {"thread": None}) is None


def test_the_suite_tab_reads_the_summary_a_run_left(tmp_path):
    assert L.saved_suite_summary(tmp_path) is None
    (tmp_path / "summary.json").write_text("not json")
    assert L.saved_suite_summary(tmp_path) is None
    (tmp_path / "summary.json").write_text('{"benchmarks": "no"}')
    assert L.saved_suite_summary(tmp_path) is None
    (tmp_path / "summary.json").write_text('{"suite": "core-1.0", "benchmarks": []}')
    assert L.saved_suite_summary(tmp_path) == {"suite": "core-1.0", "benchmarks": []}


def test_the_suite_tab_offers_every_benchmark_of_the_default_suite(tmp_path):
    """The Suite tab runs the default version: a box for each of its
    benchmarks, all ticked, and none for a benchmark it does not have."""
    pytest.importorskip("shiny")
    import re

    from hermeval import core
    from hermeval.ui import _app

    path = tmp_path / "run.toml"
    page = str(_app._page(path, L.to_form(L.read_or_new(path)), new=True))
    boxes = re.findall(r'<input[^>]*name="suite_benchmarks"[^>]*>', page)
    offered = [re.search(r'value="([^"]+)"', box).group(1) for box in boxes]
    ticked = [
        re.search(r'value="([^"]+)"', box).group(1) for box in boxes if "checked" in box
    ]
    assert offered == list(core.BENCHMARKS) == ticked
    assert {"winogrande", "truthfulqa_mc1", "truthfulqa_mc2"} <= set(offered)


def test_a_saved_run_of_another_suite_version_says_running_here_replaces_it():
    """The Suite tab runs the default version: over a core-1.0 summary it
    says that running adds the default's tasks and replaces the summary,
    and how to continue core-1.0; over the default's, it continues."""
    from hermeval import core

    default = f"core-{core.VERSION}"
    note = L.saved_suite_note({"suite": "core-1.0", "benchmarks": []})
    assert "core-1.0's" in note and f"runs {default}" in note
    assert "replaces this summary" in note
    assert "hermeval suite core ENGINE.toml --suite core-1.0 --data DATA" in note
    assert "Continue a run started on another setup" in note
    assert "before hermeval 0.8.0" in note
    same = L.saved_suite_note({"suite": default, "benchmarks": []})
    assert same.endswith("Run the suite to continue or repeat it.")
    assert L.saved_suite_note({"benchmarks": []}) == same


def test_every_benchmark_of_every_version_has_a_label():
    from hermeval import core

    for benchmarks in core.VERSIONS.values():
        assert set(benchmarks) <= set(core.LABELS)
