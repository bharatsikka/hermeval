# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The checklist: is this spec ready to run, and if not, what to do.

`preflight` never raises for a problem the user can fix. It returns one
`Check` per thing looked at, each with a status and, when something is
wrong, the step that fixes it. The command line and the UI both show this
list.
"""

import json
import os
import shutil
import re
import tomllib
import urllib.error
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from hermeval import engines, machine, manifest
from hermeval.spec import (
    REQUIRED_TABLES,
    canonical_json,
    problems,
    sha256_file,
    sha256_text,
)

OK, WARNING, BLOCKED = "ok", "warning", "blocked"

# How each engine is started, shown when it cannot be reached.
START = {
    "llama.cpp": 'llama-server -m "$PWD/<model.gguf>" --port <port> -c 4096 -np 1',
    "hosted": "check the address and that the service is up",
    "ollama": "ollama serve",
    "vllm": "vllm serve <model directory> --port <port>",
    "sglang": "python -m sglang.launch_server --model-path <model directory>",
    "transformers": "hermeval reference-server <model directory> --port 8100",
}


@dataclass
class Check:
    name: str
    status: str  # "ok", "warning" or "blocked"
    message: str
    fix: str = ""
    # Values that carry out the fix: (table, key, value) to set in the spec.
    apply: list[tuple[str, str, Any]] = field(default_factory=list)
    # How an item that is ok was established: "verified" (compared with what
    # the engine, the process or a file reports) or "declared" (taken from
    # the spec, such as engine.flags, because nothing reports it). Empty
    # for items where the difference does not arise.
    basis: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_setting(table: str, key: str) -> bool:
    """Whether a suggested value is a choice about the experiment rather than
    something hermeval observed (a hash, a version, the hardware): a setting
    in [settings] (other than the context length the engine reports) or
    [determinism], how answers are scored ([scoring]), how requests are
    sent ([batching]), who applies the chat template (`prompt.render`) and
    how many questions are asked (`dataset.items`).
    `hermeval pin` and the UI fill in observations; settings only when
    asked."""
    if table in ("settings", "determinism"):
        return key != "context_length"
    # How many questions are asked is what is measured, too.
    return table in ("scoring", "batching") or (table, key) in (
        ("prompt", "render"),
        ("dataset", "items"),
    )


def blocked(checks: list[Check]) -> bool:
    """True when at least one check stops the run."""
    return any(check.status == BLOCKED for check in checks)


# The levels a run reaches, in order. *Reproduced* is awarded only by
# `hermeval report`, which can compare runs from two machines.
LEVELS = ("declared", "verified", "hermetic", "reproduced")

# What each level needs beyond the one below it: checklist items that must
# be ok (present, and with no warning under the same name).
VERIFIED_NEEDS = ("dataset", "weights", "prompt")
HERMETIC_NEEDS = ("hardware", "engine build", "environment", "repeats")
# Items that must have no warning for *hermetic*.
HERMETIC_CLEAN = (
    "repeatability",
    "deterministic mode",
    "engine flags",
    "hidden defaults",
    "start token",
    # The engine's prompt is the model's own template (where it can be seen).
    "chat template",
    "hardware",
    "engine build",
    "environment",
)


def _ok(checks: list[Check], name: str) -> bool:
    found = [check for check in checks if check.name == name]
    return bool(found) and all(check.status == OK for check in found)


def missing_for(checks: list[Check], target: str) -> list[str]:
    """The checklist items that keep a run below `target` ("verified" or
    "hermetic"), by name."""
    names = list(VERIFIED_NEEDS)
    # Few-shot examples, when used, are pinned like the dataset.
    if any(check.name == "few-shot" for check in checks):
        names.append("few-shot")
    if target == "hermetic":
        for name in HERMETIC_NEEDS + HERMETIC_CLEAN:
            if name not in names:
                names.append(name)
    missing = []
    for name in names:
        present = [check for check in checks if check.name == name]
        if name in VERIFIED_NEEDS or name in HERMETIC_NEEDS or name == "few-shot":
            if not _ok(checks, name):
                missing.append(name)
        elif any(check.status != OK for check in present):
            missing.append(name)
    if target == "hermetic":
        # A deterministic mode taken from engine.flags, not seen running.
        if any(
            check.name == "deterministic mode" and check.basis == "declared"
            for check in checks
        ):
            if "deterministic mode" not in missing:
                missing.append("deterministic mode")
    return missing


def level(checks: list[Check]) -> str | None:
    """The level a run of these checks reaches before any answer: None when
    something blocks it, else "declared", "verified" or "hermetic".

    - declared: the spec is complete and nothing blocks the run.
    - verified: the dataset, the weights the engine reports and the
      rendered prompt are pinned by hash and match.
    - hermetic: also the hardware is pinned and matches, the engine's build
      is identified, hermeval's environment is pinned, nothing makes
      answers unrepeatable, and a deterministic mode, where batching needs
      one, is seen running rather than only declared. A finished run keeps
      *hermetic* only if its repeats gave identical answers (see
      `metrics.final_level`).
    """
    if blocked(checks):
        return None
    if missing_for(checks, "verified"):
        return "declared"
    if missing_for(checks, "hermetic"):
        return "verified"
    return "hermetic"


def hermetic(checks: list[Check]) -> bool:
    """True when the checks reach the *hermetic* level (before 0.4.0: when
    the dataset and weights were verified; that is now *verified*, with the
    prompt as well)."""
    return level(checks) == "hermetic"


def preflight(
    spec_path: str | Path, keep: dict | None = None, allow_mismatch: bool = False
) -> list[Check]:
    """Every check for the spec at `spec_path`, in the order a user fixes them.

    `keep`, if given, receives the prompts as rendered for the checks (with
    the spec and the dataset's hash they were rendered from), so that a run
    can use them instead of rendering every prompt again.
    """
    spec_path = Path(spec_path).resolve()
    checks: list[Check] = []
    add = lambda *arguments, **named: checks.append(Check(*arguments, **named))  # noqa: E731

    # The spec file itself.
    try:
        with open(spec_path, "rb") as file:
            spec = tomllib.load(file)
    except FileNotFoundError:
        add("spec", BLOCKED, f"{spec_path} does not exist", "Create the spec file.")
        return checks
    except tomllib.TOMLDecodeError as error:
        add("spec", BLOCKED, f"not valid TOML: {error}", "Correct the file's syntax.")
        return checks
    errors, warnings = problems(spec)
    for message in errors:
        add(
            "spec",
            BLOCKED,
            message,
            "Correct the spec; every key is listed at https://github.com/bharatsikka/hermeval/blob/main/docs/outputs.md#the-spec",
        )
    if errors:
        return checks
    missing = [table for table in REQUIRED_TABLES if table not in spec]
    local = spec.get("local", {})
    missing += [
        f"local.{key}" for key in ("endpoint", "dataset_path") if key not in local
    ]
    if missing:
        add(
            "spec",
            BLOCKED,
            f"missing: {', '.join(missing)}",
            "Add them; see the example spec in the README.",
        )
        return checks
    add("spec", OK, "has every required table, and every key is known")
    for message in warnings:
        add("spec", WARNING, message, "Check the name if it is meant for hermeval.")

    try:
        engines.use_key(spec["local"]["endpoint"].rstrip("/"), local.get("api_key_env"))
    except ValueError as error:
        add(
            "api key",
            BLOCKED,
            str(error),
            f"Set it before running: export {local.get('api_key_env')}=...",
        )
        return checks

    task = _task(spec, spec_path, add)
    _dataset(spec, spec_path, add, task, allow_mismatch)
    _fewshot(spec, spec_path, add, task)
    _licence(spec, add)
    _ignored_settings(spec, add)
    reachable = _engine(spec, add)
    configuration = None
    if reachable:
        _engine_version(spec, add)
        configuration = engines.configuration(
            spec["local"]["endpoint"].rstrip("/"), spec["engine"]["name"]
        )
        _context_length(spec, add, configuration)
        _engine_flags(spec, add, configuration)
        _weights(spec, add)
        _prompts(spec, spec_path, add, keep, task)
        _hidden_defaults(spec, add, task)
    endpoint = spec["local"]["endpoint"].rstrip("/")
    process = (
        machine.engine_process(endpoint)
        if reachable and spec["engine"]["name"] != "hosted"
        else None
    )
    _repeatability(spec, add, configuration, task, process)
    if reachable:
        _vllm_sampling_defaults(spec, spec_path, add, process, task)
        _precision(spec, spec_path, add, configuration)
        _kernels(spec, add, configuration, process)
        _engine_build(spec, spec_path, add, process)
    _hardware(spec, add)
    _repeats(spec, add)
    if machine.fingerprint() is None:
        add(
            "installation id",
            WARNING,
            "hermeval's cache cannot be written, so this installation has no id "
            "and its runs cannot be shown as reproduced on another one",
            f"Make {machine.cache_directory()} writable, or set XDG_CACHE_HOME.",
        )
    _hosted(spec, add)
    _token_detail(spec, add, task)
    _environment(add)
    if any(c.name == "comparability" for c in checks):
        # Other data, allowed (--allow-mismatch): its prompts differ from
        # the pinned ones because its questions do. The run is already marked
        # not comparable, so that difference is not a second item to fix.
        for check in checks:
            if check.name == "prompt" and check.status == BLOCKED:
                check.status = WARNING
                check.message += (
                    " (other data than the pin, allowed with --allow-mismatch: "
                    "not comparable)"
                )
    return checks


# The tables an engine-only spec needs, for checking an engine another tool
# (lm-evaluation-harness) will evaluate.
ENGINE_ONLY_TABLES = ("local", "engine", "model")


def engine_checks(spec_path: str | Path) -> list[Check]:
    """The checks that are about the engine, the weights, the hardware and
    the environment, not about hermeval's own dataset, prompt or task: for a
    spec of only [local] endpoint, [engine], [model] and, for the hermetic
    level, [hardware]. Used before another tool evaluates the same engine
    (`hermeval harness`). The engine's sampling defaults are checked as if
    the requests set nothing, since the other tool's requests are its own."""
    spec_path = Path(spec_path).resolve()
    checks: list[Check] = []
    add = lambda *arguments, **named: checks.append(Check(*arguments, **named))  # noqa: E731
    try:
        with open(spec_path, "rb") as file:
            spec = tomllib.load(file)
    except (FileNotFoundError, tomllib.TOMLDecodeError) as error:
        add("spec", BLOCKED, f"{spec_path}: {error}", "Correct the spec file.")
        return checks
    missing = [t for t in ENGINE_ONLY_TABLES if t not in spec]
    if missing or "endpoint" not in spec.get("local", {}):
        add(
            "spec",
            BLOCKED,
            "an engine spec needs [local] endpoint, [engine] and [model]"
            + (f"; missing: {', '.join(missing)}" if missing else ""),
            "Add them; [hardware] too, for the hermetic level.",
        )
        return checks
    spec.setdefault("settings", {})
    spec.setdefault("prompt", {})
    spec.setdefault("dataset", {})
    spec["_declared_only"] = True
    add("spec", OK, "an engine spec: the engine, the weights, hardware, environment")
    reachable = _engine(spec, add)
    configuration = None
    endpoint = spec["local"]["endpoint"].rstrip("/")
    if reachable:
        _engine_version(spec, add)
        configuration = engines.configuration(endpoint, spec["engine"]["name"])
        _engine_flags(spec, add, configuration)
        _weights(spec, add)
    process = (
        machine.engine_process(endpoint)
        if reachable and spec["engine"]["name"] != "hosted"
        else None
    )
    if reachable:
        _vllm_sampling_defaults(spec, spec_path, add, process)
        _precision(spec, spec_path, add, configuration)
        _kernels(spec, add, configuration, process)
        _engine_build(spec, spec_path, add, process)
    _hardware(spec, add)
    _hosted(spec, add)
    _environment(add)
    return checks


def _rows_check(spec, spec_path, rows) -> tuple[bool, str] | None:
    """With local.rows_path (each pinned row's hash): whether the rows the
    run asks are the pinned ones, and which rows of the file differ; None
    without it, or when it cannot be read."""
    from hermeval import datasets

    where = spec["local"].get("rows_path")
    if not where:
        return None
    try:
        locked = datasets.read_row_hashes(Path(spec_path).parent / where)
    except OSError:
        return None
    return datasets.rows_asked_match(rows, locked, spec["dataset"].get("items"))


def _mismatch(add, allow: bool, message: str) -> None:
    """Other data than the pin: blocked, or with `--allow-mismatch` run but
    marked not comparable (never only warned)."""
    if allow:
        add(
            "dataset",
            WARNING,
            message + "; run anyway (--allow-mismatch): the results are marked not "
            "comparable",
            "Use the pinned data to make the results comparable.",
        )
        add(
            "comparability",
            WARNING,
            "not comparable: the dataset is not the pinned one",
            "",
        )
    else:
        add(
            "dataset",
            BLOCKED,
            message,
            "Use the pinned data, or if this data is intended, pin it (a new "
            "evaluation), or run with --allow-mismatch to mark the results not "
            "comparable.",
        )


def _task(spec, spec_path, add):
    """The task: what is asked and how answers are scored. For a task file
    of lm-evaluation-harness, that hermeval can run all of it, and its pin.
    Returns the task, or None when it cannot be run."""
    from hermeval import task as tasks

    try:
        task = tasks.from_spec(spec, spec_path)
    except tasks.TaskError as error:
        add(
            "task",
            BLOCKED,
            str(error),
            "Correct the task, or see what is supported: "
            "https://github.com/bharatsikka/hermeval/blob/main/docs/outputs.md#tasks",
        )
        return None
    name = spec["engine"]["name"]
    render = spec["prompt"].get("render", "engine")
    better = tasks.suggested_method(spec)
    if better:
        add(
            "task",
            WARNING,
            f"answers are scored by the last number in them (the default); for "
            f"this dataset {better} reads the answer more reliably",
            f'Add to [scoring]: method = "{better}"',
            [("scoring", "method", better)],
        )
    if task.harness:
        info = task.harness
        declared = spec["task"].get("sha256")
        what = (
            f"lm-evaluation-harness task {info['name']} (version {info['version']}, "
            f"{info['output_type']}, "
            + (
                f"{info['num_fewshot']} examples before each question)"
                if info.get("num_fewshot")
                else "zero-shot)"
            )
        )
        if not declared:
            add(
                "task",
                WARNING,
                f"{what}; the task file is not pinned",
                f'Add to [task]: sha256 = "{info["sha256"]}"',
                [("task", "sha256", info["sha256"])],
            )
        else:
            add("task", OK, f"{what}; the task file matches the declared hash")
        for key in ("name", "version"):
            if not spec["task"].get(key) and info[key] is not None:
                add(
                    "task",
                    WARNING,
                    f"task.{key} is not declared; the task file says {info[key]}",
                    f'Add to [task]: {key} = "{info[key]}"',
                    [("task", key, str(info[key]))],
                )
        for note in task.notes:
            add("task", WARNING, note, "The report covers that pipeline only.")
        split = spec["dataset"].get("split")
        wanted = info.get("test_split") or info.get("validation_split")
        if split and wanted and split != wanted:
            add(
                "task",
                WARNING,
                f"[dataset] split is {split}, the harness evaluates {wanted}",
                "Use the split the harness evaluates, or note why not.",
            )
        _generation(spec, add, info.get("generation"))
    else:
        add("task", OK, f"answers are scored by {task.method}")
    if task.kind == "loglikelihood":
        if name in engines.NO_PROMPT_LOGPROBS:
            add(
                "task",
                BLOCKED,
                engines.NO_PROMPT_LOGPROBS[name],
                "Use vLLM, SGLang or the transformers reference engine "
                "(`hermeval reference-server`, which runs on a CPU too), which "
                "report the log-probabilities of prompt tokens, or a task where "
                "the model writes its answer "
                '(scoring.method = "multiple_choice").',
            )
        if render == "engine":
            add(
                "task",
                BLOCKED,
                "multiple choice by probability scores text, but prompt.render is "
                '"engine"',
                'Set [prompt] render = "plain" (the prompt as it is, as the harness '
                'sends it to a base model) or "hermeval" (with the chat template).',
                [("prompt", "render", "plain")],
            )
    return task


def _generation(spec, add, generation) -> None:
    """What a harness task asks of generation, against [settings]."""
    if not generation:
        return
    settings = spec["settings"]
    stop = settings.get("stop")
    stop = [stop] if isinstance(stop, str) else stop
    if stop != generation["until"]:
        add(
            "task",
            WARNING,
            f"the task stops answers at {generation['until']}, settings.stop is "
            f"{stop if stop is not None else 'not set'}",
            "Set settings.stop as the task does.",
            [("settings", "stop", generation["until"])],
        )
    if settings.get("max_tokens") != generation["max_gen_toks"]:
        add(
            "task",
            WARNING,
            f"the task allows answers of {generation['max_gen_toks']} tokens, "
            f"settings.max_tokens is {settings.get('max_tokens', 'not set')}",
            "Set settings.max_tokens as the task does.",
            [("settings", "max_tokens", generation["max_gen_toks"])],
        )
    if generation.get("do_sample"):
        add(
            "task",
            WARNING,
            "the task samples its answers (do_sample = true)",
            "Check settings.temperature against the task's.",
        )


# Words in a licence that say it does not allow commercial use.
_NON_COMMERCIAL = re.compile(
    r"(?:^|[^a-z])nc(?:[^a-z]|$)|non-?commercial|research[- ]only|"
    r"academic[- ]only|not for commercial",
    re.IGNORECASE,
)


def commercial_use(licence: str | None) -> bool | None:
    """Whether a licence allows commercial use: False when it says it does
    not (a Creative Commons NC licence, "research only"), None when it is
    not recorded or not known, True otherwise."""
    if not licence or licence.strip().lower() in ("unknown", "other", "none"):
        return None
    return not _NON_COMMERCIAL.search(licence)


def _fewshot(spec, spec_path, add, task) -> None:
    """The worked examples before each question: the file pinned by hash,
    and none of them among the questions asked."""
    harness_shots = (task.harness or {}).get("num_fewshot") if task else None
    count = spec["prompt"].get("fewshot", 0) or harness_shots or 0
    if not count or task is None:
        return
    from hermeval import runner

    try:
        shots = [] if harness_shots else runner.load_fewshot(spec, spec_path, task)
    except (OSError, ValueError, KeyError) as error:
        add(
            "few-shot",
            BLOCKED,
            str(error),
            "Correct [prompt] fewshot or local.fewshot_path.",
        )
        return
    path = (Path(spec_path).parent / spec["local"]["fewshot_path"]).resolve()
    observed = sha256_file(path)
    declared = spec["prompt"].get("fewshot_sha256")
    if not declared:
        add(
            "few-shot",
            WARNING,
            f"{_count(count, 'example')} from {spec['local']['fewshot_path']}; not pinned",
            f'Add to [prompt]: fewshot_sha256 = "{observed}"',
            [("prompt", "fewshot_sha256", observed)],
        )
    elif declared != observed:
        add(
            "few-shot",
            BLOCKED,
            f"the examples file hashes to {observed}, the spec declares {declared}",
            "Restore the examples file, or if the change is intended, set "
            f'[prompt] fewshot_sha256 = "{observed}"',
        )
        return
    else:
        add(
            "few-shot",
            OK,
            f"{_count(count, 'example')}"
            + (
                f" before each question, drawn as lm-evaluation-harness draws them "
                f"({task.harness['fewshot_sampler']} sampler, seed "
                f"{task.harness['fewshot_seed']})"
                if harness_shots
                else ""
            )
            + ", as declared",
            basis="verified",
        )
    try:
        dataset = (Path(spec_path).parent / spec["local"]["dataset_path"]).resolve()
        items = runner.load_items(
            dataset, spec["dataset"].get("items"), spec["dataset"].get("format")
        )
        asked = {task.question(item) for item in items}
    except (OSError, ValueError, KeyError):
        return
    if harness_shots:
        # The harness drops a question drawn as its own example, so an
        # overlap leaves that question one example short of the harness's
        # (when the few-shot split differs from the one evaluated).
        if observed == sha256_file(dataset):
            add(
                "few-shot",
                WARNING,
                "local.fewshot_path is the dataset file itself: the examples come "
                "from the questions asked",
                "Use the task's few-shot split (fewshot_split, or its training or "
                "validation split) as local.fewshot_path.",
            )
            return
        keys = {canonical_json(item) for item in items}
        overlap = sum(
            canonical_json(doc) in keys for doc in task.harness["fewshot_docs"]
        )
        if overlap:
            add(
                "few-shot",
                WARNING,
                f"{_count(overlap, 'example')} in local.fewshot_path also among the "
                "questions asked: such a question is dropped from its own examples, "
                "and the model may see answers to the questions",
                "Use the task's few-shot split, which should not share rows with "
                "the split evaluated.",
            )
        return
    overlap = sum(question in asked for question, _ in shots)
    if overlap:
        add(
            "few-shot",
            WARNING,
            f"{_count(overlap, 'example')} also among the questions asked: the "
            "model sees their answers",
            "Take the examples from another split (for GSM8K, the train split).",
        )


def _licence(spec, add) -> None:
    """The dataset's licence, recorded with every run."""
    licence = spec["dataset"].get("licence")
    allowed = commercial_use(licence)
    if not licence:
        add(
            "dataset licence",
            WARNING,
            "the dataset's licence is not recorded",
            'Add to [dataset]: licence = "..." (for example "MIT" or "CC-BY-SA-4.0", '
            "from the dataset's card)",
        )
    elif allowed is None:
        add(
            "dataset licence",
            WARNING,
            f"the dataset's licence is {licence}: it is not known whether it "
            "allows commercial use",
            "Check the dataset's card, and record its licence.",
        )
    elif not allowed:
        add(
            "dataset licence",
            WARNING,
            f"the dataset's licence is {licence}, which does not allow commercial use",
            "Use the results only where that licence allows.",
        )
    else:
        add("dataset licence", OK, f"{licence}, recorded with the run")


def _dataset(spec, spec_path, add, task=None, allow_mismatch=False) -> None:
    """The dataset file against its pins: its rows' content hash
    (`dataset.content_sha256`), which decides comparability whatever the
    format, and its bytes (`dataset.sha256`). The same rows in another file
    are accepted, with a note. Other rows block the run, unless
    `allow_mismatch`: it then runs, marked not comparable."""
    from hermeval import datasets

    path = (spec_path.parent / spec["local"]["dataset_path"]).resolve()
    if not path.is_file():
        add("dataset", BLOCKED, f"{path} does not exist", "Correct local.dataset_path.")
        return
    observed = sha256_file(path)
    try:
        rows = datasets.read_rows(path, spec["dataset"].get("format"))
    except (OSError, ValueError) as error:
        add(
            "dataset format", BLOCKED, str(error), "Correct the file or dataset.format."
        )
        return
    content = datasets.content_sha256(rows)
    declared = spec["dataset"].get("sha256")
    declared_content = spec["dataset"].get("content_sha256")
    pins = []
    if not declared:
        pins.append(("dataset", "sha256", observed))
    if not declared_content:
        pins.append(("dataset", "content_sha256", content))
    rows_check = _rows_check(spec, spec_path, rows)
    if (
        declared_content
        and declared_content != content
        and rows_check
        and rows_check[0]
    ):
        used = spec["dataset"].get("items")
        add(
            "dataset",
            OK,
            f"the questions asked (the first {used}) are the pinned rows, row by "
            f"row (local.rows_path); the file differs elsewhere: {rows_check[1]}",
            "",
            basis="verified",
        )
    elif declared_content and declared_content != content:
        _mismatch(
            add,
            allow_mismatch,
            f"the file's rows hash to {content}, the spec pins content_sha256 "
            f"{declared_content}: other data"
            + (f" ({rows_check[1]})" if rows_check else ""),
        )
    elif declared_content:
        note = (
            ""
            if not declared or declared == observed
            else f" (the file itself differs, {observed[:12]}, but its rows are the "
            "pinned ones: another copy, format or escaping)"
        )
        add(
            "dataset",
            OK,
            f"the rows match the pinned content hash{note}",
            "",
            pins,
            basis="verified",
        )
    elif declared and declared != observed:
        _mismatch(
            add,
            allow_mismatch,
            f"the file's hash is {observed}, the spec declares {declared}; pin "
            f'content_sha256 = "{content}" to accept the same rows in another '
            "file",
        )
    elif declared:
        add(
            "dataset",
            OK,
            "the file matches the declared hash",
            f'Add to [dataset]: content_sha256 = "{content}", which also accepts '
            "the same rows in another file or format",
            pins,
            basis="verified",
        )
    else:
        add(
            "dataset",
            WARNING,
            "the dataset is not pinned",
            f'Add to [dataset]: sha256 = "{observed}" and content_sha256 = "{content}"',
            pins,
        )

    if task is not None:
        fields = task.fields()
    else:
        scoring = spec.get("scoring", {})
        fields = [
            scoring.get(k, d)
            for k, d in (("question_field", "question"), ("answer_field", "answer"))
        ]
    if not rows:
        add(
            "dataset format",
            BLOCKED,
            "the file has no questions",
            "Add one JSON object per line.",
        )
        return
    first = rows[0]
    absent = [field for field in fields if field not in first]
    if absent:
        add(
            "dataset format",
            BLOCKED,
            f"the first item has no field: {', '.join(absent)}",
            "Rename the fields, or set question_field and answer_field (for "
            "multiple choice, choices_field or choice_fields) in [scoring].",
        )
    elif task is not None and (problem := _first_item(task, first)):
        add("dataset format", BLOCKED, problem, "Correct the dataset or the task.")
    elif task is not None and task.harness:
        add("dataset format", OK, "the task file's templates render the first item")
    else:
        listed = (
            ", ".join(fields[:-1]) + " and " + fields[-1]
            if len(fields) > 1
            else fields[0]
        )
        add("dataset format", OK, f"items have the fields {listed}")
    # Rows, as read in any format: a JSON list on one line is many
    # questions, and a CSV answer may span several lines.
    count = len(rows)
    wanted = spec["dataset"].get("items")
    if wanted and wanted > count:
        add(
            "dataset size",
            WARNING,
            f"items = {wanted}, but the file has {count} questions; all {count} are used",
            f"Set [dataset] items = {count} or fewer, so the spec says what runs.",
            [("dataset", "items", count)],
        )
    else:
        used = f"the first {wanted}" if wanted else "all of them"
        add("dataset size", OK, f"the file has {count} questions; the run uses {used}")


def _first_item(task, item) -> str | None:
    """What stops the task from reading the first item, or None."""
    from hermeval.task import TaskError

    try:
        task.question(item)
        if task.multiple_choice:
            choices = task.choices(item)
            if not choices:
                return "the first item has no choices"
            if len(choices) > len(task.labels):
                return (
                    f"the first item has {len(choices)} choices, more than the labels"
                )
            if task.answer_index(item) is None:
                return (
                    f"the first item's reference ({task.reference(item)!r}) names "
                    "none of its choices"
                )
        else:
            task.reference(item)
    except (TaskError, KeyError, TypeError) as error:
        return f"the task cannot read the first item: {error}"
    return None


def _engine(spec, add) -> bool:
    name = spec["engine"]["name"]
    endpoint = spec["local"]["endpoint"].rstrip("/")
    try:
        listing = engines.call(f"{endpoint}/models", timeout=10)
    except urllib.error.HTTPError as error:
        # Something answered: the engine runs, at another path.
        hint = (
            f"Add /v1 to the address ({endpoint}/v1): the OpenAI-compatible API "
            "of Ollama, llama.cpp and vLLM is under /v1."
            if not endpoint.endswith("/v1")
            else "Check the address: the engine's OpenAI-compatible API lists "
            "its models at /v1/models."
        )
        add(
            "engine",
            BLOCKED,
            f"the engine answered at {endpoint} but not at {endpoint}/models "
            f"(HTTP {error.code})",
            hint,
        )
        return False
    except (urllib.error.URLError, OSError, ValueError) as error:
        reason = getattr(error, "reason", error)
        start = START.get(name)
        add(
            "engine",
            BLOCKED,
            f"cannot reach {endpoint} ({reason})",
            f"Start the engine, for example: {start}" if start else "Start the engine.",
        )
        return False
    add("engine", OK, f"{name} answers at {endpoint}")

    served = spec["model"].get("served_name", spec["model"]["name"])
    names = [model.get("id", "") for model in listing.get("data", [])]
    if names and not any(served == n or served == n.split(":")[0] for n in names):
        add(
            "served model",
            BLOCKED,
            f"the engine serves {', '.join(names)}, not {served}",
            "Set model.served_name to the engine's name for the model.",
        )
    else:
        add("served model", OK, f"the engine serves {served}")
    return True


def _observed(spec) -> dict[str, Any]:
    model = spec["model"]
    return engines.observed(
        spec["local"]["endpoint"].rstrip("/"),
        spec["engine"]["name"],
        model.get("served_name", model["name"]),
    )


def _same_version(declared: str, observed: str) -> bool:
    """Is the declared version the one the engine reports?

    Engines dress their version up: llama.cpp reports build 9190 as
    `b9190-b64739e`. The declared version must be the whole report or one
    whole part of it, not merely some characters of it.
    """
    parts = re.split(r"[^0-9A-Za-z.]+", observed)
    parts += [part[1:] for part in parts if part[:1] in "bv" and part[1:2].isdigit()]
    return declared == observed or declared in parts


def _engine_version(spec, add) -> None:
    """The declared engine version against the one the engine reports."""
    declared = str(spec["engine"].get("version", "")).strip()
    observed = _observed(spec).get("version")
    if not observed:
        if not declared:
            add(
                "engine version",
                WARNING,
                "no engine version is declared, and the engine does not report one",
                'Add to [engine]: version = "..."',
            )
        return
    if not declared:
        add(
            "engine version",
            WARNING,
            f"the engine reports version {observed}; the spec declares none",
            f'Add to [engine]: version = "{observed}"',
            [("engine", "version", observed)],
        )
    elif _same_version(declared, observed):
        add("engine version", OK, f"the engine reports {observed}, as declared")
    else:
        add(
            "engine version",
            BLOCKED,
            f"the engine reports version {observed}, the spec declares {declared}",
            "Run the declared version, or update engine.version (`hermeval pin "
            "--accept` writes the reported one).",
            # Held back unless accepted: another version is another experiment.
            [("engine", "version", observed)],
        )


_ENGINE_LABELS = {
    "llama.cpp": "llama.cpp",
    "ollama": "Ollama",
    "vllm": "vLLM",
    "sglang": "SGLang",
    "transformers": "the reference server",
}


def _context_length(spec, add, configuration) -> None:
    """The declared context length against the engine's, where it reports
    one: per request (for llama.cpp, per slot). An engine with less room than
    declared cannot run the spec as declared, so that stops the run."""
    reported = configuration.get("context_length")
    if not isinstance(reported, int) or isinstance(reported, bool):
        return
    label = _ENGINE_LABELS[spec["engine"]["name"]]
    each = " per slot" if spec["engine"]["name"] == "llama.cpp" else ""
    declared = spec["settings"].get("context_length")
    if declared is None:
        add(
            "context length",
            WARNING,
            f"{label} reports a context of {reported} tokens{each}; the spec "
            "declares none",
            f"Add to [settings]: context_length = {reported}",
            [("settings", "context_length", reported)],
        )
    elif reported < declared:
        add(
            "context length",
            BLOCKED,
            f"settings.context_length is {declared}, but {label} reports a "
            f"context of {reported} tokens{each}",
            "Start the engine with the declared context, or set "
            f"context_length = {reported} if that is what you intend.",
        )
    elif reported > declared:
        add(
            "context length",
            WARNING,
            f"settings.context_length is {declared}, but {label} reports a "
            f"context of {reported} tokens{each}",
            "Start the engine with the declared context, or set "
            f"context_length = {reported}, so the spec says what ran.",
            [("settings", "context_length", reported)],
        )
    else:
        add(
            "context length",
            OK,
            f"{label} reports a context of {reported} tokens{each}, as declared",
        )


def flag_values(flags: str) -> dict[str, Any]:
    """The options in `engine.flags`, by name with underscores for dashes:
    `--max-model-len 4096` gives {"max_model_len": "4096"}, `-c 4096` gives
    {"c": "4096"}, and an option without a value gives True. Words that are
    not options (environment variables, a model path) are left out."""
    import shlex

    try:
        words = shlex.split(flags)
    except ValueError:
        words = flags.split()
    found: dict[str, Any] = {}
    index = 0
    while index < len(words):
        word = words[index]
        index += 1
        if not word.startswith("-") or re.fullmatch(r"-[0-9.]+", word):
            continue
        name, equals, value = word.lstrip("-").partition("=")
        if not equals:
            following = words[index] if index < len(words) else None
            if following is not None and not following.startswith("-"):
                value = following
                index += 1
            else:
                value = True
        found[name.replace("-", "_")] = value
    return found


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _agrees(declared: Any, reported: Any) -> bool:
    """Does a flag's value say what the engine reports?"""
    if isinstance(reported, bool):
        on = declared is True or str(declared).lower() not in (
            "false",
            "0",
            "no",
            "off",
        )
        return on == reported
    if declared is True:
        return True  # a value was expected but not given: nothing to compare
    if _number(declared) is not None and _number(reported) is not None:
        return _number(declared) == _number(reported)
    return str(declared) == str(reported)


def _flag_pairs(name: str, flags: dict[str, Any], reported: dict[str, Any]):
    """(flag as written, declared value, reported name, reported value, agrees)
    for each option in `engine.flags` the engine reports."""
    if name == "llama.cpp":
        n_ctx, slots = reported.get("n_ctx"), reported.get("total_slots")
        for flag in ("c", "ctx_size"):
            if flag in flags and n_ctx is not None:
                total = _number(flags[flag])
                # -c is the context of all slots together, which each slot
                # gets whole when the KV cache is shared (--kv-unified).
                fits = total in (n_ctx, n_ctx * (slots or 1))
                yield flag, flags[flag], "n_ctx", n_ctx, fits
        for flag in ("np", "parallel"):
            if flag in flags and slots is not None:
                yield (
                    flag,
                    flags[flag],
                    "total_slots",
                    slots,
                    _agrees(flags[flag], slots),
                )
        return
    if name == "vllm":
        cache = reported.get("cache_config") or {}
        known = {"max_model_len": ("max_model_len", reported.get("max_model_len"))}
        for flag, key in (
            ("block_size", "block_size"),
            ("gpu_memory_utilization", "gpu_memory_utilization"),
            ("kv_cache_dtype", "cache_dtype"),
            ("prefix_caching_hash_algo", "prefix_caching_hash_algo"),
        ):
            known[flag] = (key, cache.get(key))
        prefix = cache.get("enable_prefix_caching")
        if prefix is not None:
            known["enable_prefix_caching"] = ("enable_prefix_caching", prefix == "True")
            if "no_enable_prefix_caching" in flags:
                yield (
                    "no_enable_prefix_caching",
                    True,
                    "enable_prefix_caching",
                    prefix == "True",
                    prefix != "True",
                )
        for flag, (key, value) in known.items():
            if flag in flags and value is not None:
                yield flag, flags[flag], key, value, _agrees(flags[flag], value)
        return
    if name == "sglang":
        for flag, declared in flags.items():
            value = reported.get(flag)
            # Paths are skipped: a relative path names the same directory
            # as the absolute one the engine reports.
            if value is None or isinstance(value, list | dict) or flag.endswith("path"):
                continue
            yield flag, declared, flag, value, _agrees(declared, value)


def _engine_flags(spec, add, configuration) -> None:
    """`engine.flags` against how the engine says it was started.

    Only options the engine reports are compared, and only where the
    comparison is plain; anything else in `engine.flags` is taken as written.
    A contradiction blocks the run: the flags record how the engine was
    started, so either the record is wrong or the engine is not running as
    the spec says, and a run of it would not be a run of the spec.
    """
    name = spec["engine"]["name"]
    reported = configuration.get("reported")
    flags = flag_values(spec["engine"].get("flags", ""))
    if not reported or not flags:
        return
    label = _ENGINE_LABELS[name]
    pairs = list(_flag_pairs(name, flags, reported))
    for flag, declared, key, value, agrees in pairs:
        if agrees:
            continue
        written = ("-" if len(flag) <= 3 else "--") + flag.replace("_", "-")
        if declared is not True:
            written += f" {declared}"
        add(
            "engine flags",
            BLOCKED,
            f"engine.flags has {written}, but {label} reports {key} = {value}",
            "Correct engine.flags to how the engine was started, or restart "
            "the engine with the declared flags.",
        )
    if pairs and all(agrees for *_, agrees in pairs):
        add(
            "engine flags",
            OK,
            f"{_count(len(pairs), 'option')} in engine.flags "
            f"{'agrees' if len(pairs) == 1 else 'agree'} with what {label} reports",
        )


def _hidden_defaults(spec, add, task=None) -> None:
    """Settings the engine applies on its own when the spec is silent.

    Published work traces the largest differences between engines to such
    defaults: Ollama's repetition penalty, and each engine's own limit on
    the length of an answer.
    """
    settings = spec["settings"]
    generates = task is None or task.kind == "generate"
    if "temperature" not in settings and generates:
        add(
            "hidden defaults",
            WARNING,
            "no temperature is declared, so the engine's own applies (vLLM's from "
            "the model's generation_config.json, 0.7 for Qwen2.5); it has no "
            "neutral value hermeval could send",
            # Advice only: a temperature is the experiment's choice, so it is
            # not offered as a value to fill in.
            "Add to [settings] the temperature you intend (temperature = 0.0 "
            "for repeatable answers).",
        )
    if "max_tokens" not in settings and generates:
        add(
            "hidden defaults",
            WARNING,
            "no answer length limit is declared, so the engine's own applies",
            "Add to [settings]: max_tokens = 512 (or the limit you intend)",
        )
    if (
        spec["engine"]["name"] == "ollama"
        and spec["prompt"].get("render", "engine") != "engine"
        and "repeat_penalty" in engines.sampling(spec, "ollama-generate")
    ):
        add(
            "hidden defaults",
            OK,
            "finished prompt text goes to Ollama's native API, and every request "
            "sets the repetition penalty "
            f"({engines.sampling(spec, 'ollama-generate')['repeat_penalty']}), "
            "so Ollama's default does not apply",
        )
    elif spec["engine"]["name"] == "ollama":
        defaults = _observed(spec).get("generation_defaults") or {}
        if "repeat_penalty" not in defaults:
            add(
                "hidden defaults",
                WARNING,
                "the model does not set a repetition penalty, so Ollama applies "
                "its own default (1.1 in the versions studied), which changes "
                "answers",
                "Make a copy of the model with the penalty off and use it: "
                "`ollama show MODEL --modelfile > Modelfile`, add the line "
                "`PARAMETER repeat_penalty 1.0`, then `ollama create NEW-NAME -f "
                "Modelfile` (the same weights file, so the weights pin still "
                "holds). Or let hermeval apply the chat template "
                '(`[prompt] render = "hermeval"`): requests through Ollama\'s '
                "native API then set the penalty themselves, and hermeval can pin "
                "the prompt text.",
            )
        else:
            add(
                "hidden defaults",
                OK,
                f"the model sets repeat_penalty {defaults['repeat_penalty']}",
            )


def _ignored_settings(spec, add) -> None:
    """A declared sampling setting the engine does not take under that name
    is ignored by it, and the run's record would claim a setting that had
    no effect."""
    ignored = engines.ignored_settings(spec)
    if ignored:
        name = spec["engine"]["name"]
        accepted = ", ".join(sorted(engines.NEUTRAL_SAMPLING[name]))
        add(
            "settings",
            BLOCKED,
            f"{name} does not take {', '.join(ignored)} in a request, so it "
            "would ignore the declared value",
            f"Use {name}'s name for the setting ({accepted}).",
        )


# Sampling settings vLLM takes from the model's generation_config.json
# (unless started with --generation-config vllm), by their name there and
# in [settings], with the value that changes nothing.
_VLLM_SAMPLING = {
    "repetition_penalty": 1.0,
    "temperature": None,
    "top_k": 0,
    "top_p": 1.0,
    "min_p": 0.0,
}


def _vllm_sampling_defaults(spec, spec_path, add, process, task=None) -> None:
    """vLLM's sampling defaults from the model's `generation_config.json`.

    vLLM applies that file's sampling settings to every request that does
    not give them, unless it is started with `--generation-config vllm`.
    The review's GPU runs found every vLLM run of Qwen2.5 decoding with its
    repetition penalty (1.1), which cost up to 4.2 points; vLLM says so only
    in its log.
    """
    if spec["engine"]["name"] != "vllm":
        return
    if task is not None and task.kind != "generate":
        return  # nothing is generated, so no sampling setting applies
    declared = flag_values(spec["engine"].get("flags", "")).get("generation_config")
    seen = (process or {}).get("generation_config", False)
    if seen is not False:
        # The command line could be read: None means vLLM's default, "auto".
        source = seen or "auto"
        if declared is not None and declared != source:
            add(
                "engine flags",
                BLOCKED,
                f"engine.flags has --generation-config {declared}, but vLLM's "
                f"command line has {'--generation-config ' + seen if seen else 'none (auto)'}",
                "Correct engine.flags to how vLLM was started, or restart vLLM "
                "with the declared flags.",
            )
            return
        basis = "verified"
    else:
        source = declared or "auto"
        basis = "declared"
    if source == "vllm":
        add(
            "hidden defaults",
            OK,
            "vLLM was started with --generation-config vllm, so the model's "
            "generation_config.json does not set its sampling"
            + (
                " (seen on its command line)"
                if basis == "verified"
                else " (declared in engine.flags, not verified)"
            ),
            basis=basis,
        )
        return
    sent = engines.sampling(spec, "chat")
    unsent = [key for key in _VLLM_SAMPLING if key not in sent]
    if not unsent:
        add(
            "hidden defaults",
            OK,
            "every sampling setting vLLM would take from the model's "
            "generation_config.json is sent with each request (its neutral "
            "value unless the spec sets one), so the file changes none",
        )
        return
    model = _model_location(spec, spec_path)
    config_path = model / "generation_config.json" if model else None
    if config_path is None or not config_path.is_file():
        add(
            "hidden defaults",
            WARNING,
            "vLLM takes default sampling settings (a repetition penalty, for "
            "one) from the model's generation_config.json unless started with "
            "--generation-config vllm, and hermeval cannot read that file"
            + ("" if model else " (no local.model_path)"),
            "Start vLLM with --generation-config vllm and add it to engine.flags.",
        )
        return
    try:
        config = json.loads(config_path.read_text())
    except (OSError, ValueError) as error:
        add(
            "hidden defaults",
            WARNING,
            f"{config_path} cannot be read ({error}); vLLM applies its sampling "
            "settings unless started with --generation-config vllm",
            "Start vLLM with --generation-config vllm and add it to engine.flags.",
        )
        return
    settings = spec["settings"]
    greedy = _number(settings.get("temperature")) == 0
    applied = {}
    for key, neutral in _VLLM_SAMPLING.items():
        value = config.get(key)
        if value is None or key in sent or value == neutral:
            continue
        if key == "top_k" and _number(value) is not None and _number(value) < 1:
            continue
        # Without sampling, only the penalty changes which token is chosen.
        if greedy and key != "repetition_penalty":
            continue
        applied[key] = value
    if not applied:
        add(
            "hidden defaults",
            OK,
            "the model's generation_config.json sets no sampling default "
            "that the requests leave to vLLM",
        )
        return
    listed = ", ".join(f"{key} {value}" for key, value in applied.items())
    neutral = [
        ("settings", key, _VLLM_SAMPLING[key])
        for key in applied
        if _VLLM_SAMPLING[key] is not None
    ]
    add(
        "hidden defaults",
        WARNING,
        f"vLLM applies the model's generation_config.json to every request: "
        f"{listed}, which the spec does not set; this changes answers",
        "Start vLLM with --generation-config vllm and add it to engine.flags"
        + (
            ", or add to [settings]: "
            + ", ".join(f"{key} = {value}" for _, key, value in neutral)
            if neutral
            else "."
        ),
        neutral,
    )


# Hashes earlier versions computed, which still verify, and what they are.
OLDER_HASHES = {
    "weights_sha256_padded": "the weights hash of hermeval 0.1.3 to 0.3, "
    "which counted each tensor's alignment padding",
    "weights_sha256_legacy": "the weights hash of hermeval 0.1.2 and earlier, "
    "which also covers the file's split.* keys",
    "sha256_all_files": "the directory hash of hermeval before 0.4.0, over "
    "every file in it",
}


def _weights(spec, add) -> None:
    model = spec["model"]
    name = spec["engine"]["name"]
    endpoint = spec["local"]["endpoint"].rstrip("/")
    served = manifest.served_model(
        endpoint, name, model.get("served_name", model["name"])
    )
    field = "weights_sha256" if served.get("weights_sha256") else "sha256"
    observed = served.get(field)
    declared = model.get("weights_sha256") or model.get("sha256")
    if served.get("mismatch"):
        add(
            "weights",
            BLOCKED,
            f"the file at {served.get('path')} is not the model the engine serves: "
            + "; ".join(served["mismatch"]),
            "Start the engine with an absolute path to the declared model, and "
            "check which model it loaded.",
        )
    elif observed is None:
        why = served.get("error") or f"{name} cannot say which weights it loaded"
        if served.get("relative"):
            fix = "Start the engine with an absolute path to the model."
        elif "another machine" in why:
            fix = (
                "Run hermeval on the machine the engine runs on to verify its weights."
            )
        elif "not found" in why:
            fix = "Start the engine with an absolute path to a file on this machine."
        else:
            fix = "Load the model from a local file or directory."
        add("weights", WARNING, f"not verified: {why}", fix)
    elif not declared:
        add(
            "weights",
            WARNING,
            "the weights are not pinned",
            f'Add to [model]: {field} = "{observed}"',
            [("model", field, observed)],
        )
    elif (matched := manifest.weights_match(model, served)) in OLDER_HASHES:
        add(
            "weights",
            OK,
            f"the engine loaded the declared weights (the declared hash is "
            f"{OLDER_HASHES[matched]}; the current one is {observed})",
        )
    elif manifest.model_verified(model, served):
        add("weights", OK, "the engine loaded the declared weights")
    else:
        add(
            "weights",
            BLOCKED,
            f"the engine loaded {field} {observed}, the spec declares {declared}",
            "Load the declared model, or update the spec if this one is intended.",
        )


def _prompts(spec, spec_path, add, keep=None, task=None) -> None:
    # Imported here: runner imports this module's siblings at load time.
    from hermeval import runner

    name = spec["engine"]["name"]
    endpoint = spec["local"]["endpoint"].rstrip("/")
    mode = spec["prompt"].get("render", "engine")
    dataset = (spec_path.parent / spec["local"]["dataset_path"]).resolve()
    try:
        dataset_sha256 = sha256_file(dataset)
        items = runner.load_items(
            dataset, spec["dataset"].get("items"), spec["dataset"].get("format")
        )
        found = runner.render_all(spec, spec_path, endpoint, items)
    except (OSError, ValueError, KeyError) as error:
        status = BLOCKED if mode == "hermeval" else WARNING
        add("prompt", status, f"could not render the prompts: {error}")
        return
    if keep is not None:
        keep.update(
            spec=spec, dataset_sha256=dataset_sha256, items=items, rendered=found
        )
    rendered = found["prompts"]
    if task is not None and task.kind == "loglikelihood":
        _probe(spec, add, task, items[0], found["bodies"][0])
    if mode in ("hermeval", "plain"):
        _start_token(spec, spec_path, add, rendered, found["bodies"])
    if mode == "engine":
        _engine_template(spec, spec_path, add, rendered, found["bodies"])
    if mode == "hermeval":
        _template_date(spec, spec_path, add)
        template = found["template"]
        add(
            "chat template",
            OK,
            f"hermeval applies the model's chat template ({template['source']}, "
            f"sha256 {template['sha256'][:12]}) and sends the finished text",
        )
        _pin(
            spec,
            add,
            "text_sha256",
            sha256_text("\n".join(p["text_sha256"] for p in rendered)),
            f"{_count(len(rendered), 'prompt')} rendered",
            "The prompt template or the model's chat template changed.",
            lambda: runner.whole_file_pin(
                spec, spec_path, endpoint, rendered, "text_sha256"
            ),
        )
    no_tokens = (
        not rendered
        or rendered[0] is None
        or (rendered[0].get("tokens_sha256") is None)
    )
    if (
        mode == "plain"
        and (spec["prompt"].get("text_sha256") or no_tokens)
        and not spec["prompt"].get("tokens_sha256")
    ):
        # The finished text, pinned: it depends on the task, the template,
        # the examples and the rows, not on the model, so a suite pins it
        # in advance (the tokens would depend on the model's tokenizer). It
        # is also the pin for an engine that cannot report its tokens
        # (SGLang): the text is hermeval's own, so any engine can be pinned.
        used = [p["text_sha256"] for p in rendered]
        rows = runner.prompt_rows(spec, spec_path)
        if (
            rows
            and sha256_text("\n".join(used)) != spec["prompt"]["text_sha256"]
            and used == rows[: len(used)]
        ):
            add(
                "prompt",
                OK,
                f"the {_count(len(used), 'prompt')} asked are the first pinned "
                "ones, row by row (local.prompt_rows_path)",
                basis="verified",
            )
            return
        _pin(
            spec,
            add,
            "text_sha256",
            sha256_text("\n".join(p["text_sha256"] for p in rendered)),
            f"{_count(len(rendered), 'prompt')} rendered as text",
            "The task, the template, the few-shot examples or hermeval's "
            "rendering changed.",
            lambda: runner.whole_file_pin(
                spec, spec_path, endpoint, rendered, "text_sha256"
            ),
        )
        return
    if not rendered or rendered[0] is None or rendered[0].get("tokens_sha256") is None:
        declared = spec["prompt"].get("tokens_sha256")
        if mode == "engine" or declared:
            add(
                "prompt",
                BLOCKED if declared else WARNING,
                f"{name} cannot report the tokens it renders",
                "Remove prompt.tokens_sha256." if declared else "",
            )
        return
    tokens = sum(prompt["token_count"] for prompt in rendered)
    _pin(
        spec,
        add,
        "tokens_sha256",
        sha256_text("\n".join(prompt["tokens_sha256"] for prompt in rendered)),
        f"{_count(len(rendered), 'prompt')} render{'s' if len(rendered) == 1 else ''} to {tokens} tokens",
        "The template, the model's chat template or its tokenizer changed.",
        lambda: runner.whole_file_pin(
            spec, spec_path, endpoint, rendered, "tokens_sha256"
        ),
    )


def _engine_template(spec, spec_path, add, rendered, bodies) -> None:
    """The engine's rendering of the chat template against the model's own
    template, where the engine says what text it built (llama.cpp) and
    hermeval has the model's template (local.model_path). The review found
    llama.cpp b9190 dropping Gemma 3's system message (its template reads
    the message as a list of parts), and the run was rated hermetic."""
    if not rendered or not rendered[0] or rendered[0].get("text") is None:
        return
    from hermeval import template

    try:
        found = template.find(spec, Path(spec_path))
        ours = template.render(found, bodies[0]["messages"], template.prompt_date(spec))
    except (OSError, ValueError, KeyError):
        return
    theirs = rendered[0]["text"]
    start = found.get("bos_token") or ""
    # The start token: written as text by one, added as a token by the other.
    if start:
        ours, theirs = ours.removeprefix(start), theirs.removeprefix(start)
    if ours == theirs:
        add(
            "chat template",
            OK,
            "the engine renders the first prompt as the model's own chat template does",
        )
        return
    shorter = len(theirs) < len(ours)
    system = any(m.get("role") == "system" for m in bodies[0]["messages"])
    add(
        "chat template",
        WARNING,
        f"the engine's prompt differs from the model's own chat template "
        f"({abs(len(ours) - len(theirs))} characters "
        f"{'shorter' if shorter else 'longer'})"
        + (": the system message may be missing" if shorter and system else ""),
        'Use render = "hermeval", so the prompt is the model\'s template as it '
        "is written (hermeval sends llama.cpp the tokens with one start token).",
    )


def _start_token(spec, spec_path, add, rendered, bodies) -> None:
    """A start token written twice: by the chat template, and again by an
    engine that adds its own when it tokenizes finished text. The review's
    GPU runs found llama.cpp doing so with Mistral's and DeepSeek's
    templates; the pinned token count included the extra token, so nothing
    else caught it. For finished text, hermeval now sends llama.cpp the
    tokens without the extra one, and so to vLLM; SGLang and Ollama are
    measured, and given the text without the template's start token when
    they add their own."""
    name = spec["engine"]["name"]
    label = _ENGINE_LABELS.get(name, name)
    repeated = [p for p in rendered if p and p.get("repeated_start") is not None]
    if repeated:
        fix = {
            "llama.cpp": "Start llama-server with --override-kv "
            "tokenizer.ggml.add_bos_token=bool:false and add it to engine.flags, "
            'or use render = "engine".',
        }.get(name, 'Use render = "engine", so the engine applies the template itself.')
        add(
            "start token",
            WARNING,
            f"{len(repeated)} of {_count(len(rendered), 'prompt')} start with the "
            f"same token twice (token {repeated[0]['repeated_start']}): the chat "
            f"template writes a start token and {label} adds its own",
            fix,
        )
        return
    if (
        name not in engines.MEASURED_START
        or spec["prompt"].get("render") != "hermeval"
        or not rendered
        or not rendered[0]
        or "engine_adds_start" not in rendered[0]
    ):
        return
    # SGLang, Ollama and a hosted service report no tokens for text; whether
    # they add a start token to text that already has one is measured
    # (`runner`).
    if name == "hosted":
        label = "the service"
    from hermeval import template

    try:
        start = template.find(spec, spec_path).get("bos_token") or ""
    except (OSError, ValueError, KeyError):
        start = ""
    doubles = rendered[0]["engine_adds_start"]
    if doubles is not None and doubles is not True and doubles is not False:
        add(
            "start token",
            BLOCKED,
            f"{label} adds {doubles} tokens of its own to every prompt "
            "(measured), more than a start token: it may apply a chat template "
            "to completions, so the finished text would be templated twice",
            "Send the text to an endpoint that takes it as it is (for Ollama, "
            'engine.name = "ollama"), or use render = "engine".',
        )
        return
    if doubles:
        add(
            "start token",
            OK,
            f"the chat template writes the start token {start}, and {label} adds "
            "its own to finished text (measured), so hermeval sends the text "
            "without the template's: the model gets it once",
        )
    elif doubles is False:
        add(
            "start token",
            OK,
            f"the chat template writes the start token {start}, and {label} adds "
            "none of its own to text that begins with it (measured)",
        )
    else:
        add(
            "start token",
            WARNING,
            f"the chat template writes the start token {start}, and hermeval "
            f"could not measure whether {label} adds its own, so the prompts may "
            "start with it twice",
            'Use render = "engine", or serve the model with vLLM or llama.cpp, '
            "which hermeval sends the prompt to as tokens with one start token.",
        )


def _template_date(spec, spec_path, add) -> None:
    """A chat template that prints today's date makes a different prompt
    every day; `prompt.date` fixes the date it sees."""
    from hermeval import template

    try:
        found = template.find(spec, Path(spec_path))
    except (OSError, ValueError, KeyError):
        return
    if not template.prints_date(found):
        return
    declared = spec["prompt"].get("date")
    if declared:
        add("prompt date", OK, f"the chat template prints a date; it sees {declared}")
        return
    today = template.prompt_date(spec)
    add(
        "prompt date",
        WARNING,
        "the chat template prints today's date into the prompt, so the prompt "
        "changes from one day to the next",
        f'Add to [prompt]: date = "{today}"',
        [("prompt", "date", today)],
    )


def _probe(spec, add, task, item, body) -> None:
    """Multiple choice by probability: score the first item's choices, to
    see that the engine reports what is needed."""
    name = spec["engine"]["name"]
    if name in engines.NO_PROMPT_LOGPROBS:
        return  # already refused by the task check
    endpoint = spec["local"]["endpoint"].rstrip("/")
    try:
        scored, _, _ = engines.score_choices(
            endpoint, name, body["model"], body["prompt"], task.continuations(item), 120
        )
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        add(
            "prompt log-probabilities",
            BLOCKED,
            f"{name} did not report the log-probabilities of the first item's "
            f"choices: {error}",
            "Use an engine version that reports prompt log-probabilities "
            "(vLLM: completions with echo; SGLang: /generate with return_logprob).",
        )
        return
    tokens = sum(len(s["tokens"]) for s in scored)
    add(
        "prompt log-probabilities",
        OK,
        f"{name} reports them: the first item's {_count(len(scored), 'choice')} "
        f"scored over {_count(tokens, 'token')}",
    )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _pin(spec, add, field, observed, what, why, whole=None) -> None:
    """A prompt hash against the declared one. The pin hermeval offers
    covers every question in the dataset file (`whole()`), so that it also
    verifies a run on the first part of the file (`dataset.items`); a pin
    over only the questions used (as before 0.6.0) is accepted too."""
    declared = spec["prompt"].get(field)
    used_all = "items" not in spec["dataset"]
    if not declared:
        offered = observed
        if whole is not None and not used_all:
            try:
                offered = whole() or observed
            except (OSError, ValueError, KeyError):
                offered = observed
        add(
            "prompt",
            WARNING,
            f"{what}; not pinned",
            f'Add to [prompt]: {field} = "{offered}"'
            + (
                " (over every question in the file, so it also verifies a run on fewer)"
                if offered != observed
                else ""
            ),
            [("prompt", field, offered)],
        )
        return
    if declared == observed:
        add("prompt", OK, f"{what}, as declared ({field})")
        return
    over_file = None
    if whole is not None and not used_all:
        try:
            over_file = whole()
        except (OSError, ValueError, KeyError):
            over_file = None
    if over_file == declared:
        add(
            "prompt",
            OK,
            f"{what}; they are the first {spec['dataset']['items']} of the "
            f"dataset file's prompts, which match the declared {field}",
        )
        return
    add(
        "prompt",
        BLOCKED,
        f"the rendered prompts hash to {observed}, the spec declares {declared}",
        f"{why} Or the questions changed: the dataset file, or "
        "`dataset.items` (a pin covers the questions it was made over; one "
        "made over the whole file verifies any first part of it). Restore "
        f'it, or if the change is intended, set in [prompt]: {field} = "'
        f'{over_file or observed}"',
        # Offered, so the UI's Fill them in and `hermeval pin` can apply it,
        # but only for a change the user intends: the message says what
        # changed.
        [("prompt", field, over_file or observed)],
    )


def deterministic_mode(spec, configuration=None, process=None) -> tuple[bool, str]:
    """Whether the engine's deterministic mode for batching is on, and how
    that is known: "verified" (the engine or its process says so) or
    "declared" (engine.flags says so, and nothing reports it).

    - vLLM: the environment variable VLLM_BATCH_INVARIANT=1, read from the
      engine's process where the operating system allows (Linux, same
      user); otherwise engine.flags.
    - SGLang: `enable_deterministic_inference` in its /server_info;
      otherwise engine.flags.
    """
    name = spec["engine"]["name"]
    flags = spec["engine"].get("flags", "")
    if name == "vllm":
        variables = (process or {}).get("variables")
        if variables is not None:
            return variables.get("VLLM_BATCH_INVARIANT") == "1", "verified"
        return "VLLM_BATCH_INVARIANT=1" in flags, "declared"
    if name == "sglang":
        reported = (configuration or {}).get("reported") or {}
        if isinstance(reported.get("enable_deterministic_inference"), bool):
            return reported["enable_deterministic_inference"], "verified"
        return "--enable-deterministic-inference" in flags, "declared"
    return False, "declared"


def _repeatability(spec, add, configuration=None, task=None, process=None) -> None:
    name = spec["engine"]["name"]
    settings = spec["settings"]
    determinism = spec.get("determinism", {})
    concurrency = spec.get("batching", {}).get("concurrency", 1)
    flags = spec["engine"].get("flags", "")

    if determinism.get("cold_start") and concurrency != 1:
        add(
            "repeatability",
            BLOCKED,
            "cold_start with several requests in flight",
            "Set batching.concurrency = 1, or remove cold_start.",
        )
        return
    if determinism.get("cold_start") and name != "ollama":
        add(
            "repeatability",
            BLOCKED,
            f"cold_start is for Ollama, not {name}",
            "Remove determinism.cold_start.",
        )
        return

    problems = []
    generates = task is None or task.kind == "generate"
    if generates and settings.get("temperature", 1.0) != 0:
        problems.append(
            (
                "sampling is on (temperature above 0)",
                "Set temperature = 0.0 for repeatable answers.",
            )
        )
    if name == "llama.cpp" and settings.get("cache_prompt", True):
        problems.append(
            (
                "llama.cpp reuses work between requests",
                "Add to [settings]: cache_prompt = false",
                [("settings", "cache_prompt", False)],
            )
        )
    if name == "ollama" and not determinism.get("cold_start"):
        problems.append(
            (
                "Ollama reuses work between requests",
                "Add to [determinism]: cold_start = true",
                [("determinism", "cold_start", True)],
            )
        )
    if name == "vllm":
        # vLLM's prefix cache is on unless it is started with
        # --no-enable-prefix-caching. Its /metrics says which; without it,
        # the flags are all there is to go by.
        prefix = (configuration or {}).get("prefix_caching")
        stated = flag_values(flags)
        if prefix is None and "no_enable_prefix_caching" not in stated:
            prefix = True
            why = (
                "vLLM reuses work between requests unless started with "
                "--no-enable-prefix-caching (its prefix cache is on by default), "
                "and engine.flags does not say it was"
            )
        else:
            why = "vLLM reuses work between requests: it reports its prefix cache is on"
        if prefix:
            problems.append(
                (
                    why,
                    "Start vLLM with --no-enable-prefix-caching and record it in "
                    "engine.flags.",
                )
            )
    if name == "sglang":
        # SGLang's radix cache (its prefix cache) is on unless it is started
        # with --disable-radix-cache. Reusing a cached prefix changed answers
        # between repeats even one request at a time (GPU review 17: 6 of 10
        # repeats identical), unless its deterministic mode is on. Its
        # /server_info says which; without it, the flags are all there is.
        radix = (configuration or {}).get("prefix_caching")
        stated = flag_values(flags)
        if radix is None:
            radix = "disable_radix_cache" not in stated
        deterministic, _ = deterministic_mode(spec, configuration, process)
        if radix and not deterministic:
            problems.append(
                (
                    "SGLang reuses work between requests: its radix cache is on "
                    "and its deterministic mode is off, so an answer can change "
                    "between repeats",
                    "Start SGLang with --enable-deterministic-inference (or "
                    "--disable-radix-cache) and record it in engine.flags.",
                )
            )
    slots = ((configuration or {}).get("reported") or {}).get("total_slots")
    # llama.cpp with one slot (-np 1) answers one request at a time and
    # queues the others: nothing is batched.
    queued = name == "llama.cpp" and slots == 1
    if name in ("llama.cpp", "ollama", "hosted") and concurrency > 1 and not queued:
        # llama.cpp and Ollama batch requests from several slots together,
        # with no mode that makes the result independent of the batch (GPU
        # run 04: 8 in flight changed 5% of answers between repeats); a
        # hosted service does what it does.
        problems.append(
            (
                f"{concurrency} requests in flight: {name} batches them, and an "
                "answer can depend on what else is in the batch",
                "Set batching.concurrency = 1 for repeatable answers.",
                [("batching", "concurrency", 1)],
            )
        )
    if name in ("vllm", "sglang") and concurrency > 1:
        on, basis = deterministic_mode(spec, configuration, process)
        mode = {
            "vllm": ("its batch-invariant mode", "VLLM_BATCH_INVARIANT=1"),
            "sglang": ("its deterministic mode", "--enable-deterministic-inference"),
        }[name]
        label = _ENGINE_LABELS[name]
        declared = mode[1] in flags
        if not on:
            source = (
                "its process's environment" if name == "vllm" else "its /server_info"
            )
            seen = (
                f"; engine.flags declares {mode[1]}, but {source} says it is off"
                if declared and basis == "verified"
                else ""
            )
            problems.append(
                (
                    f"{label} batches requests without {mode[0]}{seen}",
                    f"Start {label} with {mode[1]} and record it in engine.flags.",
                )
            )
            # SGLang's is among the options compared in _engine_flags.
            if seen and name == "vllm":
                add(
                    "engine flags",
                    BLOCKED,
                    f"engine.flags declares {mode[1]}, but {source} says it is off",
                    f"Restart {label} with {mode[1]}, or remove it from engine.flags.",
                )
        elif basis == "verified":
            add(
                "deterministic mode",
                OK,
                f"{label} runs {mode[0]} ("
                + (
                    "VLLM_BATCH_INVARIANT=1 in its process's environment"
                    if name == "vllm"
                    else "enable_deterministic_inference in its /server_info"
                )
                + ")",
                basis="verified",
            )
        else:
            add(
                "deterministic mode",
                OK,
                f"engine.flags declares {mode[1]}; {label} does not report it, "
                "so it is taken as written (declared, not verified)",
                basis="declared",
            )
    if not problems:
        add("repeatability", OK, "the settings ask for repeatable answers")
    # determinism.required = true: answers that may not repeat stop the run.
    status = BLOCKED if determinism.get("required") else WARNING
    for message, fix, *apply in problems:
        add("repeatability", status, message, fix, *apply)


def _model_location(spec, spec_path) -> Path | None:
    path = spec["local"].get("model_path")
    if not path:
        return None
    return (Path(spec_path).parent / path).resolve()


def _precision(spec, spec_path, add, configuration) -> None:
    """The number formats of the weights, read from the model file, and the
    precision the engine computes in, where it reports it. Recorded, so two
    runs that differ in precision are seen to; nothing here blocks."""
    name = spec["engine"]["name"]
    found = machine.weights_precision(_model_location(spec, spec_path))
    if found:
        shares = ", ".join(
            f"{kind} {100 * share:.0f}%" for kind, share in found["shares"].items()
        )
        add(
            "precision",
            OK,
            f"the weights are stored as {found['main']} ("
            + ("of the bytes: " if found.get("source") == "gguf" else "")
            + f"{shares}; read from the model file)",
            basis="verified",
        )
    reported = (configuration or {}).get("reported") or {}
    flags = flag_values(spec["engine"].get("flags", ""))
    if name == "sglang" and reported.get("dtype") is not None:
        add(
            "precision",
            OK,
            f"SGLang computes in {reported['dtype']} (dtype in its /server_info)",
            basis="verified",
        )
    elif name == "transformers" and reported.get("dtype") is not None:
        add(
            "precision",
            OK,
            f"the reference server computes in {reported['dtype']} on "
            f"{reported.get('device_name') or reported.get('device')} "
            "(its /reference/info)",
            basis="verified",
        )
    elif name in ("vllm", "sglang") and "dtype" in flags:
        add(
            "precision",
            OK,
            f"engine.flags declares --dtype {flags['dtype']}; "
            f"{_ENGINE_LABELS[name]} does not report it (declared, not verified)",
            basis="declared",
        )


def _kernels(spec, add, configuration, process) -> None:
    """How the engine computes: attention kernels and CUDA graphs, which
    change the rounding. Recorded where the engine or its process says;
    nothing here blocks."""
    name = spec["engine"]["name"]
    reported = (configuration or {}).get("reported") or {}
    found = []
    if name == "sglang":
        for key in ("attention_backend", "sampling_backend", "disable_cuda_graph"):
            if key in reported:
                found.append(f"{key} = {reported[key]}")
    variables = (process or {}).get("variables") or {}
    for key in ("VLLM_ATTENTION_BACKEND", "OLLAMA_FLASH_ATTENTION"):
        if key in variables:
            found.append(f"{key}={variables[key]}")
    if found:
        add(
            "kernels",
            OK,
            "reported: " + ", ".join(found),
            basis="verified",
        )


def _engine_build(spec, spec_path, add, process) -> None:
    """Which build of the engine is running. Identified, in order:

    - a container image by digest (`engine.image`), seen with docker or
      podman as the image of the container publishing the endpoint's port;
    - the environment installed from hermeval's lock file (vLLM, SGLang,
      the reference engine), when its installed packages match the lock;
    - the Nix store: in hermeval's shell, this flake's own store path of
      llama.cpp or Ollama (`HERMEVAL_NIX_ENGINES`); outside it, any store
      path, which pins the build only if it is the one you meant.
    """
    name = spec["engine"]["name"]
    if name == "hosted":
        return
    endpoint = spec["local"]["endpoint"].rstrip("/")
    declared_image = spec["engine"].get("image")
    container = (
        machine.container_image(endpoint) if machine.is_local(endpoint) else None
    )
    if declared_image or container:
        _container_build(declared_image, container, add)
        return
    if process is None or not process.get("executable"):
        add(
            "engine build",
            WARNING,
            "the engine's process was not found on this machine, so which "
            "build is running is not checked",
            "Run the engine on this machine; hermeval finds it as the process "
            "listening on the endpoint's port, from /proc on Linux and with lsof "
            "elsewhere"
            + (
                " (lsof is not installed here)"
                if not Path("/proc/net/tcp").exists() and not shutil.which("lsof")
                else ""
            )
            + " (or, in a container, with docker or podman: declare engine.image "
            "by digest).",
        )
        return
    executable = process["executable"]
    # A Python engine runs under an interpreter; the environment it was
    # started from (argv[0]) holds the engine. Its bin/python links to a
    # Python from the Nix store, which pins only the interpreter.
    python_engine = name in ("vllm", "sglang", "transformers")
    started = process.get("interpreter") or executable
    lock = manifest.engine_lock(name, Path(spec_path).parent, process)
    if lock:
        environment = Path(lock["path"]).parent / ".venv"
        prefixes = (str(environment) + "/", str(environment.resolve()) + "/")
        if any(path.startswith(prefixes) for path in (started, executable) if path):
            differ = machine.lock_mismatches(lock["path"], environment)
            where = f"{Path(lock['path']).parent.name}/uv.lock"
            if differ:
                add(
                    "engine build",
                    WARNING,
                    f"the engine runs from the environment beside {where}, but "
                    f"{len(differ)} installed package"
                    f"{'s differ' if len(differ) != 1 else ' differs'} from the "
                    f"lock ({', '.join(differ[:3])}"
                    + (", ..." if len(differ) > 3 else "")
                    + ")",
                    f"Run `uv sync --locked` in {Path(lock['path']).parent}.",
                )
                return
            add(
                "engine build",
                OK,
                f"the engine runs from the environment installed from {where} "
                f"(sha256 {lock['sha256'][:12]})"
                + (", its packages match the lock" if differ == [] else ""),
                basis="verified",
            )
            return
    if process.get("nix_store") and (
        not python_engine or started.startswith("/nix/store/")
    ):
        store = "/".join((started if python_engine else executable).split("/")[:4])
        expected = os.environ.get("HERMEVAL_NIX_ENGINES", "").split()
        if expected and not python_engine:
            if store in expected:
                add(
                    "engine build",
                    OK,
                    f"the engine runs this flake's build from the Nix store ({store})",
                    basis="verified",
                )
            else:
                add(
                    "engine build",
                    WARNING,
                    f"the engine runs from the Nix store ({store}), but not this "
                    "shell's build of it ("
                    + ", ".join(p.split("/")[-1] for p in expected)
                    + "): another Nix build, perhaps patched",
                    "Start the engine from this shell (its llama-server or ollama), "
                    "or from the hermeval commit whose build you mean.",
                )
            return
        add(
            "engine build",
            OK,
            f"the engine runs from the Nix store ({store}); outside hermeval's "
            "shell it is not compared with a known build",
            basis="verified",
        )
        return
    add(
        "engine build",
        WARNING,
        f"the engine runs {started}, which is not from the Nix store, "
        "hermeval's lock file or a container image pinned by digest, so its "
        "build is not pinned",
        (
            "Run llama.cpp or Ollama from `nix develop github:bharatsikka/hermeval` "
            "(on a Linux machine with an NVIDIA GPU, `#gpu`), vLLM and SGLang "
            "from engines/<engine> after `uv sync --locked`, or the engine's "
            "container image by digest (declare engine.image)."
        ),
    )


def _container_build(declared: str | None, container: dict | None, add) -> None:
    """The engine in a container: verified when the container publishing
    the endpoint's port runs the declared image digest."""
    if container is None:
        add(
            "engine build",
            WARNING,
            f"engine.image is {declared}, but no container publishing the "
            "endpoint's port was found with docker or podman, so it is not "
            "verified",
            "Run the engine's container on this machine with its port "
            "published, where docker or podman can see it.",
            basis="declared",
        )
        return
    digests = container.get("digests") or []
    image_id = container.get("image_id") or ""
    if not declared:
        apply = [("engine", "image", digests[0])] if digests else []
        add(
            "engine build",
            WARNING,
            f"the engine runs in a {container['tool']} container "
            f"({container.get('image') or image_id[:19]}), but engine.image does "
            "not pin its image by digest",
            (
                f'Add to [engine]: image = "{digests[0]}"'
                if digests
                else "Pull the image by digest and declare engine.image."
            ),
            apply,
        )
        return
    wanted = declared.split("@", 1)[1] if "@" in declared else None
    if wanted is None:
        add(
            "engine build",
            WARNING,
            f"engine.image {declared} names a tag, which can move; pin it by digest",
            (
                f'Use the digest: image = "{digests[0]}"'
                if digests
                else 'Use image = "name@sha256:...".'
            ),
            [("engine", "image", digests[0])] if digests else [],
        )
        return
    if any(d.endswith("@" + wanted) for d in digests) or image_id == wanted:
        add(
            "engine build",
            OK,
            f"the engine's container runs {declared} (seen with {container['tool']})",
            basis="verified",
        )
        return
    add(
        "engine build",
        BLOCKED,
        f"the engine's container runs {container.get('image')} "
        f"({', '.join(digests) or image_id}), not {declared}",
        "Run the declared image, or correct engine.image.",
    )


def observed_hardware() -> dict[str, Any]:
    """The GPUs (name and driver, from nvidia-smi) and processor of this
    machine."""
    found = manifest.gpus() or []
    names, drivers = [], []
    for line in found:
        parts = [part.strip() for part in line.split(",")]
        names.append(parts[0])
        if len(parts) > 1:
            drivers.append(parts[1])
    found_host = manifest.host()
    return {
        "gpus": names,
        "drivers": drivers,
        "cpu": found_host.get("cpu"),
        "cpu_features": found_host.get("cpu_features"),
    }


def cpu_matches(declared: str, seen: str | None) -> bool:
    """Whether the processor is the declared one: the same name, apart from
    spacing, case and a trailing "CPU @ 1.40GHz" ("Apple M2" is not "Apple
    M2 Pro", nor "i5-8257U" a whole name)."""

    def core(text: str) -> str:
        text = re.sub(r"\s+CPU\s*@.*$", "", text.strip(), flags=re.IGNORECASE)
        return " ".join(text.lower().split())

    return seen is not None and core(declared) == core(seen)


def gpu_matches(declared: str, seen: str) -> bool:
    """Whether the GPU nvidia-smi names is the declared one: the declared
    words must be the last words of its name ("RTX 4090" is "NVIDIA GeForce
    RTX 4090", but not "NVIDIA GeForce RTX 4090 D"; "A40" is not "NVIDIA
    RTX A400")."""
    want, have = declared.lower().split(), seen.lower().split()
    return bool(want) and have[-len(want) :] == want


def _hardware(spec, add) -> None:
    """[hardware] against the machine. Optional: without it the hardware is
    recorded but not pinned, which keeps a run below *hermetic*."""
    declared = spec.get("hardware")
    seen = observed_hardware()
    if not declared:
        apply = []
        if seen["gpus"]:
            apply = [
                ("hardware", "gpu", seen["gpus"][0]),
                ("hardware", "gpu_count", len(seen["gpus"])),
            ]
            what = f"{len(seen['gpus'])} × {seen['gpus'][0]}"
        else:
            apply = (
                [("hardware", "gpu_count", 0)]
                + ([("hardware", "cpu", seen["cpu"])] if seen["cpu"] else [])
                + (
                    [("hardware", "cpu_features", seen["cpu_features"])]
                    if seen.get("cpu_features")
                    else []
                )
            )
            what = f"no NVIDIA GPU; {seen['cpu'] or 'processor unknown'}"
        add(
            "hardware",
            WARNING,
            f"not pinned (this machine: {what})",
            "Add to [hardware]: "
            + ", ".join(f"{key} = {value!r}" for _, key, value in apply).replace(
                "'", '"'
            ),
            apply,
        )
        return
    problems = []
    if "gpu" in declared and not all(
        gpu_matches(declared["gpu"], g) for g in seen["gpus"] or [""]
    ):
        problems.append(
            f"the GPUs are {', '.join(seen['gpus']) or 'none'}, not {declared['gpu']}"
        )
    if "gpu_count" in declared and declared["gpu_count"] != len(seen["gpus"]):
        problems.append(f"{len(seen['gpus'])} GPUs, not {declared['gpu_count']}")
    if "driver" in declared and not all(
        d == declared["driver"] for d in seen["drivers"] or [""]
    ):
        problems.append(
            f"driver {', '.join(seen['drivers']) or 'none'}, not {declared['driver']}"
        )
    if "cpu" in declared and not cpu_matches(declared["cpu"], seen["cpu"]):
        problems.append(f"the processor is {seen['cpu']}, not {declared['cpu']}")
    if "cpu_features" in declared and seen.get("cpu_features") is not None:
        wanted = sorted(set(declared["cpu_features"]))
        if wanted != sorted(set(seen["cpu_features"])):
            problems.append(
                f"the processor's instruction sets are "
                f"{', '.join(seen['cpu_features']) or 'none known'}, not "
                f"{', '.join(wanted)}"
            )
    if problems:
        add(
            "hardware",
            BLOCKED,
            "this machine differs from [hardware]: " + "; ".join(problems),
            "Run on the declared hardware, or change [hardware] (a new spec hash). "
            "Answers can differ on other hardware: in hermeval's GPU runs only "
            "setups with a deterministic mode gave identical answers on two GPU "
            "architectures; the others differed on 0.4-7.4% of verdicts.",
        )
    elif not seen["gpus"] and "cpu" not in declared:
        # gpu_count = 0 matches any machine without an NVIDIA GPU, yet on a
        # CPU the processor's instruction sets decide the kernels.
        apply = [("hardware", "cpu", seen["cpu"])] if seen["cpu"] else []
        if seen.get("cpu_features"):
            apply.append(("hardware", "cpu_features", seen["cpu_features"]))
        add(
            "hardware",
            WARNING,
            "no GPU is used, and [hardware] does not name the processor; on a "
            "CPU the processor's instruction sets (AVX2, AVX-512, NEON) decide "
            "which kernels the engine runs, which can change answers",
            "Add to [hardware]: "
            + ", ".join(f"{key} = {value!r}" for _, key, value in apply).replace(
                "'", '"'
            ),
            apply,
        )
    else:
        add(
            "hardware",
            OK,
            "the machine matches [hardware] ("
            + ", ".join(f"{k} {v}" for k, v in declared.items())
            + ")",
            basis="verified",
        )


def _repeats(spec, add) -> None:
    """The hermetic level needs the answers seen to repeat, so each seed must
    be asked at least twice."""
    repeats = spec.get("determinism", {}).get("repeats", 1)
    if repeats >= 2:
        add(
            "repeats",
            OK,
            f"each seed is asked {repeats} times, so the run shows whether "
            "the answers repeat",
        )
    else:
        add(
            "repeats",
            WARNING,
            "each seed is asked once, so the run cannot show that its answers "
            "repeat; the hermetic level needs 2 repeats or more",
            "Add to [determinism]: repeats = 2",
            [("determinism", "repeats", 2)],
        )


def _hosted(spec, add) -> None:
    """What a hosted service or router needs declared, following the
    reporting the published studies ask for: the provider, the exact model,
    the date (recorded with every run), any routing, and the warning that
    the result may not hold on another day."""
    engine = spec["engine"]
    if engine["name"] != "hosted":
        return
    if not engine.get("provider"):
        add(
            "hosted service",
            WARNING,
            "the provider is not declared",
            'Add to [engine]: provider = "..." (the company or service)',
        )
    if engine.get("router") and "fallbacks" not in engine:
        add(
            "hosted service",
            WARNING,
            "a router is declared, but not whether it may fall back to "
            "another provider",
            "Add to [engine]: fallbacks = false (or true)",
        )
    add(
        "hosted service",
        WARNING,
        "a hosted service can change what is behind a model name, so its "
        "weights cannot be verified and the result belongs to the day of the run",
        "Repeat important evaluations; the report lists the system "
        "fingerprints and models the service reported.",
    )


def _token_detail(spec, add, task=None) -> None:
    """Whether token probabilities are recorded, which the token-level
    comparisons (where two answers part, how far probabilities drift) need."""
    if task is not None and task.kind == "loglikelihood":
        add(
            "token detail",
            OK,
            "each choice's tokens and their log-probabilities are recorded",
        )
        return
    if spec["settings"].get("logprobs"):
        add("token detail", OK, "token probabilities are recorded with each answer")
        name = spec["engine"]["name"]
        if name in ("llama.cpp", "ollama"):
            add(
                "speed",
                WARNING,
                (
                    "llama.cpp can generate far more slowly when token "
                    "probabilities are asked for (19 times slower in one "
                    "measurement on a GPU; on a laptop's CPU it made little "
                    "difference)"
                    if name == "llama.cpp"
                    else "Ollama runs models with llama.cpp's library, which can "
                    "generate far more slowly when token probabilities are asked "
                    "for (19 times slower in one measurement on a GPU)"
                ),
                "For a long run, consider logprobs = false, and a run on a few "
                "questions with logprobs = true for the token-level comparisons.",
            )
    else:
        # Information, not something to fix: token probabilities are slow on
        # some engines, and the Quick start leaves them off.
        add(
            "token detail",
            OK,
            "answers are stored as text: runs are compared answer by answer; "
            "for token-level comparison, add logprobs = true and top_logprobs = 5 "
            "(slow on llama.cpp and Ollama; a few questions are enough)",
        )


def runs_from_store() -> bool:
    """Whether hermeval's own code runs from the Nix store."""
    return Path(__file__).resolve().as_posix().startswith("/nix/store/")


def _environment(add) -> None:
    """hermeval's own environment: pinned when hermeval runs from the Nix
    store at a clean commit of its flake. The revision alone is an
    environment variable anyone can set, so the place hermeval's code runs
    from is checked too."""
    revision = os.environ.get("HERMEVAL_NIX_REVISION")
    from_store = runs_from_store()
    if not revision:
        installed = "site-packages" in Path(__file__).resolve().parts
        if from_store:
            # `nix shell`, `nix profile install` or an overlay's package:
            # from the store, but not from the flake's shell or app.
            message = (
                "hermeval runs from the Nix store, but not from its flake's "
                "shell or `nix run` app, so its environment is not checked as "
                "pinned"
            )
        elif installed:
            message = (
                "hermeval was installed with pip, so its own environment (its "
                "Python and libraries) is not pinned: verified is the most "
                "this installation can reach"
            )
        else:
            message = "not in hermeval's Nix environment: the environment is not pinned"
        add(
            "environment",
            WARNING,
            message,
            "For hermetic, run hermeval from its Nix flake: `nix run "
            "github:bharatsikka/hermeval` (`#ui` for the UI), or inside `nix "
            "develop github:bharatsikka/hermeval`",
        )
    elif revision.endswith("-dirty") or revision == "unknown":
        add(
            "environment",
            WARNING,
            "the Nix shell is from uncommitted changes",
            "Commit the changes, or use a released commit.",
        )
    elif not from_store:
        add(
            "environment",
            WARNING,
            f"HERMEVAL_NIX_REVISION says commit {revision[:12]}, but hermeval "
            f"runs from {Path(__file__).resolve().parent}, not from the Nix "
            "store, so the environment is not the one that commit pins",
            "Run hermeval from `nix develop github:bharatsikka/hermeval` or `nix "
            "run`, not from a checkout or another installation.",
            basis="declared",
        )
    else:
        add(
            "environment",
            OK,
            f"pinned by commit {revision[:12]}; hermeval runs from the Nix store",
            basis="verified",
        )


def as_text(checks: list[Check]) -> str:
    """The checklist as lines for a terminal."""
    marks = {OK: "ok     ", WARNING: "warning", BLOCKED: "BLOCKED"}
    lines = []
    for check in checks:
        lines.append(f"{marks[check.status]}  {check.name}: {check.message}")
        if check.fix:
            lines.append(f"         -> {check.fix}")
    lines.append("")
    lines.append(summary_line(checks))
    return "\n".join(lines)


def summary_line(checks: list[Check]) -> str:
    """The level the run would reach (declared, verified or hermetic), and
    what keeps it from the next one."""
    if blocked(checks):
        count = sum(check.status == BLOCKED for check in checks)
        return f"level: none ({count} to fix before a run)"
    reached = level(checks)
    following = {"declared": "verified", "verified": "hermetic"}.get(reached)
    note = f"level: {reached}"
    if following:
        missing = missing_for(checks, following)
        note += f" (for {following}: {', '.join(missing)})"
    elif reached == "hermetic":
        note += " (if its repeats give identical answers)"
    declared = sorted(
        {c.name for c in checks if c.status == OK and c.basis == "declared"}
    )
    if declared:
        note += f"\nDeclared, not verified: {', '.join(declared)}."
    open_ = {check.name for check in checks if check.status == WARNING}
    if "repeatability" in open_:
        note += "\nThe answers may not repeat: see repeatability."
    return note


def as_json(checks: list[Check]) -> dict[str, Any]:
    return {
        "level": level(checks),
        "hermetic": hermetic(checks),
        "blocked": blocked(checks),
        "checks": [check.as_dict() for check in checks],
    }
