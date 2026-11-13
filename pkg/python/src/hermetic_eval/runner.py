"""The runner: send every dataset item to an engine and store what comes back.

Output, in `<out>/<run name>-<first 12 characters of the spec hash>/`:

- `manifest.json`: the spec, its hash and the observed environment
- `responses.jsonl`: one line per repeat and item, with the raw response

A run that stops part-way continues from where it stopped when started again.
"""

import json
import urllib.request
from pathlib import Path
from typing import Any

from hermetic_eval import manifest, scoring
from hermetic_eval.spec import (
    canonical_json,
    load_spec,
    sha256_file,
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
        model_sha256 = sha256_file((spec_path.parent / local["model_path"]).resolve())
        declared = spec["model"].get("sha256")
        if declared and declared != model_sha256:
            raise ValueError(
                f"the model file has sha256 {model_sha256}, "
                f"the spec declares {declared}"
            )

    record = manifest.build(spec, spec_path, endpoint, dataset_sha256, model_sha256)
    return {
        "spec": spec,
        "endpoint": endpoint,
        "dataset_path": dataset_path,
        "manifest": record,
    }


def run(spec_path: str | Path, out: str | Path, timeout: float = 600.0) -> Path:
    """Run the spec and return the directory the results are in."""
    prepared = prepare(spec_path)
    spec, endpoint = prepared["spec"], prepared["endpoint"]
    dataset_path = prepared["dataset_path"]

    scoring_table = spec.get("scoring", {})
    score = scoring.METHODS[scoring_table.get("method", "last_number")]
    question_field = scoring_table.get("question_field", "question")
    answer_field = scoring_table.get("answer_field", "answer")

    name = spec.get("run", {}).get("name", "run")
    directory = Path(out) / f"{name}-{spec_hash(spec)[:12]}"
    directory.mkdir(parents=True, exist_ok=True)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        manifest_path.write_text(json.dumps(prepared["manifest"], indent=2) + "\n")

    items = load_items(dataset_path, spec["dataset"].get("items"))
    repeats = spec.get("determinism", {}).get("repeats", 1)
    responses_path = directory / "responses.jsonl"
    done = _done(responses_path)

    with open(responses_path, "a", encoding="utf-8") as file:
        for repeat in range(repeats):
            for index, item in enumerate(items):
                if (repeat, index) in done:
                    continue
                messages = render_messages(spec["prompt"], item[question_field])
                body = request_body(spec, messages)
                raw = complete(endpoint, body, timeout)
                choice = raw["choices"][0]
                text = choice["message"].get("content") or ""
                record = {
                    "repeat": repeat,
                    "item": index,
                    "request_sha256": sha256_text(canonical_json(body)),
                    "text": text,
                    "correct": score(text, item[answer_field]),
                    "finish_reason": choice.get("finish_reason"),
                    "raw": raw,
                }
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
                file.flush()
    return directory
