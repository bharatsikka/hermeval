# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The runner: send every dataset item to an engine and store what comes back.

Output, in `<out>/<run name>-<first 12 characters of the spec hash>/`:

- `manifest.json`: the spec, its hash and the observed environment
- `responses.jsonl`: one line per seed, repeat and item, with the raw response
- `summary.json`: scores, lengths and timing, written when the run completes

A run that stops part-way continues from where it stopped when started again.
"""

import itertools
import json
import threading
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from hermeval import engines, manifest, scoring, template
from hermeval import task as tasks
from hermeval.spec import (
    canonical_json,
    load_spec,
    sha256_file,
    sha256_model_directory,
    sha256_path,
    sha256_text,
    spec_hash,
)


def load_items(
    path: Path, limit: int | None, declared_format: str | None = None
) -> list[dict[str, Any]]:
    """Dataset items from a JSON Lines, JSON, Parquet or CSV file
    (`hermeval.datasets`): the first `limit`, in file order."""
    from hermeval import datasets

    items = datasets.read_rows(Path(path), declared_format)
    return items[:limit] if limit else items


def load_fewshot(spec: dict[str, Any], spec_path: Path, task) -> list[tuple[str, str]]:
    """The worked examples put before every question: the first
    `prompt.fewshot` items of `local.fewshot_path`, each as its question and
    its whole reference answer (for GSM8K, the worked solution). The same
    examples, in the same order, for every question. Empty without
    `prompt.fewshot`."""
    count = spec["prompt"].get("fewshot", 0)
    if not count:
        return []
    if task.harness:
        raise ValueError(
            "prompt.fewshot is for tasks defined in [scoring]; a harness task "
            "runs zero-shot (task.num_fewshot = 0)"
        )
    if task.multiple_choice:
        raise ValueError(
            "prompt.fewshot supports tasks where the model writes an answer, "
            "not multiple choice"
        )
    path = spec["local"].get("fewshot_path")
    if not path:
        raise ValueError("prompt.fewshot needs local.fewshot_path, the examples file")
    examples = load_items((Path(spec_path).parent / path).resolve(), None)
    if len(examples) < count:
        raise ValueError(
            f"local.fewshot_path has {len(examples)} examples; prompt.fewshot "
            f"asks for {count}"
        )
    return [
        (task.question(example), str(task.reference(example)))
        for example in examples[:count]
    ]


def render_messages(
    prompt: dict[str, Any],
    question: str,
    choices: list[str] | None = None,
    labels: list[str] | None = None,
    shots: list[tuple[str, str]] | None = None,
) -> list[dict[str, str]]:
    """The chat messages for one item. `{question}` in the template is
    replaced by the question and, for multiple choice, `{choices}` by the
    choices, one per line after their labels (`A. ...`). Without a template
    the question is sent as it is. Each worked example in `shots` comes
    first, as a question in the same template and its answer."""
    messages = []
    if prompt.get("system"):
        messages.append({"role": "system", "content": prompt["system"]})
    template_text = prompt.get("template", "{question}")
    for example, answer in shots or []:
        messages.append(
            {"role": "user", "content": template_text.replace("{question}", example)}
        )
        messages.append({"role": "assistant", "content": answer})
    content = template_text.replace("{question}", question)
    if choices is not None:
        content = content.replace(
            "{choices}",
            scoring.format_choices(choices, labels or list(scoring.LETTERS)),
        )
    messages.append({"role": "user", "content": content})
    return messages


def request_body(spec: dict[str, Any], messages: list[dict[str, str]]) -> dict:
    """The request sent to the engine: the messages, every declared setting
    and the neutral value of every other sampling setting the engine takes
    (`engines.sampling`).

    `context_length` is set when the engine starts, not per request, so it is
    declared in the spec but not sent. A streamed request also asks for the
    token counts, which an engine sends last only when asked.
    """
    settings = engines.sampling(spec, "chat")
    served_name = spec["model"].get("served_name", spec["model"]["name"])
    body = {"model": served_name, "messages": messages, **settings}
    if settings.get("stream"):
        body["stream_options"] = {"include_usage": True}
    return body


def complete(
    endpoint: str, body: dict, timeout: float, route: str = "chat"
) -> tuple[dict, dict | None]:
    """Send one request; return the engine's reply as a chat completion and,
    for a streamed request, its timing.

    A streamed reply arrives as many small pieces. They are put back
    together into the shape of a whole reply, so that everything after this
    reads both kinds the same way. The timing has the seconds until the
    first token arrived and the seconds between each later arrival.
    """
    url = engines.route_url(endpoint, route)
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **engines.auth(url)},
    )
    started = time.monotonic()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        if not body.get("stream"):
            return engines.normalise(route, json.loads(response.read())), None
        if route == "ollama-generate":
            return _assemble_lines(response, started)
        return _assemble(response, started)


def _timing(arrivals: list[float]) -> dict[str, Any]:
    return {
        "first_token_seconds": round(arrivals[0], 4) if arrivals else None,
        "token_gaps": [
            round(b - a, 5) for a, b in zip(arrivals, arrivals[1:], strict=False)
        ],
    }


class IncompleteAnswer(ValueError):
    """A streamed answer that ended before the engine said it was done: the
    connection closed without `[DONE]` and a finish reason (or, on Ollama's
    native API, without `done`). It is not an answer, so it is not stored."""


def incomplete(record: dict[str, Any]) -> bool:
    """A stored answer cut off before the engine finished; see
    `metrics.incomplete`. A resume asks it again."""
    from hermeval import metrics

    return metrics.incomplete(record)


def _assemble(response: Any, started: float) -> tuple[dict, dict]:
    """Server-sent events, from a chat or completions endpoint."""
    reply: dict[str, Any] = {}
    text: list[str] = []
    tokens: list[dict] = []
    finish = None
    arrivals: list[float] = []
    done = False
    for line in response:
        line = line.decode("utf-8").strip()
        if not line.startswith("data:"):
            continue
        data = line[len("data:") :].strip()
        if data == "[DONE]":
            done = True
            break
        piece = json.loads(data)
        for key, value in piece.items():
            if key != "choices":
                reply[key] = value
        for choice in piece.get("choices") or []:
            content = (
                (choice.get("delta") or {}).get("content") or choice.get("text") or ""
            )
            new = engines.legacy_tokens(choice.get("logprobs"))
            if content or new:
                arrivals.append(time.monotonic() - started)
            text.append(content)
            tokens.extend(new)
            finish = choice.get("finish_reason") or finish
    if finish is None:
        raise IncompleteAnswer(
            "the streamed answer ended without a finish reason"
            + ("" if done else " or [DONE]")
            + f" after {len(''.join(text))} characters"
        )
    return engines.as_chat("".join(text), finish, tokens, reply), _timing(arrivals)


def _assemble_lines(response: Any, started: float) -> tuple[dict, dict]:
    """One JSON object per line, as Ollama's native API streams."""
    text: list[str] = []
    tokens: list[dict] = []
    last: dict[str, Any] = {}
    arrivals: list[float] = []
    for line in response:
        line = line.decode("utf-8").strip()
        if not line:
            continue
        piece = json.loads(line)
        if piece.get("response") or piece.get("logprobs"):
            arrivals.append(time.monotonic() - started)
        text.append(piece.get("response") or "")
        tokens.extend(piece.get("logprobs") or [])
        last = piece
        if piece.get("done"):
            break
    if not last.get("done"):
        raise IncompleteAnswer(
            f"Ollama's stream ended without done after {len(''.join(text))} characters"
        )
    whole = {**last, "response": "".join(text), "logprobs": tokens}
    return engines.normalise("ollama-generate", whole), _timing(arrivals)


def _done(
    path: Path, items: list[dict[str, Any]] | None = None
) -> set[tuple[int | None, int, int]]:
    """The answers already stored, as (seed, repeat, item). An answer stored
    cut off, or to another question than the one now at its index (its
    `item_sha256` differs), is asked again; the new answer, stored after it,
    replaces it when the run is read."""
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as file:
        records = [json.loads(line) for line in file if line.strip()]
    hashes = (
        [sha256_text(canonical_json(item)) for item in items]
        if items is not None
        else None
    )

    def same_question(record: dict[str, Any]) -> bool:
        if hashes is None or record.get("item_sha256") is None:
            return True
        index = record["item"]
        return index < len(hashes) and hashes[index] == record["item_sha256"]

    return {
        (r.get("seed"), r["repeat"], r["item"])
        for r in records
        if not incomplete(r) and same_question(r)
    }


def seeds_of(spec: dict[str, Any]) -> list[int | None]:
    """The seeds a run goes through: `determinism.seeds`, or the one in
    `[settings]`, or none at all."""
    listed = spec.get("determinism", {}).get("seeds")
    if listed:
        return list(listed)
    return [spec["settings"].get("seed")]


def request_order(spec: dict[str, Any], count: int) -> list[int]:
    """The order the questions are asked in, by their position in the
    dataset: the file's order, or shuffled with `determinism.order_seed`.
    Every pass uses the same order. What an engine reuses between requests
    (a prefix cache) depends on what came before, so the order is an input,
    recorded in the manifest."""
    import random

    determinism = spec.get("determinism", {})
    order = list(range(count))
    if determinism.get("order", "file") == "shuffled":
        random.Random(determinism.get("order_seed", 0)).shuffle(order)
    return order


def prepare(
    spec_path: str | Path, checked: dict | None = None, allow_mismatch: bool = False
) -> dict[str, Any]:
    """Load the spec, check the declared hashes and build the manifest.

    `checked` holds what `preflight` rendered (see its `keep`). Its prompts
    are used only when the spec and the dataset are still exactly those
    they were rendered from; otherwise every prompt is rendered again.
    Either way the prompts' hashes are checked against the spec below.
    """
    spec_path = Path(spec_path).resolve()
    spec = load_spec(spec_path)
    local = spec.get("local", {})
    for key in ("endpoint", "dataset_path"):
        if key not in local:
            raise ValueError(f"{spec_path}: [local] needs `{key}`")
    endpoint = local["endpoint"].rstrip("/")
    engines.use_key(endpoint, local.get("api_key_env"))

    from hermeval import datasets

    dataset_path = (spec_path.parent / local["dataset_path"]).resolve()
    dataset_sha256 = sha256_file(dataset_path)
    all_rows = datasets.read_rows(dataset_path, spec["dataset"].get("format"))
    content_sha256 = datasets.content_sha256(all_rows)
    declared = spec["dataset"].get("sha256")
    declared_content = spec["dataset"].get("content_sha256")
    # The rows decide: the same rows in another file are the pinned data.
    mismatch = None
    rows_verified = None
    rows_check = None
    if declared_content and declared_content != content_sha256:
        from hermeval import preflight

        rows_check = preflight._rows_check(spec, spec_path, all_rows)
    if rows_check and rows_check[0]:
        # The rows asked are the pinned rows, row by row: comparable on them.
        rows_verified = spec["dataset"].get("items")
    elif declared_content and declared_content != content_sha256:
        mismatch = (
            f"the dataset's rows hash to {content_sha256}, the spec pins "
            f"content_sha256 {declared_content}"
            + (f" ({rows_check[1]})" if rows_check else "")
        )
    elif not declared_content and declared and declared != dataset_sha256:
        mismatch = (
            f"{dataset_path} has sha256 {dataset_sha256}, the spec declares {declared}"
        )
    if mismatch and not allow_mismatch:
        raise ValueError(mismatch)

    model_sha256 = None
    if local.get("model_path"):
        model_path = (spec_path.parent / local["model_path"]).resolve()
        # The hash `check`, `hermeval weights` and the manifest use: for a
        # directory, its weights, configuration and tokenizer files, so a
        # download cache or a .git folder does not change it. A pin made
        # before 0.4.0 over every file still verifies.
        model_sha256 = sha256_model_directory(model_path)
        declared = spec["model"].get("sha256")
        if (
            declared
            and declared != model_sha256
            and not (model_path.is_dir() and declared == sha256_path(model_path))
        ):
            raise ValueError(
                f"the model {'directory' if model_path.is_dir() else 'file'} has "
                f"sha256 {model_sha256}, the spec declares {declared}"
            )

    checked = checked or {}
    if (
        checked.get("rendered")
        and checked.get("spec") == spec
        and checked.get("dataset_sha256") == dataset_sha256
    ):
        items, rendered = checked["items"], checked["rendered"]
    else:
        items = load_items(
            dataset_path, spec["dataset"].get("items"), spec["dataset"].get("format")
        )
        rendered = render_all(spec, spec_path, endpoint, items)

    record = manifest.build(spec, spec_path, endpoint, dataset_sha256, model_sha256)
    record.setdefault("dataset", {})["content_sha256_observed"] = content_sha256
    if rows_verified:
        record["dataset"]["rows_verified"] = {
            "rows": rows_verified,
            "file_differs": rows_check[1],
        }
    if mismatch:
        # Run with --allow-mismatch: other data than the pin, so the results
        # are not comparable with runs on the pinned data.
        record["comparable"] = False
        record["not_comparable_because"] = [mismatch]
    record["prompts"] = _prompts_summary(
        spec,
        rendered["prompts"],
        lambda field: whole_file_pin(
            spec, spec_path, endpoint, rendered["prompts"], field
        ),
        other_data=bool(mismatch),
        pinned_rows=lambda: prompt_rows(spec, spec_path),
    )
    for differs in record["prompts"].get("pin_differs", []):
        record["not_comparable_because"].append(
            differs + " (the rows differ from the pin; a change of template or "
            "tokenizer would show here too)"
        )
    record["prompts"]["render"] = spec["prompt"].get("render", "engine")
    record["prompts"]["template"] = rendered["template"]
    record["task"] = tasks.from_spec(spec, spec_path).describe()
    # Every setting each request carries: the declared ones and the neutral
    # value of every other sampling setting the engine takes.
    mode = spec["prompt"].get("render", "engine")
    record["settings_sent"] = engines.sampling(
        spec, "chat" if mode == "engine" else engines.raw_route(spec["engine"]["name"])
    )
    return {
        "spec": spec,
        "endpoint": endpoint,
        "items": items,
        **rendered,
        "manifest": record,
    }


def render_all(
    spec: dict[str, Any],
    spec_path: Path,
    endpoint: str,
    items: list[dict],
    start: int = 0,
) -> dict[str, Any]:
    """Every item's request, and its prompt as the model will receive it.

    `[prompt] render` says who applies the model's chat template: the
    engine ("engine", the default; messages are sent), or hermeval
    ("hermeval"; the finished text is sent, as the published studies do).
    """
    if not items:
        raise ValueError("the dataset has no questions")
    task = tasks.from_spec(spec, spec_path)
    for field in task.fields():
        missing = next((i for i, item in enumerate(items) if field not in item), None)
        if missing is not None:
            raise ValueError(
                f"question {missing + 1} of the dataset has no field '{field}' "
                "(set question_field and answer_field in [scoring] if it is named "
                "otherwise)"
            )
    mode = spec["prompt"].get("render", "engine")
    if mode not in ("engine", "hermeval", "plain"):
        raise ValueError(
            f'prompt.render is "{mode}"; it must be "engine", "hermeval" or "plain"'
        )
    engine = spec["engine"]["name"]
    shots = load_fewshot(spec, spec_path, task)
    # `start`: the position of the first item in the dataset file, which a
    # harness task's few-shot examples depend on.
    messages = [
        render_messages(
            spec["prompt"],
            task.question_at(item, start + index),
            task.choices(item),
            task.labels,
            shots,
        )
        for index, item in enumerate(items)
    ]
    if task.kind == "loglikelihood" and mode == "engine":
        raise ValueError(
            "multiple choice by probability scores text, so it needs "
            'prompt.render = "plain" or "hermeval"'
        )
    model = spec["model"].get("served_name", spec["model"]["name"])
    if mode == "plain":
        texts = [_plain_text(one) for one in messages]
        return _text_requests(spec, task, endpoint, engine, model, texts, None)
    if mode == "engine":
        bodies = [request_body(spec, m) for m in messages]
        prompts = [engines.rendered_prompt(endpoint, engine, body) for body in bodies]
        return {"route": "chat", "bodies": bodies, "prompts": prompts, "template": None}
    found = template.find(spec, spec_path)
    date = template.prompt_date(spec)
    texts = [template.render(found, m, date) for m in messages]
    used = {
        "source": manifest.portable_source(found["source"], Path(spec_path).parent),
        "sha256": found["sha256"],
        # The date the template saw, when it prints one into the prompt.
        "date": date if template.prints_date(found) else None,
    }
    return _text_requests(
        spec, task, endpoint, engine, model, texts, used, found.get("bos_token")
    )


def _plain_text(messages: list[dict]) -> str:
    """Messages as one text, with no chat template: the examples written out
    in turn, each followed by its answer, separated by blank lines."""
    ms = [m for m in messages if m["role"] != "system"]
    return (
        "\n\n".join(
            f"{m['content']} {n['content']}"
            for m, n in zip(ms[:-1:2], ms[1:-1:2], strict=True)
        )
        + ("\n\n" if len(ms) > 1 else "")
        + ms[-1]["content"]
    )


def plain_text_hashes(
    spec: dict[str, Any], spec_path: Path, items: list[dict]
) -> list[str]:
    """Each item's finished text hash for `render = "plain"`, with no
    engine. They depend only on the task, the template, the few-shot
    examples and the rows, not on the model, so a suite pins them in
    advance."""
    task = tasks.from_spec(spec, spec_path)
    shots = load_fewshot(spec, spec_path, task)
    return [
        sha256_text(
            _plain_text(
                render_messages(
                    spec["prompt"],
                    task.question_at(item, index),
                    task.choices(item),
                    task.labels,
                    shots,
                )
            )
        )
        for index, item in enumerate(items)
    ]


def plain_text_sha256(spec: dict[str, Any], spec_path: Path, items: list[dict]) -> str:
    """`[prompt] text_sha256` for `render = "plain"`: the items' text hashes
    combined as `_prompts_summary` combines them."""
    return sha256_text("\n".join(plain_text_hashes(spec, spec_path, items)))


def _text_requests(
    spec, task, endpoint, engine, model, texts, used, start=None
) -> dict:
    """Requests that send finished text: to generate from it, or, for
    multiple choice by probability, the text each choice is scored after.
    `start`: the start token the chat template writes, if any."""
    prompts = [engines.text_prompt(endpoint, engine, model, text) for text in texts]
    if task.kind == "loglikelihood":
        return {
            "route": "loglikelihood",
            "bodies": [{"model": model, "prompt": text} for text in texts],
            "prompts": prompts,
            "template": used,
        }
    bodies = [engines.raw_body(spec, text) for text in texts]
    for body, prompt in zip(bodies, prompts, strict=True):
        if prompt and prompt.get("send_tokens"):
            # llama.cpp or vLLM would add a second start token to the text:
            # the tokens, without it, are sent instead (`engines.text_prompt`).
            body["prompt"] = prompt["send_tokens"]
    if (
        start
        and engine in engines.MEASURED_START
        and any(text.startswith(start) for text in texts)
    ):
        # An engine that reports no tokens (SGLang, Ollama): whether it adds
        # its own start token is measured, and if it does, the text is sent
        # without the template's, so the model gets it once.
        doubles = engines.doubles_start(endpoint, engine, model, start)
        for body, prompt, text in zip(bodies, prompts, texts, strict=True):
            prompt["engine_adds_start"] = doubles
            if doubles is True and text.startswith(start):
                body["prompt"] = text[len(start) :]
                prompt["start_sent_by_engine"] = True
    return {
        "route": engines.raw_route(engine),
        "bodies": bodies,
        "prompts": prompts,
        "template": used,
    }


def whole_file_pin(
    spec: dict[str, Any],
    spec_path: Path,
    endpoint: str,
    used: list,
    field: str,
) -> str | None:
    """The prompt hash (`field`) over every question in the dataset file,
    not only the first `dataset.items` used: a pin made over the whole file
    then verifies a run on any first part of it. The prompts already
    rendered (`used`, the first ones) are reused; only the rest are
    rendered. None when a prompt has no such hash."""
    path = (spec_path.parent / spec["local"]["dataset_path"]).resolve()
    # Rendering a whole file can take minutes on every check, so the result
    # is kept in hermeval's cache, under everything it depends on: the
    # file, the spec's prompt, task and model, the engine and the hashes
    # of the prompts used (which change with the template or tokenizer).
    key = sha256_text(
        canonical_json(
            {
                "file": sha256_file(path),
                "field": field,
                "prompt": spec.get("prompt"),
                "scoring": spec.get("scoring"),
                "task": spec.get("task"),
                "model": spec.get("model"),
                "engine": {k: spec["engine"].get(k) for k in ("name", "version")},
                "endpoint": endpoint,
                # What the engine reports (the model file it loaded, its
                # defaults) and the build it runs: a model swapped under the
                # same name, or an engine rebuilt under the same version,
                # gives another key.
                "observed": _engine_identity(spec, endpoint),
                "used": [p.get(field) if p else None for p in used],
            }
        )
    )
    cached = (_pin_cache() or {}).get(key)
    if cached:
        return cached
    every = load_items(path, None, spec["dataset"].get("format"))
    prompts = list(used)
    if len(every) > len(used):
        prompts += render_all(
            spec, spec_path, endpoint, every[len(used) :], start=len(used)
        )["prompts"]
    hashes = [p.get(field) if p else None for p in prompts]
    if not hashes or not all(hashes):
        return None
    found = sha256_text("\n".join(hashes))
    _pin_cache_store(key, found)
    return found


def _engine_identity(spec: dict[str, Any], endpoint: str) -> Any:
    from hermeval import machine

    served = spec["model"].get("served_name", spec["model"]["name"])
    try:
        observed = engines.observed(endpoint, spec["engine"]["name"], served)
    except (OSError, ValueError, KeyError):
        observed = None
    try:
        process = (
            machine.engine_process(endpoint) if machine.is_local(endpoint) else None
        )
    except (OSError, ValueError):
        process = None
    from hermeval import harness, manifest

    try:
        reported = harness._stable(manifest.engine_reported(endpoint))
    except (OSError, ValueError):
        reported = None
    return {
        "observed": observed,
        # The model list without its clocks: the model's id and, on
        # llama.cpp, its size and parameter count.
        "reported": reported,
        "build": (process or {}).get("executable"),
        "interpreter": (process or {}).get("interpreter"),
    }


def _pin_file() -> Path | None:
    from hermeval import machine

    try:
        folder = machine.cache_directory()
        folder.mkdir(parents=True, exist_ok=True)
        return folder / "prompt-pins.json"
    except OSError:
        return None


def _pin_cache() -> dict[str, str] | None:
    path = _pin_file()
    if path is None or not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _pin_cache_store(key: str, value: str) -> None:
    path = _pin_file()
    if path is None:
        return
    cache = _pin_cache() or {}
    cache[key] = value
    # The most recent few hundred are enough.
    if len(cache) > 500:
        cache = dict(list(cache.items())[-500:])
    try:
        path.write_text(json.dumps(cache))
    except OSError:
        pass


def prompt_rows(spec: dict[str, Any], spec_path: Path) -> list[str] | None:
    """Each pinned prompt's text hash, one per row (`local.prompt_rows_path`,
    which `suite core` sets), or None."""
    where = spec.get("local", {}).get("prompt_rows_path")
    if not where:
        return None
    try:
        return (Path(spec_path).parent / where).read_text().split()
    except OSError:
        return None


def _prompts_summary(
    spec: dict[str, Any],
    prompts: list,
    whole=None,
    other_data: bool = False,
    pinned_rows=None,
) -> dict[str, Any]:
    """One hash for all rendered prompts, checked against the spec's.

    `[prompt] tokens_sha256` pins the tokens the model receives (the
    template, the model's chat template and its tokenizer together), where
    the engine can report them. With `render = "hermeval"`,
    `[prompt] text_sha256` pins the finished text, on any engine. A pin
    matches the prompts used, or the prompts of every question in the file
    (`whole(field)`, asked only when the first does not match), so that a
    pin over the whole file verifies a run on its first part.

    `other_data`: the run reads other rows than the dataset's pin, allowed
    (--allow-mismatch). Its prompts then differ from their pin because its
    questions do: the difference is recorded (`pin_differs`), not refused,
    and the run is already not comparable.
    """
    found: dict[str, Any] = {"items": len(prompts), "tokens_sha256": None}
    for field in ("tokens_sha256", "text_sha256"):
        declared = spec["prompt"].get(field)
        hashes = [p.get(field) if p else None for p in prompts]
        if prompts and all(hashes):
            combined = sha256_text("\n".join(hashes))
            found[field] = combined
            if declared and declared != combined and whole is not None:
                over_file = whole(field)
                if over_file == declared:
                    found[f"{field}_whole_file"] = over_file
                    continue
            # Each pinned prompt's hash (`pinned_rows`, for text): the
            # prompts asked are the first pinned ones, row by row, whatever
            # the rest of the file.
            rows = pinned_rows() if declared and pinned_rows else None
            if (
                field == "text_sha256"
                and rows
                and declared != combined
                and hashes == rows[: len(hashes)]
            ):
                found[f"{field}_rows"] = len(hashes)
                continue
            if declared and declared != combined:
                message = (
                    f"the rendered prompts have {field} {combined}, "
                    f"the spec declares {declared}"
                )
                if not other_data:
                    raise ValueError(message)
                found.setdefault("pin_differs", []).append(message)
        elif declared:
            raise ValueError(
                f"the spec declares prompt.{field}, but {spec['engine']['name']} "
                "cannot report the tokens it renders"
                if field == "tokens_sha256"
                else 'the spec declares prompt.text_sha256, which needs render = "hermeval" or "plain"'
            )
    counts = [p.get("token_count") if p else None for p in prompts]
    if prompts and all(c is not None for c in counts):
        found["token_count"] = sum(counts)
    repeated = sum(1 for p in prompts if p and p.get("repeated_start") is not None)
    if repeated:
        found["repeated_start_tokens"] = repeated
    return found


def _dataset_difference(before: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """Whether the rows the questions come from changed: a resume onto other
    rows would put answers to other questions under one manifest. A run
    from before 0.6.5 recorded no content hash: its file hash is compared
    instead, and when neither is known that is said, not taken for other
    data."""
    old, new = before.get("dataset") or {}, now.get("dataset") or {}
    if not (old or new):
        return []
    if old.get("content_sha256_observed"):
        if old["content_sha256_observed"] != new.get("content_sha256_observed"):
            return [
                f"dataset content: {old['content_sha256_observed']} then, "
                f"{new.get('content_sha256_observed')} now"
            ]
        return []
    if old.get("sha256_observed"):
        pinned = ((now.get("spec") or {}).get("dataset") or {}).get("content_sha256")
        if old["sha256_observed"] != new.get("sha256_observed") and (
            pinned and new.get("content_sha256_observed") == pinned
        ):
            # Another file now, whose rows are the pinned ones; any stored
            # answer whose question changed is asked again (`_done`), so
            # every answer kept is to a pinned question.
            return [
                f"dataset file: {old['sha256_observed']} then, "
                f"{new.get('sha256_observed')} now, with the pinned rows (a run "
                "from before 0.6.5 recorded only the file's hash)"
            ]
        if old["sha256_observed"] != new.get("sha256_observed"):
            return [
                f"dataset content: file {old['sha256_observed']} then, "
                f"{new.get('sha256_observed')} now (a run from before 0.6.5 "
                "recorded only the file's hash)"
            ]
        return []
    return [
        "dataset rows not recorded then (a run from before 0.6.5): stored "
        "answers whose question changed are asked again"
    ]


def setup_differences(before: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """What differs between the setup a run started on (its stored
    manifest) and the one it would continue on: the engine's version and
    configuration, the weights it serves, the GPUs and driver, and CUDA.
    Counters that grow while an engine runs (vLLM's prefix-cache counts) are
    left out."""

    def configuration(record: dict) -> dict:
        reported = (record.get("engine_configuration") or {}).get("reported") or {}
        return {
            k: v
            for k, v in reported.items()
            if not k.startswith("prefix_cache_") and k != "launch_command"
        }

    def gpus(record: dict) -> list:
        return [
            ",".join(p.strip() for p in g.split(",")[:2])
            for g in record.get("gpus") or []
        ]

    def weights(record: dict) -> tuple:
        served = (record.get("model") or {}).get("served") or {}
        return served.get("sha256"), served.get("weights_sha256")

    checks = [
        ("engine version", lambda r: (r.get("engine_observed") or {}).get("version")),
        ("engine configuration", configuration),
        ("weights served", weights),
        ("GPUs and driver", gpus),
        ("CUDA", lambda r: r.get("cuda")),
        ("comparable", lambda r: r.get("comparable", True)),
    ]
    found = _dataset_difference(before, now)
    for what, read in checks:
        old, new = read(before), read(now)
        if old != new:
            found.append(f"{what}: {old} then, {new} now")
    return found


# The first version of hermeval that scores each choice as the harness
# encodes a (context, continuation) pair (#163). A run scored by answer
# probability before it may hold other log-likelihoods, on tokenizers where
# a choice alone tokenizes differently: it is not reused without asking.
PAIR_SCORING = (0, 8, 0)


def version_key(text: str) -> tuple[int, ...]:
    """A version's numbers, for ordering (`0.7.1` before `0.8.0`); text that
    is not a version sorts first."""
    numbers = []
    for part in text.split("."):
        digits = part[: len(part) - len(part.lstrip("0123456789"))]
        if not digits:
            return tuple(numbers) or (-1,)
        numbers.append(int(digits))
    return tuple(numbers)


def made_by(record: dict[str, Any]) -> str | None:
    """Which hermeval made a run, from its manifest, when that is not this
    one: `hermeval 0.7.1`, or `an unknown version` when the manifest
    records none; None for this version."""
    from hermeval import __version__

    recorded = record.get("hermeval_version")
    if recorded and str(recorded) == __version__:
        return None
    return f"hermeval {recorded}" if recorded else "an unknown version"


def scored_before_pairs(record: dict[str, Any]) -> bool:
    """Whether a run was scored by answer probability by a version of
    hermeval before `PAIR_SCORING` (or one that recorded no version)."""
    if (record.get("task") or {}).get("method") != "choice_logprob":
        return False
    return version_key(str(record.get("hermeval_version") or "")) < PAIR_SCORING


def _finished_elsewhere(
    path: Path, anyway: bool, notice: Callable[[str], None] | None
) -> None:
    """A finished run that another version of hermeval made: its answers
    are reused as they are, so say which version made it, and refuse one
    scored by answer probability before `PAIR_SCORING` unless `anyway`."""
    record = json.loads(path.read_text())
    who = made_by(record)
    if who is None:
        return
    old = scored_before_pairs(record)
    if old and not anyway:
        raise ValueError(
            f"{path.parent} was scored by answer probability by {who}, before "
            "choices were tokenized as the harness encodes a pair (0.8.0): on "
            "some tokenizers its log-likelihoods differ. Use another results "
            "folder, or --resume-anyway to reuse it as it is (in the UI: "
            "Continue a run started on another setup)"
        )
    if notice is not None:
        notice(
            f"{path.parent} was made by {who}; its stored answers are reused"
            + (" as they are (--resume-anyway)" if old else "")
        )


def _same_build(path: Path, now: dict[str, Any], anyway: bool) -> None:
    """Refuse to add answers to a run that another build of hermeval, or
    another setup, started.

    The stored manifest describes the run, so every answer in it must come
    from the hermeval revision and the environment it records, and from the
    same engine, weights and hardware (see `setup_differences`). When any of
    them differ, the run continues only with `anyway`, and the manifest then
    lists, under `resumed_anyway`, each revision, environment and difference
    that added answers after the first.
    """
    record = json.loads(path.read_text())
    before = (record.get("hermeval_revision"), record.get("environment"))
    after = (now.get("hermeval_revision"), now.get("environment"))
    differences = setup_differences(record, now)
    # Without a revision (a pip install), the version is what tells two
    # builds of hermeval apart.
    versions = (record.get("hermeval_version"), now.get("hermeval_version"))
    if None not in versions and versions[0] != versions[1]:
        differences = [
            f"hermeval version: {versions[0]} then, {versions[1]} now",
            *differences,
        ]
    if before[0] != after[0]:
        differences = [
            f"hermeval revision: {before[0]} then, {after[0]} now",
            *differences,
        ]
    if before[1] != after[1]:
        differences = [
            "environment: "
            f"{(before[1] or {}).get('nix_revision')} then, "
            f"{(after[1] or {}).get('nix_revision')} now",
            *differences,
        ]
    if before == after and not differences:
        return
    if before == after and not anyway:
        raise ValueError(
            f"{path.parent} was started on another setup: "
            + "; ".join(differences)
            + ". To add answers to it anyway, use --resume-anyway (in the UI: "
            "Continue a run started on another setup), or another results "
            "folder"
        )
    if not anyway:
        what = "hermeval revision" if before[0] != after[0] else "environment"
        old, new = (
            (before[0], after[0])
            if before[0] != after[0]
            else (
                (before[1] or {}).get("nix_revision"),
                (after[1] or {}).get("nix_revision"),
            )
        )
        raise ValueError(
            f"{path.parent} was started by {what} {old or 'unknown'}, this is "
            f"{new or 'unknown'}; to add answers to it anyway, use --resume-anyway "
            "(in the UI: Continue a run started on another setup), or "
            "another results folder"
        )
    from datetime import UTC, datetime

    # Continued on other data than the pin, or on other rows than the run
    # started with: the whole run is not comparable.
    if now.get("comparable") is False or any(
        d.startswith("dataset content") for d in differences
    ):
        record["comparable"] = False
        reasons = record.setdefault("not_comparable_because", [])
        reasons += now.get("not_comparable_because") or []
        reasons += [d for d in differences if d.startswith("dataset content")]
    record.setdefault("resumed_anyway", []).append(
        {
            "hermeval_revision": after[0],
            "environment": after[1],
            "differences": differences,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    path.write_text(json.dumps(record, indent=2) + "\n")


class Stopped(RuntimeError):
    """The run was asked to stop. The answers stored so far are kept."""

    def __init__(self, directory: Path, stored: int | None = None):
        told = f"stopped after {stored} answers" if stored is not None else "stopped"
        super().__init__(
            f"{told}; they are kept in {directory}: run the same command to continue"
        )
        self.directory = directory
        self.stored = stored


def run(
    spec_path: str | Path,
    out: str | Path,
    timeout: float = 600.0,
    progress: Callable[[int, int, dict[str, Any]], None] | None = None,
    cancel: threading.Event | None = None,
    on_start: Callable[[Path, int, int], None] | None = None,
    resume_anyway: bool = False,
    allow_mismatch: bool = False,
    notice: Callable[[str], None] | None = None,
) -> Path:
    """Run the spec and return the directory the results are in.

    `progress`, if given, is called after each stored answer with the number
    of answers stored so far, the total, and the answer's record.
    `on_start`, if given, is called once with the results directory, the
    answers already stored (from an earlier, interrupted run) and the total.
    Setting `cancel` stops the run after the answers in flight; it raises
    `Stopped`, and starting the run again continues where it stopped.

    A stopped run continues only with the hermeval revision and environment
    that started it (see `_same_build`); `resume_anyway` continues with
    another, and records that in the manifest. A finished run that another
    version made is reused: `notice`, if given, is told which version made
    it, and one scored by answer probability before 0.8.0 is refused
    without `resume_anyway` (see `_finished_elsewhere`).
    """
    # The same checklist as `hermeval check`: a run never starts with an
    # item to fix, so a stored result is never one the checks would refuse.
    from hermeval import preflight

    # The prompts the checklist rendered are reused, so each is rendered once.
    checked: dict[str, Any] = {}
    checks = preflight.preflight(spec_path, keep=checked, allow_mismatch=allow_mismatch)
    if preflight.blocked(checks):
        refused = [c for c in checks if c.status == preflight.BLOCKED]
        lines = [f"the checklist has {len(refused)} item(s) to fix before a run:"]
        for check in refused:
            lines.append(f"  {check.name}: {check.message}")
            if check.fix:
                lines.append(f"    -> {check.fix}")
        lines.append(f"(hermeval check {spec_path} shows the whole checklist)")
        raise ValueError("\n".join(lines))
    prepared = prepare(spec_path, checked, allow_mismatch)
    # The level the checks reach before any answer; the summary gives the
    # level the finished run keeps (hermetic only if its repeats agree).
    prepared["manifest"]["level"] = preflight.level(checks)
    prepared["manifest"]["hermetic"] = preflight.hermetic(checks)
    prepared["manifest"]["checklist"] = {
        "level": preflight.level(checks),
        "hermetic": preflight.hermetic(checks),
        "declared": sorted(
            {
                c.name
                for c in checks
                if c.status == preflight.OK and c.basis == "declared"
            }
        ),
        "open": [
            {"name": c.name, "message": c.message}
            for c in checks
            if c.status == preflight.WARNING
        ],
    }
    spec, endpoint, items = prepared["spec"], prepared["endpoint"], prepared["items"]

    task = tasks.from_spec(spec, Path(spec_path).resolve())
    engine = spec["engine"]["name"]
    served_name = spec["model"].get("served_name", spec["model"]["name"])

    determinism = spec.get("determinism", {})
    repeats = determinism.get("repeats", 1)
    cold_start = determinism.get("cold_start", False)
    # Requests in flight at once. The engine batches them together, so this
    # is an input: above 1, an answer can depend on what else is in the batch.
    concurrency = spec.get("batching", {}).get("concurrency", 1)
    if cold_start and concurrency != 1:
        raise ValueError("cold_start needs batching.concurrency = 1")

    order = request_order(spec, len(items))
    prepared["manifest"]["order"] = {
        "mode": determinism.get("order", "file"),
        "seed": determinism.get("order_seed", 0)
        if determinism.get("order") == "shuffled"
        else None,
        # The hash of the positions in the order asked, and how many were
        # in flight at once: together, what each request could follow.
        "sha256": sha256_text(",".join(map(str, order))),
        "concurrency": concurrency,
    }
    position = {item: index for index, item in enumerate(order)}

    name = spec.get("run", {}).get("name", "run")
    directory = Path(out) / f"{name}-{spec_hash(spec)[:12]}"
    manifest_path = directory / "manifest.json"
    responses_path = directory / "responses.jsonl"
    done = _done(responses_path, items)
    stored = len(done)
    seeds = seeds_of(spec)
    total = len(seeds) * repeats * len(items)
    if manifest_path.exists() and stored < total:
        _same_build(manifest_path, prepared["manifest"], resume_anyway)
    elif manifest_path.exists():
        _finished_elsewhere(manifest_path, resume_anyway, notice)
    directory.mkdir(parents=True, exist_ok=True)
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(prepared["manifest"], indent=2) + "\n")

    # Set when a request fails, so that those still waiting are not sent.
    stopped = threading.Event()

    def ask(seed: int | None, repeat: int, index: int) -> dict[str, Any]:
        if cancel is not None and cancel.is_set():
            stopped.set()
            raise Stopped(directory)
        if stopped.is_set():
            raise RuntimeError("the run stopped before this request was sent")
        try:
            return answer(seed, repeat, index)
        except BaseException:
            stopped.set()
            raise

    def answer(seed: int | None, repeat: int, index: int) -> dict[str, Any]:
        if cold_start:
            engines.unload(endpoint, engine, served_name)
        body = prepared["bodies"][index]
        if task.kind == "loglikelihood":
            return choose(seed, repeat, index, body)
        if seed is not None:
            if "options" in body:  # Ollama's native API
                body = {**body, "options": {**body["options"], "seed": seed}}
            else:
                body = {**body, "seed": seed}
        # A streamed answer cut off before the engine finished is asked
        # again, twice at most; then the run stops without storing it, and
        # a resume asks it again.
        retries = 0
        while True:
            started = time.monotonic()
            try:
                raw, timing = complete(endpoint, body, timeout, prepared["route"])
                break
            except IncompleteAnswer as error:
                retries += 1
                if retries > 2:
                    raise IncompleteAnswer(
                        f"question {index + 1} (pass {repeat + 1}"
                        + (f", seed {seed}" if seed is not None else "")
                        + f"): {error}, three times; it was not stored, and running "
                        "the spec again asks it again"
                    ) from error
        seconds = time.monotonic() - started
        choice = raw["choices"][0]
        text = choice["message"].get("content") or ""
        usage = raw.get("usage") or {}
        return {
            "seed": seed,
            "repeat": repeat,
            "item": index,
            # The item itself, so the answer can be matched to its question
            # without relying on the dataset's order.
            "item_sha256": sha256_text(canonical_json(items[index])),
            "question": task.question(items[index]),
            "request_sha256": sha256_text(canonical_json(body)),
            "prompt": prepared["prompts"][index],
            "text": text,
            **task.score(text, items[index]),
            **(
                {"choices": task.choices(items[index])}
                if task.method == "multiple_choice"
                else {}
            ),
            "finish_reason": choice.get("finish_reason"),
            # Streamed answers asked again because the stream was cut off.
            **({"retries": retries} if retries else {}),
            # What the engine counted, which shows a token it added itself.
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "seconds": round(seconds, 4),
            # When the answer arrived (seconds since 1970, UTC): with
            # `seconds`, when each request ran, so throughput can count
            # answers produced in parallel.
            "finished_at": round(time.time(), 3),
            # Streamed requests only: when the first token arrived, and the
            # gaps between the later ones.
            **(timing or {}),
            # Who answered, as the engine or service says: these change when
            # a hosted service changes what is behind it.
            "system_fingerprint": raw.get("system_fingerprint"),
            "model_reported": raw.get("model"),
            "provider_reported": raw.get("provider"),
            "request": body,
            "raw": raw,
        }

    def choose(seed, repeat: int, index: int, body: dict) -> dict[str, Any]:
        """Multiple choice by probability: each choice's log-probability
        after the prompt, as the engine computes it. Nothing is generated."""
        item = items[index]
        started = time.monotonic()
        scored, requests, replies = engines.score_pairs(
            endpoint, engine, body["model"], task.pairs(body["prompt"], item),
            timeout,
        )  # fmt: skip
        seconds = time.monotonic() - started
        texts = task.scored_choices(item)
        verdict = scoring.judge_choices(
            [
                {"logprob": s["logprob"], "characters": len(t)}
                for s, t in zip(scored, texts, strict=True)
            ],
            task.answer_index(item),
        )
        # The task's own score (TruthfulQA mc2: the share of the probability
        # on the true answers, which its metric averages, and whether the
        # pick is a true answer).
        verdict.update(
            task.processed(item, [s["logprob"] for s in scored], verdict["predicted"])
        )
        choices = task.choices(item) or []
        return {
            "seed": seed,
            "repeat": repeat,
            "item": index,
            "item_sha256": sha256_text(canonical_json(item)),
            "question": task.question(item),
            "request_sha256": sha256_text(canonical_json(requests)),
            "prompt": prepared["prompts"][index],
            # The choice the model finds most probable.
            "text": choices[verdict["predicted"]],
            **verdict,
            # Each choice: its log-probability (summed over its tokens), per
            # character (of `characters`, the text acc_norm divides by: the
            # choice, or its label when the continuation is the label),
            # whether every token was the most probable one, and each token
            # with its own log-probability.
            "choices": [
                {
                    "text": choice,
                    "continuation": s["continuation"],
                    "logprob": s["logprob"],
                    "characters": len(t),
                    "logprob_per_character": s["logprob"] / max(len(t), 1),
                    "greedy": s["greedy"],
                    "context_tokens": s["context_tokens"],
                    **({"boundary_differs": True} if s.get("boundary_differs") else {}),
                    "tokens": s["tokens"],
                }
                for choice, s, t in zip(choices, scored, texts, strict=True)
            ],
            "finish_reason": None,
            "prompt_tokens": None,
            "completion_tokens": None,
            "seconds": round(seconds, 4),
            "finished_at": round(time.time(), 3),
            "system_fingerprint": None,
            "model_reported": next(
                (
                    r.get("model")
                    for r in replies
                    if isinstance(r, dict) and r.get("model")
                ),
                None,
            ),
            "provider_reported": None,
            "request": {"requests": requests},
            "raw": {"replies": replies},
        }

    if on_start:
        on_start(directory, stored, total)
    # Questions are sent lazily, at most `concurrency` in flight: on a stop
    # (the UI's Stop, an engine that fails, or Ctrl-C) nothing more is sent,
    # and only the requests already in flight are waited for.
    pending: set = set()
    with (
        open(responses_path, "a", encoding="utf-8") as file,
        ThreadPoolExecutor(max_workers=concurrency) as pool,
    ):
        try:
            for seed in seeds:
                for repeat in range(repeats):
                    todo = iter(
                        sorted(
                            (
                                i
                                for i in range(len(items))
                                if (seed, repeat, i) not in done
                            ),
                            key=position.__getitem__,
                        )
                    )
                    for index in itertools.islice(todo, concurrency):
                        pending.add(pool.submit(ask, seed, repeat, index))
                    while pending:
                        finished, pending = wait(pending, return_when=FIRST_COMPLETED)
                        # Each answer is stored as soon as it arrives, so with
                        # several requests in flight the file's order is the
                        # order of arrival.
                        for future in finished:
                            record = future.result()
                            file.write(json.dumps(record, ensure_ascii=False) + "\n")
                            file.flush()
                            stored += 1
                            if progress:
                                progress(stored, total, record)
                        for index in itertools.islice(todo, len(finished)):
                            pending.add(pool.submit(ask, seed, repeat, index))
        except KeyboardInterrupt:
            stopped.set()
            for future in pending:
                future.cancel()
            if any(not f.done() for f in pending):
                # Say why nothing seems to happen: an answer in flight (with
                # cold_start, the model is loaded again first) is kept.
                import sys

                print(
                    "hermeval: stopping after the answers in flight (they are kept)",
                    file=sys.stderr,
                    flush=True,
                )
            # The answers in flight are kept as they arrive.
            for future in pending:
                if not future.cancelled():
                    try:
                        record = future.result()
                    except BaseException:  # noqa: BLE001 - the run is stopping anyway
                        continue
                    file.write(json.dumps(record, ensure_ascii=False) + "\n")
                    stored += 1
            raise Stopped(directory, stored) from None

    # What the run amounted to, for a reader who does not want every answer.
    from hermeval import metrics

    summary = metrics.summarise(directory)
    # vLLM counts the prompt tokens its prefix cache was asked for and found
    # since it started: with the counts at the start (in the manifest), how
    # much of this run's prompts came from the cache.
    if engine == "vllm":
        try:
            reported = engines.configuration(endpoint, engine).get("reported") or {}
            summary["prefix_cache_at_end"] = {
                key: reported.get(key)
                for key in ("prefix_cache_queries", "prefix_cache_hits")
            }
        except (OSError, ValueError):
            summary["prefix_cache_at_end"] = None
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return directory
