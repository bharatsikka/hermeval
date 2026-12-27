# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The UI as a Shiny for Python app.

One tab per part of a spec, each showing the checks that concern it; a
checklist of everything; and the file that results. The app edits the same
TOML file the command line reads.
"""

import html
import json
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote

from htmltools import HTML, Tag, TagList, tags
from shiny import App, reactive, render, ui

from hermeval import core, engines, gguf, guide, preflight, report, runner, template
from hermeval.spec import (
    REQUIRED_TABLES,
    dump_spec,
    save_spec,
    sha256_file,
    sha256_path,
    spec_hash,
)
from hermeval.ui import _logic as L
from hermeval.ui import _tips as TIPS

ASSETS = Path(__file__).parent / "assets"
TABS = [
    "Engine",
    "Model",
    "Dataset",
    "Task",
    "Prompt",
    "Settings",
    "Checklist",
    "Run",
    "Compare",
    "Spec file",
]
# The checks shown on each tab, by name.
TAB_CHECKS = {
    "Engine": (
        "engine",
        "served model",
        "engine version",
        "engine flags",
        "environment",
    ),
    "Model": ("weights",),
    "Dataset": ("dataset", "dataset format", "dataset licence"),
    "Task": ("task", "prompt log-probabilities"),
    "Prompt": ("prompt", "chat template", "start token"),
    "Settings": (
        "settings",
        "repeatability",
        "context length",
        "hidden defaults",
        "token detail",
        "speed",
    ),
}
STATUS_WORD = {"ok": "ok", "warning": "to review", "blocked": "to fix"}
# hermeval's logo, a sealed glass ampoule with a check mark (the same
# drawing as docs/images/logo-mark.svg). In the page it takes the theme's
# colours; as the browser tab's icon, the light ones.
_AMPOULE = (
    "M28 23C28 27 19 27.5 19 34V49.5A13 13 0 0 0 45 49.5V34C45 27.5 36 27 36 23"
    "C36 21.8 34.4 21.2 34.4 20C34.4 18.8 37 17.8 37 15C37 11 33.2 9 32 2"
    "C30.8 9 27 11 27 15C27 17.8 29.6 18.8 29.6 20C29.6 21.2 28 21.8 28 23Z"
)
_LOGO = (
    '<svg class="hv-logo" width="26" height="26" viewBox="0 0 64 64" aria-hidden="true">'
    f'<path class="hv-logo-body" d="{_AMPOULE}"/>'
    '<rect class="hv-logo-seal" x="26.6" y="18.7" width="10.8" height="2.6" rx="1.3"/>'
    '<path class="hv-logo-check" fill="none" stroke-width="4.2" stroke-linecap="round" '
    'stroke-linejoin="round" d="M24 46l5.6 5.6 10.6-11.6"/></svg>'
)
_FAVICON = "data:image/svg+xml," + quote(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    f'<path fill="#0e5a6b" d="{_AMPOULE}"/>'
    '<rect x="26.6" y="18.7" width="10.8" height="2.6" rx="1.3" fill="#5fb8c9"/>'
    '<path fill="none" stroke="#fff" stroke-width="4.2" stroke-linecap="round" '
    'stroke-linejoin="round" d="M24 46l5.6 5.6 10.6-11.6"/></svg>'
)


def _badge(status: str, text: str | None = None) -> Tag:
    return tags.span(
        text or STATUS_WORD.get(status, status), class_=f"hv-badge {status}"
    )


def _check_card(check: preflight.Check) -> Tag:
    body = [
        tags.div(check.name, class_="name"),
        tags.div(check.message, class_="message"),
    ]
    if check.fix:
        body.append(tags.div(tags.b("What to do: "), check.fix, class_="fix"))
    return tags.div(
        tags.div(_badge(check.status)),
        tags.div(*body),
        class_=f"hv-check {check.status}",
    )


def _level_view(groups: list[dict[str, Any]]) -> Tag:
    """The checklist as a progress through the levels: a card per level,
    then, for each, what it needs. Items that need attention are shown in
    full with their fix; items already ok are listed compactly."""
    state_word = {
        "reached": "reached",
        "blocked": "to fix",
        "next": "next",
        "later": "later",
        "compare": "by comparison",
    }
    steps = []
    for group in groups:
        state = group["state"]
        if state == "reached":
            badge = _badge("ok", "✓ reached")
        elif group["blocked"]:
            badge = _badge("blocked", f"{group['blocked']} to fix")
        elif state == "compare":
            badge = _badge("none", "by comparison")
        elif group["todo"]:
            badge = _badge(
                "warning" if state == "next" else "none",
                f"{group['todo']} to review",
            )
        else:
            badge = _badge("none", state_word[state])
        steps.append(
            tags.a(
                tags.div(group["title"], class_="hv-level-title"),
                badge,
                href=f"#hv-level-{group['level']}",
                class_=f"hv-level {state}",
            )
        )
    sections = []
    for group in groups:
        items = group["items"]
        attention = [c for c in items if c.status != preflight.OK]
        fine = [c for c in items if c.status == preflight.OK]
        body: list[Any] = [tags.p(_inline(group["means"]), class_="hv-level-means")]
        if attention:
            body.append(
                tags.div(*[_check_card(c) for c in attention], class_="hv-checks")
            )
        if fine:
            body.append(
                tags.div(
                    *[
                        tags.span(
                            "✓ ",
                            c.name,
                            tags.span(" (declared)", class_="hv-declared")
                            if c.basis == "declared"
                            else "",
                            class_="hv-chip ok",
                            title=c.message,
                        )
                        for c in fine
                    ],
                    class_="hv-chips",
                )
            )
        if not items and group["level"] != "reproduced":
            body.append(tags.p("Nothing to check here yet.", class_="hv-hint"))
        summary_bits = [group["title"]]
        if group["blocked"]:
            summary_bits.append(f" · {group['blocked']} to fix")
        elif group["todo"]:
            summary_bits.append(f" · {group['todo']} to review")
        elif group["state"] == "reached":
            summary_bits.append(" · reached")
        open_ = group["state"] in ("next", "blocked") or bool(group["blocked"])
        sections.append(
            tags.details(
                tags.summary(*summary_bits),
                *body,
                id=f"hv-level-{group['level']}",
                open=open_ or None,
                class_=f"hv-level-section {group['state']}",
            )
        )
    return tags.div(
        tags.div(*steps, class_="hv-levels"),
        *sections,
    )


def _lede(text: str) -> Tag:
    # Text between backticks is code, as in the guide.
    return tags.p(_inline(text), class_="hv-lede")


def _hint(text: str) -> Tag:
    return tags.p(_inline(text), class_="hv-hint")


def _tip(text: str) -> Tag:
    """An (i) that explains what it stands beside."""
    icon = tags.span("i", class_="hv-tip", tabindex="0", role="img", aria_label=text)
    return ui.tooltip(icon, text, placement="right")


def _inline(text: str) -> TagList:
    """Guide text with `code` in backticks."""
    parts = text.split("`")
    return TagList(
        *[tags.code(part) if i % 2 else part for i, part in enumerate(parts)]
    )


def _start_tab() -> Tag:
    """Start here: the guide hermeval guide prints, as a tab."""
    body: list[Tag] = []
    for title, paragraphs in guide.SECTIONS:
        body.append(tags.div(title, class_="hv-section"))
        steps = [p for p in paragraphs if p[:1].isdigit() and p[1:3] == ". "]
        if steps:
            body.append(
                tags.ol(*[tags.li(_inline(p[3:])) for p in steps], class_="hv-guide")
            )
        body += [
            tags.p(_inline(p), class_="hv-guide") for p in paragraphs if p not in steps
        ]
    body.append(
        tags.p(
            "More: ",
            tags.a(
                "hermeval, explained simply",
                href=f"{guide.DOCS}/explained.md",
                target="_blank",
            ),
            "; ",
            tags.a(
                "every field and measure",
                href=f"{guide.DOCS}/outputs.md",
                target="_blank",
            ),
            ".",
            class_="hv-guide",
        )
    )
    return ui.nav_panel("Start here", *body)


def _label(ident: str, text: str) -> TagList | str:
    """A field's label with an (i) that explains it, when there is a tip."""
    tip = TIPS.FIELDS.get(ident)
    if not tip:
        return text
    icon = tags.span(
        "i",
        class_="hv-tip",
        tabindex="0",
        role="img",
        aria_label=tip,
        # Inside a checkbox's label, a click on the icon must not tick the box.
        onclick="event.preventDefault()",
    )
    return TagList(text, ui.tooltip(icon, tip, placement="right"))


def _button_tip(ident: str, button: Tag) -> Tag:
    """A button with a tooltip that says what it does."""
    tip = TIPS.BUTTONS.get(ident)
    # On hover only: a tooltip that also opens on focus stays after a click,
    # over whatever the click changed.
    return (
        ui.tooltip(button, tip, placement="bottom", options={"trigger": "hover"})
        if tip
        else button
    )


def _page(path: Path, start: dict[str, Any], new: bool = False) -> Tag:
    """The page, with the form filled from `start` (values by field id)."""

    def text(table: str, key: str, label: str, placeholder: str = "") -> Tag:
        return ui.input_text(
            L.field_id(table, key),
            _label(L.field_id(table, key), label),
            value=start[L.field_id(table, key)],
            placeholder=placeholder,
        )

    def number(table: str, key: str, label: str, **limits: Any) -> Tag:
        return ui.input_numeric(
            L.field_id(table, key),
            _label(L.field_id(table, key), label),
            value=start[L.field_id(table, key)],
            **limits,
        )

    def area(table: str, key: str, label: str, rows: int) -> Tag:
        return ui.input_text_area(
            L.field_id(table, key),
            _label(L.field_id(table, key), label),
            value=start[L.field_id(table, key)],
            rows=rows,
            width="100%",
        )

    def box(table: str, key: str, label: str) -> Tag:
        return ui.input_checkbox(
            L.field_id(table, key),
            _label(L.field_id(table, key), label),
            value=bool(start[L.field_id(table, key)]),
        )

    engine_tab = ui.nav_panel(
        "Engine",
        _lede(
            "The engine is the program that runs the model. Start it first; "
            "hermeval talks to it at the address below and records its name, "
            "version and how it was started."
        ),
        tags.div(
            ui.input_select(
                "engine__name",
                _label("engine__name", "Engine"),
                {name: label for name, (label, _) in L.ENGINES.items()},
                selected=start["engine__name"],
            ),
            text("local", "endpoint", "Address", "http://127.0.0.1:8080/v1"),
            text("engine", "version", "Version", "for example 9190"),
            text("engine", "flags", "How it was started", "for example -c 4096 -np 1"),
            text(
                "engine",
                "provider",
                "Provider (hosted services)",
                "the company or service",
            ),
            text(
                "local",
                "api_key_env",
                "API key: name of the environment variable (hosted services)",
                "for example MY_SERVICE_KEY",
            ),
            class_="hv-grid",
        ),
        _hint(
            "The version and the start-up options are recorded with every run, "
            "so that someone else can start the engine the same way. For a "
            "hosted service, give the environment variable that holds the API "
            "key, not the key: the key is never written to any file."
        ),
        ui.output_ui("checks_engine"),
    )
    model_tab = ui.nav_panel(
        "Model",
        _lede(
            "The model the engine has loaded. hermeval asks the engine which "
            "weights it loaded and compares their hash with the one here, so a "
            "run cannot quietly use a different model."
        ),
        tags.div(
            text("model", "name", "Name the engine serves it under", "my-model"),
            ui.input_select(
                "model__format",
                _label("model__format", "Format"),
                {"gguf": "GGUF", "safetensors": "safetensors"},
                selected=start["model__format"] or "gguf",
            ),
            text("model", "quantisation", "Quantisation", "for example Q4_K_M"),
            text("local", "model_path", "Model file or directory", "model.gguf"),
            class_="hv-grid",
        ),
        tags.div(
            # The hash that fits the format: a GGUF file's weights hash, or
            # a file or directory hash for other formats. A field that holds
            # a value stays shown whatever the format.
            ui.panel_conditional(
                "input.model__format === 'gguf' || input.model__weights_sha256",
                tags.div(
                    text("model", "weights_sha256", "Weights hash (GGUF files)"),
                    class_="hv-mono",
                ),
            ),
            ui.panel_conditional(
                "input.model__format !== 'gguf' || input.model__sha256",
                tags.div(
                    text("model", "sha256", "File or directory hash"),
                    class_="hv-mono",
                ),
            ),
            _button_tip(
                "hash_model",
                ui.input_action_button(
                    "hash_model", "Hash the model", class_="btn-outline-secondary"
                ),
            ),
            class_="hv-row",
        ),
        _hint(
            "A hash, not a path: the model's location goes in Model file or "
            "directory above. Hash the model computes the hash from it; the "
            "checklist also offers the hash of what the engine loaded."
        ),
        ui.output_ui("checks_model"),
    )
    # A spec downloaded from the Hub records where from: fill the Hub fields.
    hub_source = L.hub_parts(str(start.get("dataset__source") or ""))
    dataset_tab = ui.nav_panel(
        "Dataset",
        _lede(
            "The questions: a file with one object per question, holding the "
            "question and its reference answer (and, for multiple choice, its "
            "choices). JSON Lines (one object per line), JSON (a list of "
            "objects), Parquet or CSV. hermeval never downloads it during a run: "
            "the file is yours, pinned by its hashes. How an answer is scored is "
            "set on the Task tab."
        ),
        ui.input_select(
            "dataset_kind",
            _label("dataset_kind", "Where is your dataset?"),
            {
                "file": "A file I already have",
                "hub": "Download it from the Hugging Face Hub",
            },
            selected="hub"
            if str(start.get("dataset__source") or "").startswith("hf://")
            else "file",
            width="26rem",
        ),
        ui.panel_conditional(
            "input.dataset_kind === 'file'",
            tags.div(
                tags.div(
                    text(
                        "local",
                        "dataset_path",
                        "Dataset file (path)",
                        "questions.jsonl, or /data/gsm8k/test.jsonl",
                    ),
                    ui.output_ui("dataset_where"),
                ),
                text(
                    "dataset",
                    "format",
                    "Format",
                    "jsonl, json, parquet or csv (default: from the extension)",
                ),
                class_="hv-grid",
            ),
        ),
        ui.panel_conditional(
            "input.dataset_kind === 'hub'",
            _hint(
                "Downloads one split of a dataset once, at a fixed commit, as a "
                "JSON Lines file next to the spec, and fills in its path, both "
                "hashes and where it came from. Nothing is downloaded during a "
                "run. On a machine with no network, choose A file I already have "
                "and copy the file in."
            ),
            tags.div(
                ui.input_text(
                    "hub_repository",
                    _label("hub_repository", "Repository"),
                    value=hub_source[0],
                    placeholder="for example openai/gsm8k",
                ),
                ui.input_text(
                    "hub_revision",
                    _label("hub_revision", "Commit"),
                    value=hub_source[1],
                    placeholder="40 hexadecimal characters, from the dataset's history",
                ),
                ui.input_text(
                    "hub_config",
                    _label("hub_config", "Configuration (if it has several)"),
                    value=hub_source[2],
                    placeholder="for example main",
                ),
                ui.input_text(
                    "hub_split",
                    _label("hub_split", "Split"),
                    value=hub_source[3],
                    placeholder="for example test",
                ),
                class_="hv-grid",
            ),
            _button_tip(
                "hub_fetch",
                ui.input_action_button(
                    "hub_fetch", "Download it", class_="btn-outline-secondary"
                ),
            ),
            ui.output_ui("hub_saved"),
            text(
                "dataset",
                "source",
                "Where the file came from",
                "filled in by Download it",
            ),
        ),
        tags.div(
            text("dataset", "name", "Name", "my-questions"),
            number("dataset", "items", "Use the first (0 for all)", min=0),
            text("scoring", "question_field", "Question field", "question"),
            text("scoring", "answer_field", "Answer field", "answer"),
            text("dataset", "licence", "Licence", "for example MIT or CC-BY-SA-4.0"),
            class_="hv-grid",
        ),
        tags.div(
            tags.div(
                text("dataset", "sha256", "File hash"), class_="hv-mono", style="flex:1"
            ),
            tags.div(
                text("dataset", "content_sha256", "Content hash"),
                class_="hv-mono",
                style="flex:1",
            ),
            _button_tip(
                "hash_dataset",
                ui.input_action_button(
                    "hash_dataset", "Hash the file", class_="btn-outline-secondary"
                ),
            ),
            class_="hv-row",
        ),
        ui.output_ui("dataset_preview"),
        ui.output_ui("checks_dataset"),
    )
    task_tab = ui.nav_panel(
        "Task",
        _lede(
            "How each answer is scored. The model writes an answer that is read "
            "and compared with the reference (a number, text, or the letter of "
            "a choice), or, for multiple choice by probability, nothing is "
            "generated and each choice is scored by how probable the model "
            "finds it, as lm-evaluation-harness scores MMLU or ARC."
        ),
        tags.div(
            ui.input_select(
                "scoring__method",
                _label("scoring__method", "Scoring method"),
                L.METHODS,
                selected=start["scoring__method"] or "last_number",
            ),
            ui.panel_conditional(
                "['multiple_choice','choice_logprob'].includes(input.scoring__method)",
                text(
                    "scoring",
                    "choices_field",
                    "Choices field (multiple choice)",
                    "choices",
                ),
            ),
            ui.panel_conditional(
                "input.scoring__method === 'choice_logprob'",
                ui.input_select(
                    "scoring__choice_continuation",
                    _label(
                        "scoring__choice_continuation",
                        "What is scored (by probability)",
                    ),
                    {"text": "Each choice's text", "label": "Each choice's letter"},
                    selected=start["scoring__choice_continuation"] or "text",
                ),
            ),
            ui.panel_conditional(
                "['exact_match','regex','token_f1','rouge_l','bleu']"
                ".includes(input.scoring__method)",
                text(
                    "scoring",
                    "pattern",
                    "Pattern that reads the answer (text methods)",
                    "Answer: (.*)",
                ),
                text(
                    "scoring",
                    "normalise",
                    "Normalise before comparing (text methods)",
                    "strip, case, punctuation, articles, whitespace",
                ),
            ),
            ui.panel_conditional(
                "['token_f1','rouge_l','bleu'].includes(input.scoring__method)",
                number(
                    "scoring",
                    "threshold",
                    "Right from (graded methods, 0 to 1)",
                    min=0,
                    max=1,
                    step=0.05,
                ),
            ),
            class_="hv-grid",
        ),
        _hint(
            "Multiple choice by probability needs vLLM, SGLang or the "
            "transformers reference engine, which report "
            "the probability of every prompt token, and the prompt sent as "
            "text (Prompt tab: plain, or hermeval). Only the fields the chosen "
            "method uses are shown. Choices in several fields, labels other than "
            "A, B, C, the metric the score is computed on, and the other keys in "
            "the spec reference are set in the spec file."
        ),
        tags.h6("Or a task file of lm-evaluation-harness", class_="mt-3"),
        tags.div(
            text(
                "local",
                "task_path",
                "Task file (YAML)",
                "mmlu_elementary_mathematics.yaml",
            ),
            text("task", "name", "Task name", "mmlu_elementary_mathematics"),
            text("task", "version", "Task version", "1.0"),
            number(
                "task", "num_fewshot", "Examples before each question", min=0, max=25
            ),
            class_="hv-grid",
        ),
        tags.div(
            text("task", "sha256", "Task file hash"),
            class_="hv-mono hv-wide",
        ),
        _hint(
            "The task file gives the prompt, the choices, the reference and the "
            "metric; the scoring fields above are then left out. Its dataset is "
            "still the JSON Lines file on the Dataset tab, pinned by its hash. "
            "Tasks that run the harness's Python (!function) are refused."
        ),
        ui.output_ui("checks_task"),
    )
    prompt_tab = ui.nav_panel(
        "Prompt",
        _lede(
            "What each question is wrapped in. The engine then adds the "
            "model's own chat markers and turns the text into tokens; hermeval "
            "can pin that final token sequence, so a changed template or "
            "tokenizer is noticed."
        ),
        tags.div(
            area("prompt", "system", "System message (optional)", 3),
            area("prompt", "template", "Question template", 3),
            class_="hv-wide",
        ),
        _hint("{question} is replaced by each question from the dataset."),
        tags.div(
            ui.input_select(
                "prompt__render",
                _label("prompt__render", "Who applies the model's chat template"),
                {
                    "engine": "The engine (messages are sent)",
                    "hermeval": "hermeval (finished text is sent, as the published studies do)",
                    "plain": "Nobody (the text is sent as it is, as for a base model)",
                },
                selected=start["prompt__render"] or "engine",
            ),
            text(
                "prompt",
                "chat_template_path",
                "Template file (optional: otherwise the model file's own)",
                "template.jinja",
            ),
            class_="hv-grid",
        ),
        _hint(
            "When hermeval applies it, the template is read from the model file "
            "(set the model's path on the Model tab), so it is pinned with the "
            "weights, and no engine can wrap the prompt differently."
        ),
        tags.div(
            text(
                "prompt", "text_sha256", "Hash of the finished prompt text (optional)"
            ),
            class_="hv-mono hv-wide",
        ),
        tags.div(
            text("prompt", "tokens_sha256", "Hash of the rendered prompts (optional)"),
            class_="hv-mono hv-wide",
        ),
        ui.output_ui("prompt_preview"),
        _button_tip(
            "render",
            ui.input_action_button(
                "render",
                "Show what the model receives",
                class_="btn-outline-secondary mb-3",
            ),
        ),
        ui.output_ui("rendered"),
        ui.output_ui("checks_prompt"),
    )
    settings_tab = ui.nav_panel(
        "Settings",
        _lede(
            "How answers are generated and how often the run is repeated. "
            "Repeats show whether the same inputs give the same answers."
        ),
        tags.div(
            text("run", "name", "Name of this run", "my-run"),
            number("determinism", "repeats", "Repeats", min=1),
            number("settings", "temperature", "Temperature", min=0, step=0.1),
            number("settings", "seed", "Seed"),
            number("settings", "max_tokens", "Longest answer, in tokens", min=1),
            number("settings", "top_p", "Top-p (optional)", min=0, max=1, step=0.05),
            number("settings", "context_length", "Context length (optional)", min=1),
            number("batching", "concurrency", "Requests at once", min=1),
            class_="hv-grid",
        ),
        _hint(
            "With more than one request at once the engine batches them, and "
            "an answer can depend on what else is in the batch."
        ),
        tags.div(
            box(
                "settings",
                "cache_prompt",
                "llama.cpp: reuse work from earlier requests (faster, but answers "
                "then change between repeats)",
            ),
            box(
                "settings",
                "logprobs",
                "Record token probabilities (needed to compare runs token by token)",
            ),
            box(
                "settings",
                "stream",
                "Stream answers, to measure the time to the first token and between tokens",
            ),
            tags.div(
                text(
                    "determinism",
                    "seeds",
                    "Seeds, separated by commas (optional: the run is repeated for each)",
                    "0, 1, 2",
                ),
                class_="hv-wide",
            ),
            box(
                "determinism",
                "cold_start",
                "Ollama: unload the model before every request (slower, but answers repeat)",
            ),
            class_="hv-boxes",
        ),
        ui.output_ui("checks_settings"),
    )
    checklist_tab = ui.nav_panel(
        "Checklist",
        _lede(
            "Everything the run depends on, arranged by the level it counts "
            "towards. Each level needs the one before it; open a level to see "
            "what it still needs, with the fix for each item. Red stops the "
            "run; yellow leaves something unpinned or unrepeatable."
        ),
        ui.output_ui("checklist"),
    )
    run_tab = ui.nav_panel(
        "Run",
        _lede(
            "Runs the saved spec against the engine. Every answer is stored as "
            "it arrives. A run that is stopped or interrupted continues where "
            "it stopped when started again."
        ),
        tags.div(
            ui.input_text(
                "results_folder",
                _label("results_folder", "Results folder"),
                value="results",
            ),
            class_="hv-grid",
        ),
        _hint("Relative to the spec file's folder; the command line's --out."),
        tags.div(
            ui.input_checkbox(
                "resume_anyway",
                _label("resume_anyway", "Continue a run started on another setup"),
                value=False,
            ),
            ui.input_checkbox(
                "allow_mismatch",
                _label(
                    "allow_mismatch",
                    "Allow other data than the pinned content (not comparable)",
                ),
                value=False,
            ),
            class_="hv-boxes",
        ),
        tags.div(
            _button_tip(
                "run_start",
                ui.input_action_button("run_start", "Run", class_="btn-primary"),
            ),
            _button_tip(
                "run_stop",
                ui.input_action_button(
                    "run_stop", "Stop", class_="btn-outline-secondary"
                ),
            ),
            class_="hv-actions",
        ),
        ui.output_ui("run_status"),
    )
    suite_tab = ui.nav_panel(
        "Suite",
        _lede(
            "Runs hermeval's core suite (core-1.1): GSM8K, ARC-Challenge, MMLU, "
            "Winogrande and TruthfulQA, as "
            "lm-evaluation-harness defines them, against the engine and model "
            "of the saved spec (its Engine, Model and Settings tabs). The data "
            "is yours: a folder checked against the suite's lock file. Each "
            "task runs with the same checks as Run, and continues where it "
            "stopped when started again."
        ),
        _hint(
            "The steps, the checklist and the other tabs describe the spec, "
            "not the suite: the suite writes one spec per task in its results "
            "folder. All but GSM8K are scored by answer probability, which "
            "llama.cpp and Ollama cannot give: with those, run GSM8K only."
        ),
        tags.div(
            ui.input_text(
                "suite_data", _label("suite_data", "Data folder"), value="data"
            ),
            ui.input_text(
                "suite_out",
                _label("suite_out", "Results folder"),
                value="core-results",
            ),
            class_="hv-grid",
        ),
        _hint("Both relative to the spec file's folder."),
        ui.input_checkbox_group(
            "suite_benchmarks",
            _label("suite_benchmarks", "Benchmarks"),
            choices={
                "gsm8k": "GSM8K (5-shot)",
                "arc_challenge": "ARC-Challenge",
                "mmlu": "MMLU (57 subjects)",
                "winogrande": "Winogrande",
                "truthfulqa_mc1": "TruthfulQA MC1",
                "truthfulqa_mc2": "TruthfulQA MC2",
            },
            selected=list(core.BENCHMARKS),
            inline=True,
        ),
        tags.div(
            ui.input_numeric(
                "suite_limit",
                _label("suite_limit", "Questions per task (0 for all)"),
                value=0,
                min=0,
            ),
            ui.input_numeric(
                "suite_repeats",
                _label("suite_repeats", "Repeats (0: the spec's)"),
                value=0,
                min=0,
            ),
            ui.input_numeric(
                "suite_timeout",
                _label("suite_timeout", "Seconds per answer, at most"),
                value=600,
                min=1,
            ),
            class_="hv-grid",
        ),
        tags.div(
            _button_tip(
                "suite_check",
                ui.input_action_button(
                    "suite_check", "Check the data", class_="btn-outline-secondary"
                ),
            ),
            _button_tip(
                "suite_fetch",
                ui.input_action_button(
                    "suite_fetch", "Fetch missing", class_="btn-outline-secondary"
                ),
            ),
            _button_tip(
                "suite_start",
                ui.input_action_button(
                    "suite_start", "Run the suite", class_="btn-primary"
                ),
            ),
            _button_tip(
                "suite_stop",
                ui.input_action_button(
                    "suite_stop", "Stop", class_="btn-outline-secondary"
                ),
            ),
            class_="hv-actions",
        ),
        ui.output_ui("suite_data_status"),
        ui.output_ui("suite_status"),
    )
    compare_tab = ui.nav_panel(
        "Compare",
        _lede(
            "Compares runs on the same questions. The baseline comes first; "
            "every other run is compared with it, as `hermeval report` does."
        ),
        _hint(guide.COMPARE_HINT),
        tags.div(
            ui.input_select(
                "compare_baseline", _label("compare_baseline", "Baseline"), choices={}
            ),
            ui.input_selectize(
                "compare_others",
                _label("compare_others", "Compare with"),
                choices={},
                multiple=True,
            ),
            class_="hv-grid",
        ),
        tags.div(
            _button_tip(
                "compare_refresh",
                ui.input_action_button(
                    "compare_refresh",
                    "Refresh the list",
                    class_="btn-outline-secondary",
                ),
            ),
            _button_tip(
                "compare_json",
                ui.download_button(
                    "compare_json", "Download JSON", class_="btn-outline-secondary"
                ),
            ),
            _button_tip(
                "compare_csv",
                ui.download_button(
                    "compare_csv", "Download CSV", class_="btn-outline-secondary"
                ),
            ),
            class_="hv-actions",
        ),
        ui.output_ui("compare_report"),
        tags.div("Answers side by side", class_="hv-out-label"),
        tags.div(
            ui.input_select("side_run", _label("side_run", "Run"), choices={}),
            tags.div(
                ui.input_checkbox(
                    "side_only",
                    _label("side_only", "Only answers that differ"),
                    value=True,
                ),
                class_="hv-boxes",
                style="align-self:end",
            ),
            class_="hv-grid",
        ),
        ui.output_ui("side_by_side"),
    )
    file_tab = ui.nav_panel(
        "Spec file",
        _lede(
            "The file this form writes. The command line reads the same file: "
            "hermeval check, hermeval run."
        ),
        ui.output_ui("spec_file"),
    )

    sidebar = ui.sidebar(
        tags.div("Spec file", class_="hv-section"),
        tags.div(str(path), class_="hv-file"),
        ui.output_ui("status"),
        _button_tip(
            "save",
            ui.input_action_button("save", "Save and check", class_="btn-primary"),
        ),
        _button_tip(
            "recheck",
            ui.input_action_button(
                "recheck", "Check again", class_="btn-outline-secondary"
            ),
        ),
        tags.div("Steps", class_="hv-section"),
        ui.output_ui("steps"),
        ui.output_ui("apply_box"),
        width=300,
        open="always",
    )
    title = tags.div(
        HTML(_LOGO),
        tags.span("hermeval", class_="hv-name"),
        tags.span("hermetic LLM evaluation", class_="hv-sub"),
        class_="hv-brand",
    )
    return ui.page_sidebar(
        sidebar,
        ui.head_content(
            ui.include_css(ASSETS / "ui.css", method="inline"),
            tags.link(rel="icon", type="image/svg+xml", href=_FAVICON),
            # A tooltip opened by hovering a button stays when the button is
            # clicked and the page changes under it: close every open one on
            # a click elsewhere and whenever another tab is shown.
            tags.script(
                """
                (function () {
                  function hide() {
                    document.querySelectorAll('.tooltip').forEach(function (t) {
                      t.remove();
                    });
                  }
                  document.addEventListener('shown.bs.tab', hide);
                  document.addEventListener('click', function (event) {
                    if (!event.target.closest('.hv-tip')) { hide(); }
                  }, true);
                })();
                """
            ),
        ),
        ui.navset_card_tab(
            _start_tab(),
            engine_tab,
            model_tab,
            dataset_tab,
            task_tab,
            prompt_tab,
            settings_tab,
            checklist_tab,
            run_tab,
            suite_tab,
            compare_tab,
            file_tab,
            id="tabs",
            # A new spec opens on Start here; an existing one on its engine.
            selected="Start here" if new else "Engine",
        ),
        title=tags.div(
            title,
            tags.div(ui.input_dark_mode(id="dark"), style="margin-left:auto"),
            style="display:flex;align-items:center;width:100%",
        ),
        window_title="hermeval",
        fillable=False,
    )


def _first_messages(spec: dict[str, Any], path: Path, item: dict) -> list[dict]:
    """The messages for one item, as the spec's task puts its question (and,
    for multiple choice, its choices) into the template."""
    from hermeval import task as tasks

    task = tasks.from_spec(spec, path)
    return runner.render_messages(
        spec["prompt"], task.question(item), task.choices(item), task.labels
    )


def _report_table(markdown: str) -> Tag:
    """The report's Markdown tables, as HTML."""
    blocks, rows = [], []

    def flush():
        nonlocal rows
        if rows:
            header, *body = rows
            blocks.append(
                tags.table(
                    tags.thead(
                        tags.tr(
                            *[
                                tags.th(cell, title=TIPS.COLUMNS[cell])
                                if cell in TIPS.COLUMNS
                                else tags.th(cell)
                                for cell in header
                            ]
                        )
                    ),
                    tags.tbody(
                        *[tags.tr(*[tags.td(cell) for cell in row]) for row in body]
                    ),
                    class_="hv-table hv-report",
                )
            )
        rows = []

    for line in markdown.splitlines():
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if all(set(cell) <= {"-"} for cell in cells):
                continue
            rows.append(cells)
        else:
            flush()
            if line.strip():
                blocks.append(_caption(line.strip()))
    flush()
    return tags.div(*blocks, class_="hv-scroll")


def _caption(line: str) -> Tag:
    """A report caption: a short title in capitals, and its explanation, if
    any, in ordinary text beneath, rather than a long sentence in capitals.
    "Repeatability (repeats of ...) and answers:" becomes the title
    "Repeatability and answers" over "repeats of ..."."""
    line = line.rstrip(":").strip()
    cut = min(
        (i for i in (line.find(" ("), line.find(":")) if i > 0), default=len(line)
    )
    title, rest = line[:cut].strip(), line[cut:].strip().lstrip(":").strip()
    if len(line) <= 60 or not rest:
        return tags.div(line, class_="hv-out-label")
    explanation = rest
    if rest.startswith("("):
        depth, close = 0, None
        for index, char in enumerate(rest):
            depth += {"(": 1, ")": -1}.get(char, 0)
            if depth == 0:
                close = index
                break
        if close is not None:
            explanation = rest[1:close].strip()
            after = rest[close + 1 :].strip()
            if after[:1].isalpha():
                title = f"{title} {after}"
            elif after:
                explanation = f"{explanation}. {after.lstrip('. ').strip()}"
    if explanation:
        explanation = explanation[0].upper() + explanation[1:]
        if not explanation.endswith("."):
            explanation += "."
    return tags.div(
        tags.div(title, class_="hv-out-label"),
        tags.div(explanation, class_="hv-hint hv-caption"),
    )


def _pair(text: str, shared: int) -> Tag:
    """An answer with the part after the two answers part highlighted.

    Written as one string: the answer keeps its own line breaks, so the
    markup must not add any."""
    rest = f"<mark>{html.escape(text[shared:])}</mark>" if text[shared:] else ""
    return HTML(f'<div class="hv-answer">{html.escape(text[:shared])}{rest}</div>')


def make_app(path: str | Path) -> App:
    path = Path(path).resolve()
    # One run at a time, shared by every browser window on this spec.
    lock = threading.Lock()
    cancel = threading.Event()
    state: dict[str, Any] = {"status": "idle", "thread": None}

    def app_ui(request: Any) -> Tag:
        # Built for each browser session, so a reload shows the file as it
        # is now, not as it was when the app started.
        try:
            spec = L.read_or_new(path)
        except ValueError as error:
            # The file was broken after the UI started: say so, not a 500.
            return ui.page_fluid(
                tags.h3("hermeval"),
                tags.p(str(error)),
                tags.p("Correct the file and reload this page."),
            )
        return _page(path, L.to_form(spec), new=not path.exists())

    def server(input: Any, output: Any, session: Any) -> None:
        try:
            first = L.read_or_new(path)
        except ValueError:
            return  # the page says what is wrong with the file
        saved = reactive.value(first)
        on_disk = reactive.value(path.exists())
        checks = reactive.value([])
        checked = reactive.value(False)
        shown = reactive.value(None)  # the rendered prompt text, or a message

        @reactive.calc
        def current() -> dict[str, Any]:
            values = {
                L.field_id(table, key): input[L.field_id(table, key)]()
                for table, key, _ in L.FORM_FIELDS
            }
            return L.from_form(saved(), values)

        @reactive.calc
        def unsaved() -> bool:
            if not on_disk():
                return True
            return current() != L.from_form(saved(), L.to_form(saved()))

        def resolve(text_path: str) -> Path:
            return (path.parent / text_path).resolve()

        def run_checks() -> None:
            with ui.Progress() as progress:
                progress.set(
                    message="Checking", detail="hashing a large model takes a while"
                )
                checks.set(preflight.preflight(path))
            checked.set(True)

        def write(spec: dict[str, Any]) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            if L.has_comments(path):
                # The UI writes plain tables; keep the hand-written file.
                backup = path.with_name(path.name + ".bak")
                backup.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
                ui.notification_show(
                    f"The file's comments are not kept when the UI saves; the "
                    f"file as it was is in {backup.name}.",
                    type="warning",
                    duration=8,
                )
            save_spec(spec, path)
            saved.set(spec)
            on_disk.set(True)

        @reactive.effect
        def _start() -> None:
            # Open on the tab and theme named in the address, and check the
            # file once if it is already there.
            query = parse_qs(session.clientdata.url_search().lstrip("?"))
            tab = query.get("tab", [""])[0]
            if tab in TABS:
                ui.update_navset("tabs", selected=tab)
            if query.get("theme", [""])[0] == "dark":
                ui.update_dark_mode("dark")
            with reactive.isolate():
                if on_disk() and not checked():
                    run_checks()

        @reactive.effect
        @reactive.event(input.save)
        def _save() -> None:
            write(current())
            run_checks()
            ui.notification_show("Saved and checked.", type="message", duration=3)

        @reactive.effect
        @reactive.event(input.recheck)
        def _recheck() -> None:
            if not on_disk():
                ui.notification_show("Save the spec first.", type="warning")
                return
            run_checks()

        def fill(settings: bool) -> None:
            spec, count = L.apply_fixes(current(), checks(), settings)
            if not count:
                return
            chosen = (L.offered_settings if settings else L.offered)(checks())
            for _, values in chosen:
                for table, key, value in values:
                    target = L.field_id(table, key)
                    if target not in L.FORM_IDS:
                        continue
                    if isinstance(value, bool):
                        ui.update_checkbox(target, value=value)
                    else:
                        ui.update_text(target, value=str(value))
            write(spec)
            run_checks()
            ui.notification_show(
                f"{'Applied' if settings else 'Filled in'} {count} "
                f"{'setting' if settings else 'value'}{'s' if count != 1 else ''} "
                "and saved.",
                type="message",
                duration=4,
            )

        @reactive.effect
        @reactive.event(input.apply)
        def _apply() -> None:
            fill(settings=False)

        @reactive.effect
        @reactive.event(input.apply_settings)
        def _apply_settings() -> None:
            fill(settings=True)

        @reactive.effect
        @reactive.event(input.prompt__render, ignore_init=True)
        def _render_changed() -> None:
            # Prompt pins describe the prompts as rendered before: by another
            # party they render differently (and a text pin cannot be checked
            # when the engine renders), so they no longer apply.
            stale = [
                field
                for field in ("prompt__text_sha256", "prompt__tokens_sha256")
                if input[field]().strip()
            ]
            if not stale:
                return
            for field in stale:
                ui.update_text(field, value="")
            ui.notification_show(
                "The prompt hashes were for the previous setting of who applies "
                "the chat template, so they are cleared. Save and check, then "
                "Fill them in to pin the prompts as they render now.",
                type="message",
                duration=10,
            )

        @reactive.effect
        @reactive.event(input.hash_dataset)
        def _hash_dataset() -> None:
            target = resolve(input.local__dataset_path())
            if not target.is_file():
                ui.notification_show(f"{target} does not exist.", type="error")
                return
            from hermeval import datasets

            ui.update_text("dataset__sha256", value=sha256_file(target))
            try:
                rows = datasets.read_rows(target, input.dataset__format() or None)
            except (OSError, ValueError) as error:
                ui.notification_show(str(error), type="error")
                return
            ui.update_text(
                "dataset__content_sha256", value=datasets.content_sha256(rows)
            )

        @reactive.effect
        @reactive.event(input.hash_model)
        def _hash_model() -> None:
            given = input.local__model_path().strip()
            if not given:
                ui.notification_show(
                    "Enter the model's file or directory first.", type="warning"
                )
                return
            target = resolve(given)
            if not target.exists():
                ui.notification_show(f"{target} does not exist.", type="error")
                return
            with ui.Progress() as progress:
                progress.set(message="Hashing the model")
                if target.is_file() and gguf.is_gguf(target):
                    ui.update_text(
                        "model__weights_sha256", value=gguf.weights_hash(target)
                    )
                else:
                    ui.update_text("model__sha256", value=sha256_path(target))

        @reactive.effect
        @reactive.event(input.render)
        def _render() -> None:
            spec = current()
            items = L.preview_items(
                resolve(input.local__dataset_path()), 1, input.dataset__format() or None
            )
            if not items:
                shown.set(("message", "The dataset file could not be read."))
                return
            if spec["prompt"].get("render") in ("hermeval", "plain"):
                # hermeval applies the template itself, or none is applied:
                # no engine is asked.
                try:
                    messages = _first_messages(spec, path, items[0])
                    if spec["prompt"].get("render") == "plain":
                        finished = messages[-1]["content"]
                    else:
                        finished = template.render(template.find(spec, path), messages)
                except (OSError, ValueError, KeyError) as error:
                    shown.set(("message", f"Could not apply the template: {error}"))
                    return
                count = None
                try:
                    count = engines.text_prompt(
                        spec["local"]["endpoint"].rstrip("/"),
                        spec["engine"]["name"],
                        spec["model"].get("served_name", spec["model"]["name"]),
                        finished,
                    )["token_count"]
                except (OSError, ValueError, KeyError):
                    pass
                shown.set(("text", finished, count))
                return
            try:
                body = runner.request_body(spec, _first_messages(spec, path, items[0]))
                name = spec["engine"]["name"]
                endpoint = spec["local"]["endpoint"].rstrip("/")
                text_ = engines.rendered_text(endpoint, name, body)
                prompt = engines.rendered_prompt(endpoint, name, body)
            except (OSError, ValueError, KeyError) as error:
                shown.set(("message", f"Could not ask the engine: {error}"))
                return
            if prompt is None:
                shown.set(("message", f"{name} cannot report what it renders."))
            elif text_ is None:
                shown.set(
                    (
                        "message",
                        f"{prompt['token_count']} tokens for the first question.",
                    )
                )
            else:
                shown.set(("text", text_, prompt["token_count"]))

        # ---- sidebar

        @render.ui
        def status() -> Tag:
            if not on_disk():
                return tags.div(
                    tags.span("New spec", class_="big"),
                    "Fill in the tabs, then Save and check to create the file.",
                    class_="hv-status pending",
                )
            if unsaved():
                return tags.div(
                    tags.span("Unsaved changes", class_="big"),
                    "Save to check them.",
                    class_="hv-status pending",
                )
            if not checked():
                return tags.div("Not checked yet.", class_="hv-status neutral")
            found = checks()
            stops = sum(check.status == "blocked" for check in found)
            reviews = sum(check.status == "warning" for check in found)
            if stops:
                return tags.div(
                    tags.span("Not ready to run", class_="big"),
                    f"{stops} to fix" + (f", {reviews} to review" if reviews else ""),
                    class_="hv-status bad",
                )
            reached = preflight.level(found)
            following = {"declared": "verified", "verified": "hermetic"}.get(reached)
            missing = preflight.missing_for(found, following) if following else []
            if reached == "hermetic":
                return tags.div(
                    tags.span("Hermetic", _tip(guide.HERMETIC_SHORT), class_="big"),
                    "Ready to run; hermetic if the repeats give identical answers"
                    + (f"; {reviews} to review" if reviews else ".")
                    + (
                        " The answers may not repeat: see the checklist."
                        if any(
                            c.status == "warning" and c.name == "repeatability"
                            for c in found
                        )
                        else ""
                    ),
                    class_="hv-status ok",
                )
            return tags.div(
                tags.span(
                    f"Ready to run: {reached}",
                    _tip(guide.HERMETIC_SHORT),
                    class_="big",
                ),
                f"For {following}: {', '.join(missing)}",
                class_="hv-status pending",
            )

        @render.ui
        def steps() -> Tag:
            rows = []
            for tab, names in TAB_CHECKS.items():
                found = [c.status for c in checks() if c.name in names]
                if not found or unsaved():
                    mark = _badge("none", "not checked")
                else:
                    worst = next(s for s in ("blocked", "warning", "ok") if s in found)
                    mark = _badge(worst)
                rows.append(tags.li(tags.span(tab), mark))
            return tags.ul(*rows, class_="hv-steps")

        @render.ui
        def apply_box() -> Tag | None:
            # A value that would overwrite a pin that no longer matches is
            # not offered here: the change must be accepted on purpose
            # (`hermeval pin --accept`, or the field itself).
            count = sum(len(values) for _, values in L.offered(checks()))
            settings = sum(len(values) for _, values in L.offered_settings(checks()))
            if not (count or settings) or unsaved():
                return None
            parts = [tags.div("Suggested values", class_="hv-section")]
            if count:
                parts += [
                    tags.p(
                        f"The checklist observed {count} value"
                        f"{'s' if count != 1 else ''} to pin (hashes, versions, "
                        "hardware).",
                        class_="hv-hint",
                        style="margin:0 0 .5rem",
                    ),
                    _button_tip(
                        "apply",
                        ui.input_action_button(
                            "apply", "Fill them in", class_="btn-outline-primary"
                        ),
                    ),
                ]
            if settings:
                parts += [
                    tags.p(
                        f"It also suggests {settings} setting"
                        f"{'s' if settings != 1 else ''} that "
                        f"{'change' if settings != 1 else 'changes'} the "
                        "experiment (scoring, repeats, caches, concurrency), so "
                        "they are applied only on purpose.",
                        class_="hv-hint",
                        style="margin:.6rem 0 .5rem",
                    ),
                    _button_tip(
                        "apply_settings",
                        ui.input_action_button(
                            "apply_settings",
                            "Apply the settings",
                            class_="btn-outline-secondary",
                        ),
                    ),
                ]
            return tags.div(*parts)

        # ---- checks

        def cards(names: tuple[str, ...] | None) -> Tag:
            if unsaved():
                return tags.div("Save to check this step.", class_="hv-empty")
            found = [c for c in checks() if names is None or c.name in names]
            if not found:
                return tags.div(
                    "Nothing to show yet: an earlier step needs fixing first "
                    "(see the checklist).",
                    class_="hv-empty",
                )
            return tags.div(
                *[_check_card(check) for check in found], class_="hv-checks"
            )

        @render.ui
        def checks_engine() -> Tag:
            return cards(TAB_CHECKS["Engine"])

        @render.ui
        def checks_model() -> Tag:
            return cards(TAB_CHECKS["Model"])

        @render.ui
        def checks_dataset() -> Tag:
            return cards(TAB_CHECKS["Dataset"])

        @render.ui
        def checks_task() -> Tag:
            return cards(TAB_CHECKS["Task"])

        @render.ui
        def checks_prompt() -> Tag:
            return cards(TAB_CHECKS["Prompt"])

        @render.ui
        def checks_settings() -> Tag:
            return cards(TAB_CHECKS["Settings"])

        @render.ui
        def checklist() -> Tag:
            if unsaved():
                return tags.div("Save to check this step.", class_="hv-empty")
            if not checks():
                return tags.div(
                    "Not checked yet: Save and check, or Check again.",
                    class_="hv-empty",
                )
            return _level_view(L.level_groups(checks()))

        # ---- previews

        @render.ui
        def dataset_where() -> Tag | None:
            """Where the path points, and whether a file is there."""
            from hermeval import datasets

            typed = input.local__dataset_path().strip()
            if not typed:
                return None
            target = resolve(typed)
            if not target.is_file():
                return tags.div(
                    f"Not found: {target}",
                    class_="hv-hint",
                    style="color:var(--hv-bad)",
                )
            try:
                kind = datasets.format_of(target, input.dataset__format() or None)
            except ValueError:
                kind = "?"
            names = {
                "jsonl": "JSON Lines",
                "json": "JSON",
                "parquet": "Parquet",
                "csv": "CSV",
            }
            return tags.div(
                f"Found: {target} ({names.get(kind, kind)})", class_="hv-hint"
            )

        @render.ui
        def hub_saved() -> Tag | None:
            """In Hub mode: the file Download it saved, once it is there."""
            typed = input.local__dataset_path().strip()
            source = input.dataset__source().strip()
            if not (typed and source.startswith("hf://")):
                return None
            target = resolve(typed)
            if not target.is_file():
                return None
            return tags.div(f"Saved as {target}", class_="hv-hint")

        @reactive.effect
        @reactive.event(input.hub_fetch)
        def _hub_fetch() -> None:
            from hermeval import harness, suite

            repository = input.hub_repository().strip()
            revision = input.hub_revision().strip()
            split = input.hub_split().strip()
            config = input.hub_config().strip() or None
            if suite.offline():
                ui.notification_show(
                    "hermeval is offline (--offline): copy the file in instead.",
                    type="warning",
                )
                return
            if not (repository and revision and split):
                ui.notification_show(
                    "Give the repository, the commit and the split.", type="warning"
                )
                return
            name = suite.flat_name(repository, config, split)
            target = path.parent / name
            try:
                with ui.Progress() as progress:
                    progress.set(message="Reading the card", detail=repository)
                    info = harness.dataset_info(repository, revision)
                    if info["gated"]:
                        raise ValueError(
                            f"{repository} is gated: the Hub asks you to accept its "
                            "conditions first, and hermeval downloads without an "
                            "account. Download it yourself, then choose the file "
                            "(Already downloaded)."
                        )
                    progress.set(message="Downloading", detail=f"{repository} {split}")
                    found = harness.fetch_dataset(
                        repository, revision, split, target, config
                    )
            except (OSError, ValueError) as error:
                message = str(error).replace(
                    "choose one with --config", "write one in Configuration"
                )
                ui.notification_show(message, type="error", duration=12)
                return
            where = f"{config}/" if config else ""
            ui.update_text("local__dataset_path", value=name)
            ui.update_text("dataset__sha256", value=found["sha256"])
            ui.update_text("dataset__content_sha256", value=found["content_sha256"])
            ui.update_text(
                "dataset__source", value=f"hf://{repository}@{revision}/{where}{split}"
            )
            # Another dataset than the spec's (or the first one): its name
            # and licence replace the spec's, the licence emptied when the
            # card gives none, so that a run never records another dataset's.
            before = L.hub_parts(input.dataset__source())[0]
            if repository != before or input.dataset__name().strip() in (
                "",
                "my-questions",
            ):
                ui.update_text("dataset__name", value=repository)
            if repository != before or info["licence"]:
                ui.update_text("dataset__licence", value=info["licence"] or "")
            licence = (
                f"Its card gives the licence {info['licence']}; check what it asks"
                if info["licence"]
                else "Its card gives no licence: check it"
            )
            ui.notification_show(
                f"Downloaded {found['rows']} rows to {name}. Save to keep it in the "
                f"spec. {licence}: https://huggingface.co/datasets/{repository}",
                type="message",
                duration=8,
            )

        @render.ui
        def dataset_preview() -> Tag:
            items, error = L.read_preview(
                resolve(input.local__dataset_path()),
                3,
                input.dataset__format() or None,
            )
            if error:
                return tags.div(
                    f"The file cannot be read: {error}", class_="hv-hint hv-warn"
                )
            if not items:
                return tags.div(
                    "No preview: the file is not there yet.", class_="hv-empty"
                )
            question = input.scoring__question_field().strip() or "question"
            answer = input.scoring__answer_field().strip() or "answer"

            fields = L.preview_fields(
                input.scoring__method(),
                question,
                answer,
                input.scoring__choices_field(),
            )

            rows = [
                tags.tr(*(tags.td(L.preview_cell(item, f)) for f in fields))
                for item in items
            ]
            return tags.div(
                tags.div("First items", class_="hv-out-label"),
                tags.table(
                    tags.thead(tags.tr(*(tags.th(f) for f in fields))),
                    tags.tbody(*rows),
                    class_="hv-table",
                ),
            )

        @render.ui
        def prompt_preview() -> Tag:
            items = L.preview_items(
                resolve(input.local__dataset_path()), 1, input.dataset__format() or None
            )
            question = input.scoring__question_field().strip() or "question"
            sample = str(items[0].get(question, "")) if items else "(your question)"
            prompt = {
                "system": input.prompt__system(),
                "template": input.prompt__template() or "{question}",
            }
            messages = runner.render_messages(prompt, sample)
            if items:
                # As the task reads the item: a harness task's own text, and
                # the choices of a multiple-choice question.
                try:
                    messages = _first_messages(
                        {**current(), "prompt": prompt}, path, items[0]
                    )
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            return tags.div(
                tags.div("Messages for the first question", class_="hv-out-label"),
                *[
                    tags.div(
                        tags.span(message["role"], class_="role"),
                        tags.div(message["content"], class_="content"),
                        class_="hv-message",
                    )
                    for message in messages
                ],
            )

        @render.ui
        def rendered() -> Tag | None:
            result = shown()
            if result is None:
                return None
            if result[0] == "message":
                return tags.div(result[1], class_="hv-empty")
            return tags.div(
                tags.div(
                    (
                        f"What the model receives ({result[2]} tokens)"
                        if result[2] is not None
                        else "What the model receives"
                    ),
                    class_="hv-out-label",
                ),
                tags.div(result[1], class_="hv-out"),
            )

        @render.ui
        def spec_file() -> Tag:
            spec = current()
            complete = all(table in spec for table in REQUIRED_TABLES)
            return tags.div(
                tags.div("Spec hash", class_="hv-out-label"),
                tags.div(
                    spec_hash(spec) if complete else "(the spec is not complete yet)",
                    class_="hv-file",
                    style="max-width:56rem;margin-bottom:.6rem",
                ),
                tags.div(
                    "Unsaved: this is what Save will write."
                    if unsaved()
                    else "As saved.",
                    class_="hv-hint",
                    style="margin:0 0 .4rem",
                ),
                tags.div(dump_spec(spec), class_="hv-out"),
            )

    # The suite's job, shared by every browser window like the run's.
    suite_state: dict[str, Any] = {}
    suite_cancel = threading.Event()
    return App(
        app_ui,
        server_with_runs(server, path, lock, cancel, state, suite_state, suite_cancel),
    )


def server_with_runs(
    server: Any,
    path: Path,
    lock: threading.Lock,
    cancel: threading.Event,
    state: dict[str, Any],
    suite_state: dict[str, Any] | None = None,
    suite_cancel: threading.Event | None = None,
) -> Any:
    """The form's server, with the Run, Suite and Compare tabs added."""
    suite_state = {} if suite_state is None else suite_state
    suite_cancel = threading.Event() if suite_cancel is None else suite_cancel

    def full(input: Any, output: Any, session: Any) -> None:
        server(input, output, session)
        runs = reactive.value([])
        # Bumped by every refresh, so the analyses read the results again.
        version = reactive.value(0)
        # Changed when a run is started or stopped, so the status redraws.
        nudged = reactive.value(0)

        def folder() -> Path:
            return (
                path.parent / (input.results_folder().strip() or "results")
            ).resolve()

        # ---- Run

        def on_start(directory: Path, stored: int, total: int) -> None:
            right = 0
            responses = directory / "responses.jsonl"
            if stored and responses.is_file():
                with open(responses, encoding="utf-8") as file:
                    right = sum(
                        json.loads(line)["correct"] for line in file if line.strip()
                    )
            with lock:
                state.update(
                    directory=str(directory),
                    stored=stored,
                    resumed=stored,
                    total=total,
                    right=right,
                    started=time.monotonic(),
                )

        def on_progress(stored: int, total: int, record: dict) -> None:
            with lock:
                state["stored"] = stored
                state["right"] = state.get("right", 0) + bool(record["correct"])
                state["last"] = record["text"]

        def work(folder_now: Path, anyway: bool, mismatch: bool = False) -> None:
            try:
                directory = runner.run(
                    path,
                    folder_now,
                    progress=on_progress,
                    cancel=cancel,
                    on_start=on_start,
                    resume_anyway=anyway,
                    allow_mismatch=mismatch,
                )
                outcome = {"status": "finished", "directory": str(directory)}
            except runner.Stopped as stopped:
                outcome = {"status": "stopped", "directory": str(stopped.directory)}
            except Exception as error:  # shown to the user, not raised
                outcome = {"status": "failed", "error": str(error)}
            with lock:
                state.update(outcome)
                state["ended"] = time.monotonic()

        @reactive.effect
        @reactive.event(input.run_start)
        def _run_start() -> None:
            # One job at a time on the engine, across Run and Suite.
            holder = busy()
            if holder:
                ui.notification_show(
                    "The suite is running: stop it first, or wait for it."
                    if holder == "suite"
                    else "A run is already going.",
                    type="warning",
                )
                return
            if not path.exists():
                ui.notification_show("Save the spec first.", type="warning")
                return
            found = preflight.preflight(path, allow_mismatch=input.allow_mismatch())
            if preflight.blocked(found):
                ui.notification_show(
                    "The checklist has items to fix before the run can start.",
                    type="error",
                )
                ui.update_navset("tabs", selected="Checklist")
                return
            cancel.clear()
            thread = threading.Thread(
                target=work,
                args=(folder(), input.resume_anyway(), input.allow_mismatch()),
                daemon=True,
            )
            with lock:
                state.clear()
                state.update(status="running", thread=thread, stored=0, total=0)
            thread.start()
            nudged.set(nudged() + 1)

        @reactive.effect
        @reactive.event(input.run_stop)
        def _run_stop() -> None:
            cancel.set()
            nudged.set(nudged() + 1)
            ui.notification_show(
                "Stopping after the answers already asked for.", type="message"
            )

        # ---- Suite (one job at a time, shared with Run)

        def suite_paths() -> tuple[Path, Path]:
            data = path.parent / (input.suite_data().strip() or "data")
            out = path.parent / (input.suite_out().strip() or "core-results")
            return data.resolve(), out.resolve()

        def busy() -> str | None:
            with lock:
                return L.running_job(state, suite_state)

        def suite_job(kind: str, data: Path, out: Path, options: dict) -> None:
            from hermeval import core, suite

            def note(line: str) -> None:
                with lock:
                    suite_state.setdefault("log", []).append(line)

            def on_task(number: int, total: int, name: str) -> None:
                with lock:
                    # Until the task's own count arrives (`on_start`, after its
                    # checks), it is "starting", not the last task's count.
                    suite_state.update(
                        task=number, tasks=total, name=name, stored=0, total=None
                    )

            def on_progress(stored: int, total: int, record: dict) -> None:
                with lock:
                    suite_state.update(stored=stored, total=total)

            def on_start(directory: Path, stored: int, total: int) -> None:
                # A task already (partly) answered starts at its stored count.
                with lock:
                    suite_state.update(stored=stored, total=total)

            try:
                if kind == "fetch":
                    selected = core.chosen(options["only"])
                    missing = {
                        v.name
                        for v in core.check_data(data, selected)
                        if v.status == "missing"
                    }
                    for line in suite.fetch(core.lock_path(), data, missing):
                        note(line)
                    outcome = {"status": "fetched"}
                else:
                    summary = core.run_suite(
                        path, data, out, say=note, cancel=suite_cancel,
                        on_task=on_task, progress=on_progress, on_start=on_start,
                        **options,
                    )  # fmt: skip
                    outcome = {"status": "finished", "summary": summary}
            except runner.Stopped:
                outcome = {"status": "stopped"}
            except Exception as error:  # shown to the user, not raised
                outcome = {"status": "failed", "error": str(error)}
            with lock:
                suite_state.update(outcome)

        def suite_options() -> dict:
            only = list(input.suite_benchmarks() or [])
            return {
                "only": only,
                "limit": int(input.suite_limit() or 0) or None,
                "repeats": int(input.suite_repeats() or 0) or None,
                "allow_mismatch": input.allow_mismatch(),
                "resume_anyway": input.resume_anyway(),
                "timeout": float(input.suite_timeout() or 600),
            }

        def start_suite(kind: str) -> None:
            holder = busy()
            if holder:
                ui.notification_show(
                    "A run is going on the Run tab: stop it first, or wait for it."
                    if holder == "run"
                    else "The suite is already running.",
                    type="warning",
                )
                return
            if not path.exists():
                ui.notification_show("Save the spec first.", type="warning")
                return
            options = suite_options()
            if not options["only"]:
                ui.notification_show("Choose at least one benchmark.", type="warning")
                return
            data, out = suite_paths()
            if kind == "fetch":
                options = {"only": options["only"]}
            suite_cancel.clear()
            thread = threading.Thread(
                target=suite_job, args=(kind, data, out, options), daemon=True
            )
            with lock:
                suite_state.clear()
                suite_state.update(status=kind, thread=thread, log=[])
            thread.start()
            suite_nudged.set(suite_nudged() + 1)

        suite_nudged = reactive.value(0)
        checked_data = reactive.value(None)

        @reactive.effect
        @reactive.event(input.suite_check)
        def _suite_check() -> None:
            from hermeval import core

            only = list(input.suite_benchmarks() or [])
            if not only:
                ui.notification_show("Choose at least one benchmark.", type="warning")
                return
            data, _ = suite_paths()
            limit = int(input.suite_limit() or 0) or None
            checked_data.set(
                (data, core.check_data(data, core.chosen(only), False, limit))
            )

        @reactive.effect
        @reactive.event(input.suite_fetch)
        def _suite_fetch() -> None:
            start_suite("fetch")

        @reactive.effect
        def _suite_refresh() -> None:
            # After a fetch, the data list is checked again, so it does not
            # still say "missing".
            suite_nudged()
            with lock:
                status = suite_state.get("status")
                done = suite_state.get("rechecked")
            if status == "fetch":
                reactive.invalidate_later(1)
            if status == "fetched" and not done:
                with lock:
                    suite_state["rechecked"] = True
                from hermeval import core

                with reactive.isolate():
                    only = list(input.suite_benchmarks() or [])
                    data, _ = suite_paths()
                    limit = int(input.suite_limit() or 0) or None
                checked_data.set(
                    (data, core.check_data(data, core.chosen(only), False, limit))
                )

        @reactive.effect
        @reactive.event(input.suite_start)
        def _suite_start() -> None:
            start_suite("run")

        @reactive.effect
        @reactive.event(input.suite_stop)
        def _suite_stop() -> None:
            suite_cancel.set()
            suite_nudged.set(suite_nudged() + 1)
            ui.notification_show(
                "Stopping after the answers already asked for.", type="message"
            )

        @render.ui
        def suite_data_status() -> Tag:
            found = checked_data()
            if found is None:
                return tags.div()
            data, verdicts = found
            counts: dict[str, int] = {}
            for verdict in verdicts:
                counts[verdict.status] = counts.get(verdict.status, 0) + 1
            rows = [
                tags.tr(
                    tags.td(v.status),
                    tags.td(v.name),
                    tags.td(
                        v.message.replace(
                            "fetch it with `hermeval suite fetch",
                            "press Fetch missing, or fetch it with `hermeval suite fetch",
                        )
                    ),
                )
                for v in verdicts
                if v.status not in ("ok", "same-content")
            ]
            summary = ", ".join(f"{n} {status}" for status, n in sorted(counts.items()))
            return tags.div(
                tags.div("Data", class_="hv-out-label"),
                # The path as it is, not in the label's capitals.
                tags.div(
                    f"{data}: {summary}", class_="hv-hint", style="margin:0 0 .4rem"
                ),
                tags.table(tags.tbody(*rows), class_="hv-table")
                if rows
                else tags.div(),
            )

        @render.ui
        def suite_status() -> Tag:
            suite_nudged()
            with lock:
                now = dict(suite_state)
                log = list(suite_state.get("log") or [])
            status = now.get("status")
            if status in ("run", "fetch"):
                reactive.invalidate_later(1)
            if not status:
                saved = L.saved_suite_summary(suite_paths()[1])
                if saved:
                    from hermeval import core

                    return tags.div(
                        tags.div(
                            "The last suite run saved in the results folder. Run "
                            "the suite to continue or repeat it.",
                            class_="hv-status neutral",
                        ),
                        _report_table(core.as_markdown(saved)),
                        class_="hv-run",
                    )
                return tags.div(
                    "No suite run yet. Save the spec, check the data, then press "
                    "Run the suite.",
                    class_="hv-empty",
                )
            parts: list[Any] = []
            if status == "fetch":
                parts.append(tags.div("Fetching", class_="hv-status pending"))
            elif status == "run":
                task, tasks = now.get("task"), now.get("tasks")
                where = (
                    f"task {task} of {tasks}: {now.get('name')}, "
                    + (
                        f"{now.get('stored', 0)} of {now['total']} answers"
                        if now.get("total")
                        else "starting"
                    )
                    if task
                    else "checking the data and the engine"
                )
                parts.append(tags.div(f"Running: {where}", class_="hv-status pending"))
            elif status == "failed":
                parts.append(
                    tags.div(f"Failed: {now.get('error')}", class_="hv-status bad")
                )
            elif status == "stopped":
                parts.append(
                    tags.div(
                        "Stopped. Run the suite again to continue.",
                        class_="hv-status neutral",
                    )
                )
            elif status == "fetched":
                parts.append(tags.div("Fetched.", class_="hv-status ok"))
            if log:
                parts.append(tags.div("\n".join(log[-12:]), class_="hv-out"))
            summary = now.get("summary")
            if status == "finished" and summary:
                from hermeval import core

                parts.append(tags.div("Finished", class_="hv-status ok"))
                parts.append(_report_table(core.as_markdown(summary)))
            return tags.div(*parts, class_="hv-run")

        @render.ui
        def run_status() -> Tag:
            nudged()
            with lock:
                now = dict(state)
            if now["status"] == "running":
                reactive.invalidate_later(1)
            if now["status"] == "idle":
                return tags.div(
                    "No run yet. Save and check the spec, then press Run.",
                    class_="hv-empty",
                )
            total, stored = now.get("total") or 0, now.get("stored") or 0
            share = stored / total if total else 0
            right = now.get("right", 0)
            elapsed = L.elapsed_seconds(
                now.get("started"), now.get("ended"), time.monotonic()
            )
            fresh = stored - now.get("resumed", 0)
            left = (
                f", about {round(elapsed / fresh * (total - stored))} s left"
                if now["status"] == "running" and fresh and total > stored
                else ""
            )
            box = {
                "running": ("Running", "pending"),
                "finished": ("Finished", "ok"),
                "stopped": ("Stopped: start again to continue", "neutral"),
                "failed": ("Failed", "bad"),
            }[now["status"]]
            parts = [
                tags.div(tags.span(box[0], class_="big"), class_=f"hv-status {box[1]}"),
            ]
            if now["status"] == "failed":
                parts.append(tags.div(now.get("error", ""), class_="hv-out"))
                return tags.div(*parts, class_="hv-run")
            if now["status"] == "running" and not total:
                parts.append(
                    tags.div(
                        "Starting: checking the spec and preparing the prompts.",
                        class_="hv-hint",
                        style="margin:.4rem 0 .8rem",
                    )
                )
                return tags.div(*parts, class_="hv-run")
            parts += [
                tags.div(
                    tags.div(style=f"width:{100 * share:.1f}%"), class_="hv-progress"
                ),
                tags.div(
                    f"{stored} of {total} answers"
                    + (
                        f" (continued from {now['resumed']})"
                        if now.get("resumed")
                        else ""
                    )
                    + f"; {right} right"
                    + (" so far" if now["status"] == "running" else "")
                    + (f" ({100 * right / stored:.0f}%)" if stored else "")
                    + f"; {elapsed:.0f} s{left}",
                    class_="hv-hint",
                    style="margin:.4rem 0 .8rem",
                ),
            ]
            if now.get("last"):
                parts += [
                    tags.div("Last answer", class_="hv-out-label"),
                    tags.div(now["last"][-600:], class_="hv-message"),
                ]
            if now.get("directory"):
                parts += [
                    tags.div("Results", class_="hv-out-label"),
                    tags.div(
                        now["directory"], class_="hv-file", style="max-width:56rem"
                    ),
                ]
            if now["status"] == "finished":
                summary = Path(now["directory"]) / "summary.json"
                if summary.is_file():
                    found = json.loads(summary.read_text())

                    def value(key, scale=1.0, unit=""):
                        number = found.get(key)
                        return "–" if number is None else f"{scale * number:.1f}{unit}"

                    parts.append(
                        tags.table(
                            tags.tbody(
                                tags.tr(
                                    tags.th("Score"), tags.td(value("score", 100, "%"))
                                ),
                                tags.tr(
                                    tags.th("95% interval"),
                                    tags.td(
                                        f"{value('interval_low', 100)} to "
                                        f"{value('interval_high', 100)}"
                                    ),
                                ),
                                tags.tr(
                                    tags.th("Answers changed between repeats"),
                                    tags.td(value("answers_changed", 100, "%")),
                                ),
                                tags.tr(
                                    tags.th("Seconds per answer"),
                                    tags.td(value("seconds_mean")),
                                ),
                                tags.tr(
                                    tags.th("Level"),
                                    tags.td(
                                        found.get("level")
                                        or ("yes" if found.get("hermetic") else "no")
                                    ),
                                ),
                                tags.tr(
                                    tags.th("Comparable"),
                                    tags.td(
                                        "no: other data than the pin"
                                        if found.get("comparable") is False
                                        else "yes"
                                    ),
                                ),
                            ),
                            class_="hv-table",
                            style="max-width:30rem;margin-top:1rem",
                        )
                    )
                parts.append(
                    ui.input_action_button(
                        "run_compare", "Compare this run", class_="btn-outline-primary"
                    )
                )
            return tags.div(*parts, class_="hv-run")

        @reactive.effect
        @reactive.event(input.run_compare)
        def _run_compare() -> None:
            with lock:
                directory = state.get("directory")
            refresh(prefer=directory)
            ui.update_navset("tabs", selected="Compare")

        # ---- Compare

        def label(run: dict) -> str:
            mark = "" if run["finished"] else " (unfinished)"
            return f"{run['name']}: {run['engine']}, {run['answers']} answers{mark}"

        def refresh(prefer: str | None = None) -> None:
            found = L.list_runs(folder())
            runs.set(found)
            # The analyses read the results files again: a run that finished
            # since they were drawn is shown as it is now.
            with reactive.isolate():
                version.set(version() + 1)
            choices = {run["path"]: label(run) for run in found}
            with reactive.isolate():
                baseline = input.compare_baseline()
                others = list(input.compare_others() or [])
            if baseline not in choices:
                # The newest finished run (the list is newest first), else the
                # newest.
                baseline = next(
                    (run["path"] for run in found if run["finished"]),
                    next(iter(choices), None),
                )
            if prefer in choices and baseline in (prefer, None):
                # A run to compare is compared against another run.
                baseline = next((p for p in choices if p != prefer), prefer)
            others = [o for o in others if o in choices and o != baseline]
            if prefer in choices and prefer != baseline and prefer not in others:
                others.append(prefer)
            ui.update_select("compare_baseline", choices=choices, selected=baseline)
            ui.update_selectize("compare_others", choices=choices, selected=others)

        @reactive.effect
        @reactive.event(input.compare_refresh, input.tabs)
        def _refresh() -> None:
            if input.tabs() == "Compare" or input.compare_refresh():
                refresh()

        def chosen() -> list[str]:
            baseline = input.compare_baseline()
            if not baseline:
                return []
            others = [o for o in (input.compare_others() or []) if o != baseline]
            return [baseline, *others]

        @render.ui
        def compare_report() -> Tag:
            version()
            directories = chosen()
            if not directories:
                return tags.div(
                    "Choose a baseline run, and the runs to compare with it."
                    if runs()
                    else "No runs found in the results folder yet.",
                    class_="hv-empty",
                )
            try:
                text = report.table(directories)
                # Options of the command line, which the UI does not have.
                for flag in (
                    " (`--adjust none` reports p unadjusted)",
                    "; `--margin` tests equivalence",
                ):
                    text = text.replace(flag, "")
                return _report_table(text)
            except ValueError as error:
                return tags.div(f"Cannot compare: {error}", class_="hv-empty")

        @render.download(filename="hermeval-report.json")
        def compare_json():
            yield report.as_json(chosen())

        @render.download(filename="hermeval-report.csv")
        def compare_csv():
            yield report.as_csv(chosen())

        @reactive.effect
        def _side_choices() -> None:
            others = [
                o
                for o in (input.compare_others() or [])
                if o != input.compare_baseline()
            ]
            names = {o: Path(o).name for o in others}
            with reactive.isolate():
                keep = input.side_run()
            ui.update_select(
                "side_run",
                choices=names,
                selected=keep if keep in names else next(iter(names), None),
            )

        @render.ui
        def side_by_side() -> Tag:
            version()
            baseline, other = input.compare_baseline(), input.side_run()
            if not baseline or not other:
                return tags.div(
                    "Choose a run to compare with the baseline.", class_="hv-empty"
                )
            try:
                rows = L.side_by_side(baseline, other, input.side_only())
            except ValueError as error:
                return tags.div(f"Cannot compare: {error}", class_="hv-empty")
            if not rows:
                return tags.div(
                    "Every answer is the same in both runs.", class_="hv-empty"
                )

            def verdict(correct: bool) -> Tag:
                return _badge(
                    "ok" if correct else "blocked", "right" if correct else "wrong"
                )

            cards = []
            for row in rows[:30]:
                where = (
                    f"they part at token {row['parted_at_token']}"
                    if row["parted_at_token"] is not None
                    else ("identical" if row["same"] else "they differ")
                )
                cards.append(
                    tags.div(
                        tags.div(
                            tags.b(f"Question {row['item'] + 1}"),
                            f": {where}",
                            class_="hv-hint",
                            style="margin:0 0 .3rem",
                        ),
                        tags.div(
                            row["question"]
                            if len(row["question"]) <= 300
                            else row["question"][:297] + "...",
                            class_="hv-question",
                        ),
                        tags.div(
                            tags.div(
                                tags.div(
                                    "Baseline ",
                                    verdict(row["baseline_correct"]),
                                    class_="hv-out-label",
                                ),
                                _pair(row["baseline"], row["shared"]),
                            ),
                            tags.div(
                                tags.div(
                                    "Compared ",
                                    verdict(row["other_correct"]),
                                    class_="hv-out-label",
                                ),
                                _pair(row["other"], row["shared"]),
                            ),
                            class_="hv-pair",
                        ),
                        class_="hv-check",
                        style="display:block",
                    )
                )
            more = len(rows) - 30
            note = [tags.div(f"and {more} more", class_="hv-hint")] if more > 0 else []
            return tags.div(
                tags.div(
                    f"{len(rows)} question{'s' if len(rows) != 1 else ''}. "
                    "The highlighted part is where the two answers stop being the same.",
                    class_="hv-hint",
                ),
                tags.div(*cards, class_="hv-checks"),
                *note,
            )

    return full
