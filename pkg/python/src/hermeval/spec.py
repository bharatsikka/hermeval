# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Run specifications: load one, hash it, and list what it leaves unpinned.

A spec is a TOML file that declares every input of an evaluation run. Two
runs with the same spec hash have the same declared inputs, so their results
are comparable and a stored result can be reused.
"""

import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Any

# Tables every spec must have.
REQUIRED_TABLES = ("engine", "model", "dataset", "prompt", "settings")

# Tables that do not take part in the spec hash: `run` only labels a run, and
# `local` says where things are on this machine (paths, the endpoint's port).
UNHASHED_TABLES = ("run", "local")


# Who applies the chat template: the engine (messages are sent), hermeval
# (finished text is sent), or nobody (the prompt is sent as plain text, as
# lm-evaluation-harness does for a base model).
RENDER_MODES = ("engine", "hermeval", "plain")

# The engines hermeval knows how to talk to and check.
ENGINE_NAMES = ("llama.cpp", "ollama", "vllm", "sglang", "transformers", "hosted")

# Every key of every table, with the kind of value it takes. Kinds: text,
# whole (a whole number), number, flag (true or false), wholes (a list of
# whole numbers), texts (text or a list of texts), any.
SCHEMA: dict[str, dict[str, str]] = {
    "run": {"name": "text"},
    "local": {
        "endpoint": "text",
        "dataset_path": "text",
        "model_path": "text",
        "api_key_env": "text",
        "task_path": "text",
        "fewshot_path": "text",
        # Each row's hash, one per line (a lock file's `.rows` file): lets
        # a run on the first rows of another file be checked row by row, and
        # says which rows differ.
        "rows_path": "text",
        # Each pinned prompt's text hash, one per row (`suite core` sets
        # it): a run on the first rows is checked prompt by prompt.
        "prompt_rows_path": "text",
    },
    "engine": {
        "name": "text",
        "version": "text",
        "flags": "text",
        "chat_template": "text",
        "provider": "text",
        "router": "any",
        "fallbacks": "flag",
        # A container image the engine runs from, by digest
        # (vllm/vllm-openai@sha256:...): verified with docker or podman.
        "image": "text",
    },
    "model": {
        "name": "text",
        "served_name": "text",
        "format": "text",
        "quantisation": "text",
        "revision": "text",
        "weights_sha256": "text",
        "sha256": "text",
    },
    "dataset": {
        "name": "text",
        "split": "text",
        "items": "whole",
        "sha256": "text",
        # The rows' content hash (hermeval.datasets): the same rows in
        # another file or format still match.
        "content_sha256": "text",
        # jsonl, json, parquet or csv; by default from the file's extension.
        "format": "text",
        "licence": "text",
        # Where the file came from, e.g. hf://openai/gsm8k@<commit>
        # (`hermeval fetch-dataset` prints it); recorded with the run.
        "source": "text",
    },
    "prompt": {
        "system": "text",
        "template": "text",
        "render": "text",
        "chat_template_path": "text",
        "chat_template_sha256": "text",
        "text_sha256": "text",
        # The date a chat template that prints one sees (YYYY-MM-DD).
        "date": "text",
        "tokens_sha256": "text",
        # Worked examples before each question: the first `fewshot` items of
        # local.fewshot_path, pinned by `fewshot_sha256`.
        "fewshot": "whole",
        "fewshot_sha256": "text",
    },
    # Settings are sent to the engine as they are, so a key not listed here
    # is allowed (an engine's own setting), unless it looks like a typo.
    "settings": {
        "temperature": "number",
        "seed": "whole",
        "top_p": "number",
        "top_k": "whole",
        "min_p": "number",
        "max_tokens": "whole",
        "context_length": "whole",
        "cache_prompt": "flag",
        "logprobs": "flag",
        "top_logprobs": "whole",
        "stream": "flag",
        "repeat_penalty": "number",
        # vLLM's and SGLang's name for it.
        "repetition_penalty": "number",
        "presence_penalty": "number",
        "frequency_penalty": "number",
        "stop": "texts",
    },
    "scoring": {
        "method": "text",
        "question_field": "text",
        "answer_field": "text",
        "choices_field": "text",
        "choice_fields": "texts",
        "labels": "texts",
        "choice_continuation": "text",
        "target_delimiter": "text",
        "normalise": "texts",
        "ignore": "texts",
        "pattern": "text",
        "match": "text",
        "threshold": "number",
        "metric": "text",
    },
    # A task defined by an lm-evaluation-harness task file (local.task_path).
    "task": {
        "source": "text",
        "name": "text",
        "version": "text",
        "harness_version": "text",
        "sha256": "text",
        "num_fewshot": "whole",
        # The harness's fewshot_random_seed (1234 unless set).
        "fewshot_seed": "whole",
        "metric": "text",
    },
    "determinism": {
        "required": "flag",
        "repeats": "whole",
        "seeds": "wholes",
        "cold_start": "flag",
        # The order the questions are asked in: the file's, or shuffled
        # with `order_seed` (the same order in every pass).
        "order": "text",
        "order_seed": "whole",
    },
    "batching": {"concurrency": "whole"},
    # The hardware the run must have: compared with what the machine
    # reports, and a run elsewhere is refused. Optional; part of the hash.
    "hardware": {
        "gpu": "text",
        "gpu_count": "whole",
        "driver": "text",
        "cpu": "text",
        "cpu_features": "texts",
    },
}

# Whole numbers that must be at least this.
MINIMUM = {
    ("dataset", "items"): 1,
    ("determinism", "repeats"): 1,
    ("batching", "concurrency"): 1,
    ("hardware", "gpu_count"): 0,
    ("settings", "max_tokens"): 1,
    ("settings", "context_length"): 1,
    ("settings", "top_logprobs"): 0,
    ("prompt", "fewshot"): 0,
}

_KINDS = {
    "text": "text in quotes",
    "whole": "a whole number",
    "number": "a number",
    "flag": "true or false",
    "wholes": "a list of whole numbers, such as [0, 1, 2]",
    "texts": "text, or a list of texts",
}


def _is_kind(value: Any, kind: str) -> bool:
    whole = lambda v: isinstance(v, int) and not isinstance(v, bool)  # noqa: E731
    return {
        "text": lambda: isinstance(value, str),
        "whole": lambda: whole(value),
        "number": lambda: whole(value) or isinstance(value, float),
        "flag": lambda: isinstance(value, bool),
        "wholes": lambda: isinstance(value, list) and all(whole(v) for v in value),
        "texts": lambda: (
            isinstance(value, str)
            or (isinstance(value, list) and all(isinstance(v, str) for v in value))
        ),
        "any": lambda: True,
    }[kind]()


def _like(word: str, choices) -> str:
    """' Did you mean X?' for the closest choice, or nothing."""
    import difflib

    close = difflib.get_close_matches(word, list(choices), n=1, cutoff=0.75)
    return f" Did you mean {close[0]}?" if close else ""


# Values that are sha256 hashes: a hash pins only if it is one.
HASH_KEYS = (
    ("model", "sha256"),
    ("model", "weights_sha256"),
    ("dataset", "sha256"),
    ("dataset", "content_sha256"),
    ("prompt", "text_sha256"),
    ("prompt", "tokens_sha256"),
    ("prompt", "chat_template_sha256"),
    ("prompt", "fewshot_sha256"),
    ("task", "sha256"),
)


def problems(spec: dict[str, Any]) -> tuple[list[str], list[str]]:
    """What is wrong with a spec's keys and values: (errors, warnings).

    Errors are unknown tables and keys, values of the wrong kind, and values
    out of range. A setting hermeval does not know is a warning (it is sent
    to the engine as is), unless it is close to one it knows: then it is
    taken for a typo.
    """
    from hermeval import scoring

    errors: list[str] = []
    warnings: list[str] = []
    for table, content in spec.items():
        if table not in SCHEMA:
            errors.append(
                f"[{table}] is not a table hermeval knows.{_like(table, SCHEMA)}"
            )
            continue
        if not isinstance(content, dict):
            errors.append(f"{table} must be a table: [{table}]")
            continue
        known = SCHEMA[table]
        for key, value in content.items():
            if key not in known:
                hint = _like(key, known)
                if table == "settings" and not hint:
                    warnings.append(
                        f"settings.{key} is not a setting hermeval knows; it is "
                        "sent to the engine as it is"
                    )
                else:
                    errors.append(f"{table}.{key} is not a key hermeval knows.{hint}")
                continue
            kind = known[key]
            if not _is_kind(value, kind):
                errors.append(f"{table}.{key} must be {_KINDS[kind]}, not {value!r}")
                continue
            least = MINIMUM.get((table, key))
            if least is not None and value < least:
                errors.append(
                    f"{table}.{key} must be at least {least}, not {value}"
                    + (
                        "; leave it out to use every question"
                        if (table, key) == ("dataset", "items")
                        else ""
                    )
                )
    for table, key in HASH_KEYS:
        value = (
            (spec.get(table) or {}).get(key)
            if isinstance(spec.get(table), dict)
            else None
        )
        if isinstance(value, str) and value and not re.fullmatch(r"[0-9a-f]+", value):
            where = (
                " It looks like a path: a model's location goes in local.model_path"
                " (the Model tab's Model file or directory)"
                if table == "model" and ("/" in value or "\\" in value)
                else ""
            )
            errors.append(
                f"{table}.{key} must be a sha256 (64 hexadecimal characters), not "
                f"{value!r}.{where}"
            )
    engine = spec.get("engine", {})
    name = engine.get("name") if isinstance(engine, dict) else None
    if isinstance(name, str) and name not in ENGINE_NAMES:
        errors.append(
            f'engine.name "{name}" is not one of {", ".join(ENGINE_NAMES)}.'
            + _like(name, ENGINE_NAMES)
        )
    choices = {
        ("prompt", "render"): RENDER_MODES,
        ("scoring", "method"): scoring.ALL_METHODS,
        ("scoring", "match"): ("last", "first"),
        ("scoring", "choice_continuation"): ("text", "label"),
        ("task", "source"): ("lm-evaluation-harness",),
        ("determinism", "order"): ("file", "shuffled"),
    }
    for (table, key), allowed in choices.items():
        value = (
            spec.get(table, {}).get(key) if isinstance(spec.get(table), dict) else None
        )
        if isinstance(value, str) and value not in allowed:
            errors.append(
                f'{table}.{key} "{value}" must be one of {", ".join(allowed)}.'
                + _like(value, allowed)
            )
    errors += _task_problems(spec)
    settings = spec.get("settings", {})
    if isinstance(settings, dict) and _is_kind(
        settings.get("temperature", 0), "number"
    ):
        if settings.get("temperature", 0) < 0:
            errors.append("settings.temperature must be 0 or more")
    seeds = (
        spec.get("determinism", {}).get("seeds")
        if isinstance(spec.get("determinism"), dict)
        else None
    )
    if seeds == []:
        errors.append(
            "determinism.seeds is empty; list at least one seed, or leave it out"
        )
    return errors, warnings


def _table(spec: dict[str, Any], name: str) -> dict[str, Any]:
    found = spec.get(name)
    return found if isinstance(found, dict) else {}


def _task_problems(spec: dict[str, Any]) -> list[str]:
    """What is wrong with how the spec says answers are scored: keys that
    do not apply to the method, a method without what it needs, patterns
    that do not compile."""
    import re

    from hermeval import scoring

    errors: list[str] = []
    table = _table(spec, "scoring")
    prompt = _table(spec, "prompt")
    method = table.get("method", "last_number")
    render = prompt.get("render", "engine")
    if not isinstance(method, str) or method not in scoring.ALL_METHODS:
        method = None  # already reported
    if "task" in spec:
        reading = {"question_field", "answer_field"}
        extra = sorted(set(table) - reading)
        if extra:
            errors.append(
                "the task file decides how answers are scored; remove "
                + ", ".join(f"scoring.{key}" for key in extra)
            )
        local = _table(spec, "local")
        if "local" in spec and not local.get("task_path"):
            errors.append("[task] needs local.task_path: the harness task file")
    for value in _as_list(table.get("normalise")):
        if isinstance(value, str) and value not in scoring.NORMALISE:
            errors.append(
                f'scoring.normalise "{value}" must be among '
                f"{', '.join(scoring.NORMALISE)}.{_like(value, scoring.NORMALISE)}"
            )
    for key in ("pattern", "ignore"):
        for value in _as_list(table.get(key)):
            if not isinstance(value, str):
                continue
            try:
                re.compile(value)
            except re.error as error:
                errors.append(
                    f"scoring.{key} {value!r} is not a valid pattern: {error}"
                )
    threshold = table.get("threshold")
    if _is_kind(threshold, "number") and not 0 <= threshold <= 1:
        errors.append(f"scoring.threshold must be from 0 to 1, not {threshold}")
    labels = _as_list(table.get("labels"))
    if labels and len(set(labels)) != len(labels):
        errors.append("scoring.labels must all differ")
    if method is None:
        return errors
    # Each key, with the methods it applies to.
    applies = {
        "pattern": scoring.TEXT_METHODS,
        "match": scoring.TEXT_METHODS,
        "normalise": scoring.TEXT_METHODS,
        "ignore": scoring.TEXT_METHODS,
        "threshold": scoring.GRADED_METHODS,
        "choices_field": scoring.CHOICE_METHODS,
        "choice_fields": scoring.CHOICE_METHODS,
        "labels": scoring.CHOICE_METHODS,
        "choice_continuation": ("choice_logprob",),
        "target_delimiter": ("choice_logprob",),
    }
    metric = table.get("metric")
    if isinstance(metric, str):
        if metric not in scoring.METRICS:
            errors.append(
                f'scoring.metric "{metric}" is not one of {", ".join(scoring.METRICS)}'
            )
        elif method not in scoring.METRIC_APPLIES[metric]:
            errors.append(
                f'scoring.metric "{metric}" does not apply to method {method}; it is '
                "for " + ", ".join(scoring.METRIC_APPLIES[metric])
            )
    for key, methods in applies.items():
        if key in table and method not in methods:
            errors.append(
                f"scoring.{key} does not apply to method {method}; it is for "
                + ", ".join(methods)
            )
    if method == "regex" and not table.get("pattern"):
        errors.append(
            'scoring.method "regex" needs scoring.pattern: what to read the answer '
            "with, for example pattern = 'Answer: (\\w+)'"
        )
    if method in scoring.CHOICE_METHODS and "task" not in spec:
        if "choices_field" in table and "choice_fields" in table:
            errors.append(
                "set scoring.choices_field or scoring.choice_fields, not both"
            )
        elif not (table.get("choices_field") or table.get("choice_fields")):
            errors.append(
                f'scoring.method "{method}" needs the choices: set choices_field (a '
                "field holding a list) or choice_fields (one field per choice)"
            )
    if method == "choice_logprob" and render == "engine":
        errors.append(
            'scoring.method "choice_logprob" scores text, so it needs '
            'prompt.render = "plain" (the prompt as it is) or "hermeval" (with '
            "the model's chat template applied here)"
        )
    if render == "engine" and prompt.get("text_sha256"):
        # Left over from an earlier render setting: with render = "engine"
        # the engine applies the template, so there is no finished text of
        # hermeval's to pin. Caught here, not only when the run starts.
        errors.append(
            "prompt.text_sha256 pins the finished prompt text, which hermeval "
            'makes only with render = "hermeval" or "plain"; remove '
            "prompt.text_sha256, or set prompt.render back"
        )
    if render == "plain" and prompt.get("system"):
        errors.append(
            'prompt.system needs a chat template; with render = "plain" put it '
            "in prompt.template"
        )
    return errors


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def load_spec(path: str | Path) -> dict[str, Any]:
    """Read a spec file and check that it has the required tables."""
    with open(path, "rb") as file:
        spec = tomllib.load(file)
    missing = [table for table in REQUIRED_TABLES if table not in spec]
    if missing:
        raise ValueError(f"{path}: missing tables: {', '.join(missing)}")
    return spec


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        pairs = ", ".join(
            f"{json.dumps(k)} = {_toml_value(v)}" for k, v in value.items()
        )
        return "{ " + pairs + " }" if pairs else "{}"
    raise TypeError(f"cannot write {type(value).__name__} to a spec")


def dump_spec(spec: dict[str, Any]) -> str:
    """A spec as TOML text: tables of plain values, in the order given."""
    blocks = []
    for table, values in spec.items():
        lines = [f"[{table}]"]
        lines += [f"{key} = {_toml_value(value)}" for key, value in values.items()]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def save_spec(spec: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(dump_spec(spec), encoding="utf-8")


def canonical_json(value: Any) -> str:
    """JSON with sorted keys and no spacing: one text per value."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_path(path: str | Path) -> str:
    """SHA-256 of a file, or of a directory of files.

    Engines such as vLLM load a model from a directory (safetensors files,
    tokenizer, configuration). Its hash is over every file's path and hash,
    sorted, so it does not depend on the order the files are listed in.
    """
    path = Path(path)
    if not path.is_dir():
        return sha256_file(path)
    files = sorted(p for p in path.rglob("*") if p.is_file())
    lines = [f"{p.relative_to(path).as_posix()}\t{sha256_file(p)}" for p in files]
    return sha256_text("\n".join(lines))


# The files of a model directory that decide what the model computes: its
# weights, configuration and tokenizer. Caches, READMEs, licences and a
# .git folder are left out, so the same model in two download folders has
# the same hash.
MODEL_FILES = (
    "*.safetensors", "*.bin", "*.pt", "*.pth", "*.gguf", "*.json",
    "*.model", "*.tiktoken", "*.jinja", "merges.txt", "vocab.txt",
)  # fmt: skip


def model_directory_files(path: str | Path) -> list[Path]:
    """The files of a model directory that its hash covers (MODEL_FILES),
    outside hidden folders."""
    path = Path(path)
    found = []
    for file in sorted(p for p in path.rglob("*") if p.is_file()):
        relative = file.relative_to(path)
        if any(part.startswith(".") for part in relative.parts):
            continue
        if any(
            relative.match(pattern) or file.name == pattern for pattern in MODEL_FILES
        ):
            found.append(file)
    return found


def sha256_model_directory(path: str | Path) -> str:
    """SHA-256 of a model directory's weights, configuration and tokenizer
    files (`model_directory_files`): each file's path and hash, sorted. A
    file is hashed as with `sha256_path`; before 0.4.0 the directory hash
    covered every file (`sha256_path`), which still verifies."""
    path = Path(path)
    if not path.is_dir():
        return sha256_file(path)
    files = model_directory_files(path)
    lines = [f"{p.relative_to(path).as_posix()}\t{sha256_file(p)}" for p in files]
    return sha256_text("\n".join(lines))


def spec_hash(spec: dict[str, Any]) -> str:
    """SHA-256 of the spec's canonical JSON form.

    Key order and file formatting do not change the hash; any declared value
    does. The `run` and `local` tables are left out.
    """
    declared = {k: v for k, v in spec.items() if k not in UNHASHED_TABLES}
    return sha256_text(canonical_json(declared))


def unpinned(spec: dict[str, Any]) -> list[str]:
    """What the spec leaves without a content hash: `model`, `dataset`.

    A model is pinned by `sha256` (the file's hash) or `weights_sha256` (the
    order-independent hash of a GGUF file's contents; see gguf.py); a
    dataset by `sha256` (the file's bytes) or `content_sha256` (its rows,
    as a suite's lock pins them).
    """
    missing = []
    model = spec.get("model", {})
    if not (model.get("sha256") or model.get("weights_sha256")):
        missing.append("model.sha256 or model.weights_sha256")
    dataset = spec.get("dataset", {})
    if not (dataset.get("sha256") or dataset.get("content_sha256")):
        missing.append("dataset.sha256")
    return missing


def set_in_text(text: str, table: str, key: str, value: Any) -> str:
    """The spec's TOML text with `table.key` set to `value`, changing only
    that line: an existing key's line is replaced (its comment kept), a new
    key goes after the table's last key, and a new table at the end.
    Comments and layout elsewhere are kept, unlike `dump_spec`."""
    lines = text.splitlines()
    header = re.compile(r"^\s*\[\s*([A-Za-z0-9_.-]+)\s*\]\s*(#.*)?$")
    assignment = re.compile(rf"^(\s*){re.escape(key)}\s*=\s*(.*?)(\s+#.*)?$")
    current, start, end = None, None, None
    for index, line in enumerate(lines):
        found = header.match(line)
        if found:
            if current == table:
                end = index
                break
            current = found.group(1)
            if current == table:
                start = index
    if start is not None and end is None:
        end = len(lines)
    written = f"{key} = {_toml_value(value)}"
    if start is None:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", f"[{table}]", written]
        return "\n".join(lines) + "\n"
    last = start
    for index in range(start + 1, end):
        if (found := assignment.match(lines[index])) is not None:
            comment = found.group(3) or ""
            lines[index] = f"{found.group(1)}{written}{comment}"
            return "\n".join(lines) + "\n"
        if lines[index].strip() and not lines[index].lstrip().startswith("#"):
            last = index
    lines.insert(last + 1, written)
    return "\n".join(lines) + "\n"
