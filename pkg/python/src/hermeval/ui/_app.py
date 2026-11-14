# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The UI as a Shiny for Python app.

One tab per part of a spec, each showing the checks that concern it; a
checklist of everything; and the file that results. The app edits the same
TOML file the command line reads.
"""

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from htmltools import HTML, Tag, tags
from shiny import App, reactive, render, ui

from hermeval import engines, gguf, preflight, runner, template
from hermeval.spec import (
    REQUIRED_TABLES,
    dump_spec,
    save_spec,
    sha256_file,
    sha256_path,
    spec_hash,
)
from hermeval.ui import _logic as L

ASSETS = Path(__file__).parent / "assets"
TABS = ["Engine", "Model", "Dataset", "Prompt", "Settings", "Checklist", "Spec file"]
# The checks shown on each tab, by name.
TAB_CHECKS = {
    "Engine": ("engine", "served model", "engine version", "environment"),
    "Model": ("weights",),
    "Dataset": ("dataset", "dataset format"),
    "Prompt": ("prompt",),
    "Settings": ("repeatability", "hidden defaults", "token detail"),
}
STATUS_WORD = {"ok": "ok", "warning": "to review", "blocked": "to fix"}
_LOGO = (
    '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<rect x="4" y="10" width="16" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>'
    '<path d="M12 14v2"/></svg>'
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


def _lede(text: str) -> Tag:
    return tags.p(text, class_="hv-lede")


def _hint(text: str) -> Tag:
    return tags.p(text, class_="hv-hint")


def _page(path: Path, start: dict[str, Any]) -> Tag:
    """The page, with the form filled from `start` (values by field id)."""

    def text(table: str, key: str, label: str, placeholder: str = "") -> Tag:
        return ui.input_text(
            L.field_id(table, key),
            label,
            value=start[L.field_id(table, key)],
            placeholder=placeholder,
        )

    def number(table: str, key: str, label: str, **limits: Any) -> Tag:
        return ui.input_numeric(
            L.field_id(table, key), label, value=start[L.field_id(table, key)], **limits
        )

    def area(table: str, key: str, label: str, rows: int) -> Tag:
        return ui.input_text_area(
            L.field_id(table, key),
            label,
            value=start[L.field_id(table, key)],
            rows=rows,
            width="100%",
        )

    def box(table: str, key: str, label: str) -> Tag:
        return ui.input_checkbox(
            L.field_id(table, key), label, value=bool(start[L.field_id(table, key)])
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
                "Engine",
                {name: label for name, (label, _) in L.ENGINES.items()},
                selected=start["engine__name"],
            ),
            text("local", "endpoint", "Address", "http://127.0.0.1:8080/v1"),
            text("engine", "version", "Version", "for example 9190"),
            text("engine", "flags", "How it was started", "-c 4096 -np 1"),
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
                "Format",
                {"gguf": "GGUF", "safetensors": "safetensors", "mlx": "MLX"},
                selected=start["model__format"] or "gguf",
            ),
            text("model", "quantisation", "Quantisation", "for example Q4_K_M"),
            text("local", "model_path", "Model file or directory", "model.gguf"),
            class_="hv-grid",
        ),
        tags.div(
            tags.div(
                text("model", "weights_sha256", "Weights hash (GGUF files)"),
                class_="hv-mono",
                style="flex:1",
            ),
            ui.input_action_button(
                "hash_model", "Hash the model", class_="btn-outline-secondary"
            ),
            class_="hv-row",
        ),
        tags.div(
            text("model", "sha256", "File or directory hash (other formats)"),
            class_="hv-mono hv-wide",
        ),
        _hint(
            "Fill in one of the two hashes. The button computes it from the "
            "path above; the checklist also offers the hash of what the engine "
            "loaded."
        ),
        ui.output_ui("checks_model"),
    )
    dataset_tab = ui.nav_panel(
        "Dataset",
        _lede(
            "The questions, as a JSON Lines file: one question per line, with "
            "its reference answer. An answer counts as right when the last "
            "number in the model's reply equals the number after #### in the "
            "reference."
        ),
        tags.div(
            text("dataset", "name", "Name", "my-questions"),
            text("local", "dataset_path", "File", "questions.jsonl"),
            number("dataset", "items", "Use the first (0 for all)", min=0),
            tags.div(),
            text("scoring", "question_field", "Question field", "question"),
            text("scoring", "answer_field", "Answer field", "answer"),
            class_="hv-grid",
        ),
        tags.div(
            tags.div(
                text("dataset", "sha256", "File hash"), class_="hv-mono", style="flex:1"
            ),
            ui.input_action_button(
                "hash_dataset", "Hash the file", class_="btn-outline-secondary"
            ),
            class_="hv-row",
        ),
        ui.output_ui("dataset_preview"),
        ui.output_ui("checks_dataset"),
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
                "Who applies the model's chat template",
                {
                    "engine": "The engine (messages are sent)",
                    "hermeval": "hermeval (finished text is sent, as the published studies do)",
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
        ui.input_action_button(
            "render",
            "Show what the model receives",
            class_="btn-outline-secondary mb-3",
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
            "Everything the run depends on, in the order to fix it. A blocked "
            "item stops the run; an item to review does not, but leaves "
            "something unpinned or unrepeatable."
        ),
        ui.output_ui("checklist"),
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
        ui.input_action_button("save", "Save and check", class_="btn-primary"),
        ui.input_action_button(
            "recheck", "Check again", class_="btn-outline-secondary"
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
        ui.head_content(ui.include_css(ASSETS / "ui.css", method="inline")),
        ui.navset_card_tab(
            engine_tab,
            model_tab,
            dataset_tab,
            prompt_tab,
            settings_tab,
            checklist_tab,
            file_tab,
            id="tabs",
        ),
        title=tags.div(
            title,
            tags.div(ui.input_dark_mode(id="dark"), style="margin-left:auto"),
            style="display:flex;align-items:center;width:100%",
        ),
        window_title="hermeval",
        fillable=False,
    )


def make_app(path: str | Path) -> App:
    path = Path(path).resolve()

    def app_ui(request: Any) -> Tag:
        # Built for each browser session, so a reload shows the file as it
        # is now, not as it was when the app started.
        return _page(path, L.to_form(L.read_or_new(path)))

    def server(input: Any, output: Any, session: Any) -> None:
        saved = reactive.value(L.read_or_new(path))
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
                ui.update_navs("tabs", selected=tab)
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

        @reactive.effect
        @reactive.event(input.apply)
        def _apply() -> None:
            spec, count = L.apply_fixes(current(), checks())
            if not count:
                return
            for check in checks():
                for table, key, value in check.apply:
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
                f"Filled in {count} value{'s' if count != 1 else ''} and saved.",
                type="message",
                duration=4,
            )

        @reactive.effect
        @reactive.event(input.hash_dataset)
        def _hash_dataset() -> None:
            target = resolve(input.local__dataset_path())
            if not target.is_file():
                ui.notification_show(f"{target} does not exist.", type="error")
                return
            ui.update_text("dataset__sha256", value=sha256_file(target))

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
            items = L.preview_items(resolve(input.local__dataset_path()), 1)
            if not items:
                shown.set(("message", "The dataset file could not be read."))
                return
            field = spec.get("scoring", {}).get("question_field", "question")
            if spec["prompt"].get("render") == "hermeval":
                # hermeval applies the template itself: no engine is asked.
                try:
                    found = template.find(spec, path)
                    finished = template.render(
                        found,
                        runner.render_messages(spec["prompt"], str(items[0][field])),
                    )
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
                body = runner.request_body(
                    spec, runner.render_messages(spec["prompt"], str(items[0][field]))
                )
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
            if preflight.hermetic(found):
                return tags.div(
                    tags.span("Hermetic", class_="big"),
                    "Ready to run" + (f"; {reviews} to review" if reviews else "."),
                    class_="hv-status ok",
                )
            return tags.div(
                tags.span("Ready to run, not hermetic", class_="big"),
                f"{reviews} to review",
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
            count = sum(len(check.apply) for check in checks())
            if not count or unsaved():
                return None
            return tags.div(
                tags.div("Suggested values", class_="hv-section"),
                tags.p(
                    f"The checklist offers {count} value{'s' if count != 1 else ''} "
                    "(hashes it observed, settings for repeatable answers).",
                    class_="hv-hint",
                    style="margin:0 0 .5rem",
                ),
                ui.input_action_button(
                    "apply", "Fill them in", class_="btn-outline-primary"
                ),
            )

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
        def checks_prompt() -> Tag:
            return cards(TAB_CHECKS["Prompt"])

        @render.ui
        def checks_settings() -> Tag:
            return cards(TAB_CHECKS["Settings"])

        @render.ui
        def checklist() -> Tag:
            return cards(None)

        # ---- previews

        @render.ui
        def dataset_preview() -> Tag:
            items = L.preview_items(resolve(input.local__dataset_path()))
            if not items:
                return tags.div(
                    "No preview: the file is not there yet.", class_="hv-empty"
                )
            question = input.scoring__question_field().strip() or "question"
            answer = input.scoring__answer_field().strip() or "answer"

            def cell(item: dict, field: str) -> str:
                value = str(item.get(field, "(no such field)"))
                return value if len(value) <= 220 else value[:220] + "…"

            rows = [
                tags.tr(tags.td(cell(item, question)), tags.td(cell(item, answer)))
                for item in items
            ]
            return tags.div(
                tags.div("First items", class_="hv-out-label"),
                tags.table(
                    tags.thead(tags.tr(tags.th(question), tags.th(answer))),
                    tags.tbody(*rows),
                    class_="hv-table",
                ),
            )

        @render.ui
        def prompt_preview() -> Tag:
            items = L.preview_items(resolve(input.local__dataset_path()), 1)
            question = input.scoring__question_field().strip() or "question"
            sample = str(items[0].get(question, "")) if items else "(your question)"
            prompt = {
                "system": input.prompt__system(),
                "template": input.prompt__template() or "{question}",
            }
            messages = runner.render_messages(prompt, sample)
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

    return App(app_ui, server)
