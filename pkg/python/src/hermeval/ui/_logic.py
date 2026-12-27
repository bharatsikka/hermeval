# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""What the UI does to a spec, without Shiny: fields, defaults, fixes."""

import json
from pathlib import Path
from typing import Any

from hermeval import preflight
from hermeval.spec import load_spec

ENGINES = {
    # name: (label, default endpoint)
    "llama.cpp": ("llama.cpp", "http://127.0.0.1:8080/v1"),
    "ollama": ("Ollama", "http://127.0.0.1:11434/v1"),
    "vllm": ("vLLM", "http://127.0.0.1:8000/v1"),
    "sglang": ("SGLang", "http://127.0.0.1:30000/v1"),
    "transformers": ("transformers (reference)", "http://127.0.0.1:8100/v1"),
    "hosted": ("Hosted service", "https://"),
}

# Every field the UI edits: (table, key, kind). Kinds: text, area, int,
# float, bool, select. A field left empty is left out of the spec.
FIELDS = [
    ("run", "name", "text"),
    ("local", "endpoint", "text"),
    ("local", "dataset_path", "text"),
    ("local", "model_path", "text"),
    ("local", "api_key_env", "text"),
    ("engine", "name", "select"),
    ("engine", "version", "text"),
    ("engine", "flags", "text"),
    ("engine", "provider", "text"),
    ("model", "name", "text"),
    ("model", "served_name", "text"),
    ("model", "format", "select"),
    ("model", "quantisation", "text"),
    ("model", "weights_sha256", "text"),
    ("model", "sha256", "text"),
    ("dataset", "name", "text"),
    ("dataset", "items", "int"),
    ("dataset", "sha256", "text"),
    ("dataset", "content_sha256", "text"),
    ("dataset", "source", "text"),
    ("dataset", "format", "text"),
    ("dataset", "licence", "text"),
    ("prompt", "system", "area"),
    ("prompt", "template", "area"),
    ("prompt", "render", "select"),
    ("prompt", "chat_template_path", "text"),
    ("prompt", "text_sha256", "text"),
    ("prompt", "tokens_sha256", "text"),
    ("settings", "temperature", "float"),
    ("settings", "seed", "int"),
    ("settings", "top_p", "float"),
    ("settings", "max_tokens", "int"),
    ("settings", "context_length", "int"),
    ("settings", "cache_prompt", "bool"),
    ("settings", "logprobs", "bool"),
    ("settings", "stream", "bool"),
    ("scoring", "question_field", "text"),
    ("scoring", "answer_field", "text"),
    ("scoring", "method", "select"),
    ("scoring", "choices_field", "text"),
    ("scoring", "choice_continuation", "select"),
    ("scoring", "pattern", "text"),
    ("scoring", "normalise", "texts"),
    ("scoring", "threshold", "float"),
    ("local", "task_path", "text"),
    ("task", "name", "text"),
    ("task", "version", "text"),
    ("task", "sha256", "text"),
    ("task", "num_fewshot", "int"),
    ("determinism", "repeats", "int"),
    ("determinism", "seeds", "ints"),
    ("determinism", "cold_start", "bool"),
    ("batching", "concurrency", "int"),
]

# The fields that have an input in the form (`served_name` is edited in the
# file only: the form's model name is the name the engine serves).
FORM_FIELDS = [f for f in FIELDS if (f[0], f[1]) != ("model", "served_name")]

FORM_IDS = {f"{table}__{key}" for table, key, _ in FORM_FIELDS}

# What a field means when the spec does not have it. Such a value is not
# written unless the spec already had the key, so opening a spec and saving
# it unchanged leaves its hash alone.
DEFAULTS = {
    ("batching", "concurrency"): 1,
    ("determinism", "repeats"): 1,
    ("determinism", "cold_start"): False,
    ("settings", "cache_prompt"): True,
    ("settings", "logprobs"): False,
    ("settings", "stream"): False,
    ("dataset", "items"): 0,
    ("model", "format"): "gguf",
    ("prompt", "render"): "engine",
    ("scoring", "method"): "last_number",
    ("scoring", "choice_continuation"): "text",
}

# The scoring methods, as the form names them.
METHODS = {
    "last_number": "The last number",
    "gsm8k": "A number, as GSM8K's study reads it",
    "exact_match": "Exact match",
    "regex": "Exact match of what a pattern reads",
    "token_f1": "Token F1 (graded)",
    "rouge_l": "ROUGE-L (graded)",
    "bleu": "BLEU (graded)",
    "multiple_choice": "Multiple choice: the model writes a letter",
    "choice_logprob": "Multiple choice by probability (vLLM, SGLang, transformers)",
}

# The order of tables in a saved file.
TABLES = ["run", "local", "engine", "model", "dataset", "prompt", "settings",
          "scoring", "task", "determinism", "batching", "hardware"]  # fmt: skip

NEW_SPEC: dict[str, dict[str, Any]] = {
    "run": {"name": "my-run"},
    "local": {"endpoint": ENGINES["llama.cpp"][1], "dataset_path": "questions.jsonl"},
    "engine": {"name": "llama.cpp", "version": ""},
    "model": {"name": "my-model", "format": "gguf"},
    # A few questions to start with, not the whole file by surprise.
    "dataset": {"name": "my-questions", "items": 20},
    "prompt": {
        "system": "Solve the problem step by step. End with the final number "
        "alone on the last line.",
        "template": "{question}",
    },
    # One pass, without token probabilities: a first run that finishes in
    # minutes on a laptop. Repeats and token probabilities are a click away.
    "settings": {
        "temperature": 0.0,
        "seed": 0,
        "max_tokens": 512,
        "cache_prompt": False,
    },
    # The quick start's questions are GSM8K's: read the number as its study
    # does (after ####, in \boxed{}, after "The answer is"), not merely the
    # last number, which the first review showed to be fragile.
    "scoring": {"method": "gsm8k"},
}


def field_id(table: str, key: str) -> str:
    return f"{table}__{key}"


def read_or_new(path: str | Path) -> dict[str, Any]:
    """The spec at `path`, or a starting spec when there is no file yet."""
    import tomllib

    path = Path(path)
    if not path.exists():
        return json.loads(json.dumps(NEW_SPEC))
    try:
        return load_spec(path)
    except tomllib.TOMLDecodeError as error:
        raise ValueError(
            f"{path} is not valid TOML ({error}); correct it, or start the UI "
            "on another file"
        ) from None
    except ValueError:
        # A file with tables missing: edit what is there.
        with open(path, "rb") as file:
            return tomllib.load(file)


def has_comments(path: str | Path) -> bool:
    """Whether a spec file has comments, which saving from the UI drops."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return False
    return any(
        line.lstrip().startswith("#") or " #" in line for line in text.splitlines()
    )


def to_form(spec: dict[str, Any]) -> dict[str, Any]:
    """The form's values for a spec, by field id."""
    values = {}
    for table, key, kind in FORM_FIELDS:
        value = spec.get(table, {}).get(key, DEFAULTS.get((table, key)))
        if kind == "ints":
            value = ", ".join(str(seed) for seed in value or [])
        if kind == "texts":
            value = ", ".join([value] if isinstance(value, str) else value or [])
        if value is None and kind in ("text", "area", "select"):
            value = ""
        values[field_id(table, key)] = value
    return values


def from_form(base: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """The spec after the form's `values` (by field id) are put into `base`.

    Keys the form does not know are kept. An empty text or number removes
    its key, and so does a value that only repeats the default when the
    spec did not have the key. `cache_prompt` is for llama.cpp only.
    """
    spec = {table: dict(content) for table, content in base.items()}
    engine = values.get(field_id("engine", "name"), "")
    for table, key, kind in FORM_FIELDS:
        if field_id(table, key) not in values:
            continue
        value = values[field_id(table, key)]
        if isinstance(value, str):
            value = value.strip()
        keep = value not in (None, "")
        if keep and kind == "int":
            value = int(value)
        if keep and kind == "float":
            value = float(value)
        if keep and kind == "bool":
            value = bool(value)
        if keep and kind == "texts":
            value = [part.strip() for part in value.split(",") if part.strip()]
            keep = bool(value)
        if keep and kind == "ints":
            # Whole numbers only; anything else typed in is left out.
            value = [
                int(part)
                for part in value.replace(",", " ").split()
                if part.lstrip("-").isdigit()
            ]
            keep = bool(value)
        had = key in base.get(table, {})
        if keep and not had and value == DEFAULTS.get((table, key), object()):
            keep = False
        if (table, key) == ("settings", "cache_prompt") and engine != "llama.cpp":
            keep = False
        if (table, key) == ("dataset", "items") and not value:
            keep = False
        if (table, key) == ("settings", "stream"):
            keep = bool(value)
        if (table, key) == ("engine", "provider") and engine != "hosted":
            keep = keep and key in base.get(table, {})
        if (table, key) == ("settings", "logprobs"):
            # Recording token probabilities means asking for the five most
            # probable tokens too, which the token-level comparisons use.
            keep = bool(value)
            if keep:
                spec.setdefault("settings", {}).setdefault("top_logprobs", 5)
            else:
                spec.get("settings", {}).pop("top_logprobs", None)
        if keep:
            spec.setdefault(table, {})[key] = value
        else:
            spec.get(table, {}).pop(key, None)
    # A harness task file makes the spec a harness task; without one there
    # is no [task].
    if field_id("local", "task_path") in values:
        if spec.get("local", {}).get("task_path"):
            spec.setdefault("task", {}).setdefault("source", "lm-evaluation-harness")
        else:
            spec.pop("task", None)
    ordered = {table: spec[table] for table in TABLES if spec.get(table)}
    ordered.update({t: c for t, c in spec.items() if t not in ordered and c})
    return ordered


def offered(checks: list, accept: bool = False, settings: bool = False) -> list:
    """The suggested values to fill in, as (check, [(table, key, value)]):
    what hermeval observed (hashes, versions, hardware), not choices about
    the experiment (settings, unless `settings`), and not values of checks
    that block, which would overwrite a pin that no longer matches (unless
    `accept`)."""
    from hermeval.preflight import is_setting

    found = []
    for check in checks:
        if not check.apply or (check.status == "blocked" and not accept):
            continue
        values = [v for v in check.apply if settings or not is_setting(v[0], v[1])]
        if values:
            found.append((check, values))
    return found


def offered_settings(checks: list) -> list:
    """The suggested settings alone (repeats, cache_prompt, ...), which the
    UI applies with a button of their own."""
    from hermeval.preflight import is_setting

    found = []
    for check in checks:
        if not check.apply or check.status == "blocked":
            continue
        values = [v for v in check.apply if is_setting(v[0], v[1])]
        if values:
            found.append((check, values))
    return found


def apply_fixes(
    spec: dict[str, Any], checks: list, settings: bool = False
) -> tuple[dict[str, Any], int]:
    """The spec with the suggested values set (see `offered`; with
    `settings`, the suggested settings alone); and how many."""
    spec = {table: dict(content) for table, content in spec.items()}
    count = 0
    chosen = offered_settings(checks) if settings else offered(checks)
    for _, values in chosen:
        for table, key, value in values:
            spec.setdefault(table, {})[key] = value
            count += 1
    return spec, count


def read_preview(
    path: Path, count: int = 3, declared_format: str | None = None
) -> tuple[list[dict[str, Any]], str | None]:
    """The first items of a dataset file (JSON Lines, JSON, Parquet or CSV),
    and why it cannot be read when it cannot (None when it is not there). A
    JSON Lines file is read only as far as needed."""
    from hermeval import datasets

    path = Path(path)
    if not path.is_file():
        return [], None
    try:
        if datasets.format_of(path, declared_format) != "jsonl":
            return datasets.read_rows(path, declared_format)[:count], None
        items = []
        with open(path, encoding="utf-8") as file:
            for number, line in enumerate(file, start=1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                except ValueError as error:
                    return items, f"line {number} is not JSON ({error})"
                if not isinstance(item, dict):
                    return items, f"line {number} is not a JSON object"
                items.append(item)
                if len(items) == count:
                    break
    except (OSError, ValueError) as error:
        return [], str(error)
    return items, None


def preview_items(
    path: Path, count: int = 3, declared_format: str | None = None
) -> list[dict[str, Any]]:
    """The first items of a dataset file; empty when it cannot be read."""
    return read_preview(path, count, declared_format)[0]


CHOICE_METHODS = ("multiple_choice", "choice_logprob")


def preview_fields(
    method: str, question: str, answer: str, choices_field: str
) -> list[str]:
    """The dataset preview's columns: the question, for multiple choice the
    choices, and the reference answer."""
    fields = [question.strip() or "question"]
    if method in CHOICE_METHODS:
        fields.append(choices_field.strip() or "choices")
    return fields + [answer.strip() or "answer"]


def preview_cell(item: dict[str, Any], field: str, width: int = 220) -> str:
    """One preview cell: a list (the choices) joined, long text shortened."""
    value = item.get(field, "(no such field)")
    if isinstance(value, list):
        value = "; ".join(str(v) for v in value)
    value = str(value)
    return value if len(value) <= width else value[:width] + "…"


def elapsed_seconds(started: float | None, ended: float | None, clock: float) -> float:
    """Seconds a run has taken, from one reading of the clock; never below
    zero (two readings could put "now" before "started", shown as "-0 s")."""
    if started is None:
        return 0.0
    return max(0.0, (ended or clock) - started)


# ---- The checklist, by level

LEVEL_TEXT = {
    "declared": (
        "Declared",
        "Needs the spec complete, and nothing in the checklist that blocks the run.",
    ),
    "verified": (
        "Verified",
        "The dataset, the weights the engine reports it loaded and the rendered "
        "prompt are pinned by hash and match.",
    ),
    "hermetic": (
        "Hermetic",
        "Also the hardware, the engine's build and hermeval's environment are "
        "pinned, nothing makes answers unrepeatable, and the run asks each "
        "question at least twice; a finished run keeps this level only if its "
        "repeats gave identical answers.",
    ),
    "reproduced": (
        "Reproduced",
        "Another installation of hermeval, ideally on another machine, ran the "
        "same spec hermetically and gave byte-identical answers. The checklist "
        "cannot award this: compare the two runs in Compare, or with "
        "`hermeval report`.",
    ),
}


def level_groups(checks: list) -> list[dict[str, Any]]:
    """The checklist arranged by the level each item counts towards.

    One entry per level, in order, with `items` (the checks it needs),
    `todo` (how many are not ok), `blocked` (how many stop the run) and a
    `state`: "reached", "next" (the first level not reached), "blocked"
    (something stops the run), "later" (beyond the next level) or "compare"
    (reproduced, which only a comparison of runs awards). Items that no
    level needs, such as the engine answering or the dataset's format, count
    towards *declared*.
    """
    verified = list(preflight.VERIFIED_NEEDS)
    if any(check.name == "few-shot" for check in checks):
        verified.append("few-shot")
    hermetic = [
        name
        for name in (*preflight.HERMETIC_NEEDS, *preflight.HERMETIC_CLEAN)
        if name not in verified
    ]
    hermetic = list(dict.fromkeys(hermetic))
    named = {
        "verified": verified,
        "hermetic": hermetic,
    }
    by_level: dict[str, list] = {level: [] for level in preflight.LEVELS}
    for check in checks:
        level = next(
            (lvl for lvl, names in named.items() if check.name in names), "declared"
        )
        by_level[level].append(check)
    reached = preflight.level(checks)
    order = list(preflight.LEVELS)
    reached_index = order.index(reached) if reached else -1
    groups = []
    for index, level in enumerate(order):
        items = by_level[level]
        todo = sum(check.status != preflight.OK for check in items)
        if level == "hermetic":
            # A deterministic mode taken from engine.flags, not seen running.
            todo += sum(
                check.status == preflight.OK
                and check.basis == "declared"
                and check.name == "deterministic mode"
                for check in items
            )
        stops = sum(check.status == preflight.BLOCKED for check in items)
        if level == "reproduced":
            state = "compare"
        elif reached is None and (stops or index == 0):
            state = "blocked"
        elif index <= reached_index:
            state = "reached"
        elif index == reached_index + 1:
            state = "next"
        else:
            state = "later"
        title, means = LEVEL_TEXT[level]
        groups.append(
            {
                "level": level,
                "title": title,
                "means": means,
                "items": items,
                "todo": todo,
                "blocked": stops,
                "state": state,
            }
        )
    return groups


# ---- Run and Compare


def list_runs(folder: str | Path) -> list[dict[str, Any]]:
    """The result directories in `folder`, newest first."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    found = []
    for directory in folder.iterdir():
        manifest_path = directory / "manifest.json"
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text())
        except ValueError:
            continue
        responses = directory / "responses.jsonl"
        answers = 0
        if responses.is_file():
            with open(responses, encoding="utf-8") as file:
                answers = sum(1 for line in file if line.strip())
        engine = manifest.get("spec", {}).get("engine", {})
        found.append(
            {
                "name": directory.name,
                "path": str(directory),
                "engine": engine.get("name", ""),
                "started_at": manifest.get("started_at", ""),
                "answers": answers,
                "finished": (directory / "summary.json").is_file(),
                "hermetic": bool(manifest.get("hermetic")),
            }
        )
    return sorted(found, key=lambda run: run["started_at"], reverse=True)


def question_of(record: dict[str, Any]) -> str:
    """The question an answer was to, as sent: the last message, or the
    finished prompt text."""
    if record.get("question"):
        return str(record["question"])
    request = record.get("request") or {}
    messages = request.get("messages")
    if messages:
        return str(messages[-1].get("content", ""))
    if request.get("prompt"):
        return str(request["prompt"])
    return f"question {record.get('item', '?') + 1}"


def side_by_side(
    baseline: str | Path, other: str | Path, only_different: bool = True
) -> list[dict[str, Any]]:
    """Each question's answer in two runs (first pass of each), with where
    the answers part: the characters they share before the first difference,
    and the token there when token probabilities were recorded."""
    from hermeval import metrics

    first = metrics.load(baseline)["passes"][0]["records"]
    second = metrics.load(other)["passes"][0]["records"]
    # The same refusal as the report's: answers to different questions are
    # not shown side by side.
    if len(first) != len(second) or any(
        x.get("item_sha256")
        and y.get("item_sha256")
        and x["item_sha256"] != y["item_sha256"]
        for x, y in zip(first, second, strict=False)
    ):
        raise ValueError(
            f"{Path(other).name} and {Path(baseline).name} are on different items"
        )
    rows = []
    for a, b in zip(first, second, strict=False):
        same = a["text"] == b["text"]
        if only_different and same:
            continue
        shared = 0
        for x, y in zip(a["text"], b["text"], strict=False):
            if x != y:
                break
            shared += 1
        parted = metrics.divergence(a, b)
        rows.append(
            {
                "item": a["item"],
                "question": question_of(a),
                "baseline": a["text"],
                "other": b["text"],
                "shared": shared,
                "same": same,
                "baseline_correct": a["correct"],
                "other_correct": b["correct"],
                "parted_at_token": parted[0] if parted and parted[1] < 1.0 else None,
            }
        )
    return rows


def hub_parts(source: str) -> tuple[str, str, str, str]:
    """hf://<repository>@<commit>/[<config>/]<split> as its four parts."""
    if not source.startswith("hf://") or "@" not in source:
        return "", "", "", ""
    repository, _, rest = source[len("hf://") :].partition("@")
    revision, _, where = rest.partition("/")
    parts = where.split("/")
    split = parts[-1] if parts and parts[-1] else ""
    config = "/".join(parts[:-1])
    return repository, revision, config, split


def running_job(run_state: dict[str, Any], suite_state: dict[str, Any]) -> str | None:
    """Which job holds the engine: "run" (the Run tab), "suite", or None.
    One at a time across both tabs, so that no run's timing or batching is
    changed by another."""
    for name, state in (("run", run_state), ("suite", suite_state)):
        thread = state.get("thread")
        if thread is not None and thread.is_alive():
            return name
    return None


def saved_suite_note(summary: dict[str, Any]) -> str:
    """What the Suite tab says above a saved summary: that running continues
    or repeats it, or, when it is another version of the suite than the one
    the tab runs (the default), that running here does not continue it."""
    from hermeval import core

    default = f"{core.NAME}-{core.VERSION}"
    saved = summary.get("suite")
    if saved in (None, default):
        return (
            "The last suite run saved in the results folder. Run the suite to "
            "continue or repeat it."
        )
    return (
        f"The last suite run saved in the results folder is {saved}'s. This tab "
        f"runs {default}: running the suite here adds {default}'s tasks and "
        "replaces this summary, and it stops first if the folder holds runs "
        "scored by answer probability before hermeval 0.8.0, unless Continue a "
        "run started on another setup is ticked. For a clean run, choose "
        f"another results folder. To continue {saved}, run it from the command "
        f"line: `hermeval suite core ENGINE.toml --suite {saved} --data DATA "
        "--out RESULTS`, with this spec, data folder and results folder."
    )


def saved_suite_summary(out: str | Path) -> dict[str, Any] | None:
    """The summary a finished suite run left in its results folder
    (`summary.json`), for the Suite tab to show when this session has not
    run the suite yet; None when there is none or it cannot be read."""
    path = Path(out) / "summary.json"
    try:
        summary = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(summary, dict) or not isinstance(summary.get("benchmarks"), list):
        return None
    return summary
