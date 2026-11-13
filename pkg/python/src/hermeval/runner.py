"""The runner: send every dataset item to an engine and store what comes back.

Output, in `<out>/<run name>-<first 12 characters of the spec hash>/`:

- `manifest.json`: the spec, its hash and the observed environment
- `responses.jsonl`: one line per repeat and item, with the raw response

A run that stops part-way continues from where it stopped when started again.
"""

import json
import threading
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from hermeval import engines, manifest, scoring
from hermeval.spec import (
    canonical_json,
    load_spec,
    sha256_file,
    sha256_path,
    sha256_text,
    spec_hash,
)


def load_items(path: Path, limit: int | None) -> list[dict[str, Any]]:
    """Dataset items from a JSON Lines file: the first `limit`, in file order."""
    with open(path, encoding="utf-8") as file:
        items = [json.loads(line) for line in file if line.strip()]
    return items[:limit] if limit else items


def render_messages(prompt: dict[str, Any], question: str) -> list[dict[str, str]]:
    """The chat messages for one item. The engine applies the chat template."""
    messages = []
    if prompt.get("system"):
        messages.append({"role": "system", "content": prompt["system"]})
    content = prompt["template"].replace("{question}", question)
    messages.append({"role": "user", "content": content})
    return messages


def request_body(spec: dict[str, Any], messages: list[dict[str, str]]) -> dict:
    """The request sent to the engine: the messages and every setting.

    `context_length` is set when the engine starts, not per request, so it is
    declared in the spec but not sent.
    """
    settings = {k: v for k, v in spec["settings"].items() if k != "context_length"}
    served_name = spec["model"].get("served_name", spec["model"]["name"])
    return {"model": served_name, "messages": messages, **settings}


def complete(endpoint: str, body: dict, timeout: float) -> dict:
    request = urllib.request.Request(
        f"{endpoint}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def _done(path: Path) -> set[tuple[int, int]]:
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as file:
        records = [json.loads(line) for line in file if line.strip()]
    return {(record["repeat"], record["item"]) for record in records}


def prepare(spec_path: str | Path) -> dict[str, Any]:
    """Load the spec, check the declared hashes and build the manifest."""
    spec_path = Path(spec_path).resolve()
    spec = load_spec(spec_path)
    local = spec.get("local", {})
    for key in ("endpoint", "dataset_path"):
        if key not in local:
            raise ValueError(f"{spec_path}: [local] needs `{key}`")
    endpoint = local["endpoint"].rstrip("/")

    dataset_path = (spec_path.parent / local["dataset_path"]).resolve()
    dataset_sha256 = sha256_file(dataset_path)
    declared = spec["dataset"].get("sha256")
    if declared and declared != dataset_sha256:
        raise ValueError(
            f"{dataset_path} has sha256 {dataset_sha256}, the spec declares {declared}"
        )

    model_sha256 = None
    if local.get("model_path"):
        model_sha256 = sha256_path((spec_path.parent / local["model_path"]).resolve())
        declared = spec["model"].get("sha256")
        if declared and declared != model_sha256:
            raise ValueError(
                f"the model file has sha256 {model_sha256}, "
                f"the spec declares {declared}"
            )

    scoring_table = spec.get("scoring", {})
    question_field = scoring_table.get("question_field", "question")
    items = load_items(dataset_path, spec["dataset"].get("items"))
    bodies = [
        request_body(spec, render_messages(spec["prompt"], item[question_field]))
        for item in items
    ]
    engine = spec["engine"]["name"]
    prompts = [engines.rendered_prompt(endpoint, engine, body) for body in bodies]

    record = manifest.build(spec, spec_path, endpoint, dataset_sha256, model_sha256)
    record["prompts"] = _prompts_summary(spec, prompts)
    return {
        "spec": spec,
        "endpoint": endpoint,
        "items": items,
        "bodies": bodies,
        "prompts": prompts,
        "manifest": record,
    }


def _prompts_summary(spec: dict[str, Any], prompts: list) -> dict[str, Any]:
    """One hash for all rendered prompts, checked against the spec's.

    `[prompt] tokens_sha256` in the spec pins what the model receives: the
    template, the model's chat template and its tokenizer together.
    """
    declared = spec["prompt"].get("tokens_sha256")
    if not prompts or prompts[0] is None:
        if declared:
            raise ValueError(
                f"the spec declares prompt.tokens_sha256, but {spec['engine']['name']} "
                "cannot report the tokens it renders"
            )
        return {"items": len(prompts), "tokens_sha256": None}
    combined = sha256_text("\n".join(prompt["tokens_sha256"] for prompt in prompts))
    if declared and declared != combined:
        raise ValueError(
            f"the rendered prompts have tokens_sha256 {combined}, "
            f"the spec declares {declared}"
        )
    return {
        "items": len(prompts),
        "tokens_sha256": combined,
        "token_count": sum(prompt["token_count"] for prompt in prompts),
    }


def run(
    spec_path: str | Path,
    out: str | Path,
    timeout: float = 600.0,
    progress: Callable[[int, int, dict[str, Any]], None] | None = None,
) -> Path:
    """Run the spec and return the directory the results are in.

    `progress`, if given, is called after each stored answer with the number
    of answers stored so far, the total, and the answer's record.
    """
    prepared = prepare(spec_path)
    spec, endpoint, items = prepared["spec"], prepared["endpoint"], prepared["items"]

    scoring_table = spec.get("scoring", {})
    score = scoring.METHODS[scoring_table.get("method", "last_number")]
    answer_field = scoring_table.get("answer_field", "answer")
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

    name = spec.get("run", {}).get("name", "run")
    directory = Path(out) / f"{name}-{spec_hash(spec)[:12]}"
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(prepared["manifest"], indent=2) + "\n")

    # Set when a request fails, so that those still waiting are not sent.
    stopped = threading.Event()

    def ask(repeat: int, index: int) -> dict[str, Any]:
        if stopped.is_set():
            raise RuntimeError("the run stopped before this request was sent")
        try:
            return answer(repeat, index)
        except BaseException:
            stopped.set()
            raise

    def answer(repeat: int, index: int) -> dict[str, Any]:
        if cold_start:
            engines.unload(endpoint, engine, served_name)
        body = prepared["bodies"][index]
        raw = complete(endpoint, body, timeout)
        choice = raw["choices"][0]
        text = choice["message"].get("content") or ""
        return {
            "repeat": repeat,
            "item": index,
            "request_sha256": sha256_text(canonical_json(body)),
            "prompt": prepared["prompts"][index],
            "text": text,
            "correct": score(text, items[index][answer_field]),
            "finish_reason": choice.get("finish_reason"),
            "raw": raw,
        }

    responses_path = directory / "responses.jsonl"
    done = _done(responses_path)
    stored = len(done)
    with (
        open(responses_path, "a", encoding="utf-8") as file,
        ThreadPoolExecutor(max_workers=concurrency) as pool,
    ):
        for repeat in range(repeats):
            todo = [i for i in range(len(items)) if (repeat, i) not in done]
            # Each answer is stored as soon as it arrives, so with several
            # requests in flight the file's order is the order of arrival.
            futures = [pool.submit(ask, repeat, i) for i in todo]
            for future in as_completed(futures):
                record = future.result()
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                file.flush()
                stored += 1
                if progress:
                    progress(stored, repeats * len(items), record)
    return directory
