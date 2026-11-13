"""The checklist: is this spec ready to run, and if not, what to do.

`preflight` never raises for a problem the user can fix. It returns one
`Check` per thing looked at, each with a status and, when something is
wrong, the step that fixes it. The command line and the UI both show this
list.
"""

import json
import os
import tomllib
import urllib.error
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from hermeval import engines, manifest
from hermeval.spec import REQUIRED_TABLES, sha256_file, sha256_text

OK, WARNING, BLOCKED = "ok", "warning", "blocked"

# How each engine is started, shown when it cannot be reached.
START = {
    "llama.cpp": "llama-server -m <model.gguf> --port <port> -c 4096 -np 1",
    "ollama": "ollama serve",
    "vllm": "vllm serve <model directory> --port <port>",
    "sglang": "python -m sglang.launch_server --model-path <model directory>",
}


@dataclass
class Check:
    name: str
    status: str  # "ok", "warning" or "blocked"
    message: str
    fix: str = ""
    # Values that carry out the fix: (table, key, value) to set in the spec.
    apply: list[tuple[str, str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def blocked(checks: list[Check]) -> bool:
    """True when at least one check stops the run."""
    return any(check.status == BLOCKED for check in checks)


def hermetic(checks: list[Check]) -> bool:
    """True when nothing is blocked and both content hashes were verified."""
    verified = {check.name for check in checks if check.status == OK}
    return not blocked(checks) and {"dataset", "weights"} <= verified


def preflight(spec_path: str | Path) -> list[Check]:
    """Every check for the spec at `spec_path`, in the order a user fixes them."""
    spec_path = Path(spec_path).resolve()
    checks: list[Check] = []
    add = lambda *arguments: checks.append(Check(*arguments))  # noqa: E731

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
    add("spec", OK, "has every required table")

    _dataset(spec, spec_path, add)
    reachable = _engine(spec, add)
    if reachable:
        _weights(spec, add)
        _prompts(spec, spec_path, add)
    _repeatability(spec, add)
    _environment(add)
    return checks


def _dataset(spec, spec_path, add) -> None:
    path = (spec_path.parent / spec["local"]["dataset_path"]).resolve()
    if not path.is_file():
        add("dataset", BLOCKED, f"{path} does not exist", "Correct local.dataset_path.")
        return
    observed = sha256_file(path)
    declared = spec["dataset"].get("sha256")
    if not declared:
        add(
            "dataset",
            WARNING,
            "the dataset is not pinned",
            f'Add to [dataset]: sha256 = "{observed}"',
            [("dataset", "sha256", observed)],
        )
    elif declared != observed:
        add(
            "dataset",
            BLOCKED,
            f"the file's hash is {observed}, the spec declares {declared}",
            "Use the declared file, or update dataset.sha256 if this file is intended.",
        )
    else:
        add("dataset", OK, "the file matches the declared hash")

    scoring = spec.get("scoring", {})
    fields = [
        scoring.get(k, d)
        for k, d in (("question_field", "question"), ("answer_field", "answer"))
    ]
    try:
        with open(path, encoding="utf-8") as file:
            first = json.loads(next(line for line in file if line.strip()))
    except (StopIteration, ValueError):
        add("dataset format", BLOCKED, "not JSON Lines", "One JSON object per line.")
        return
    absent = [field for field in fields if field not in first]
    if absent:
        add(
            "dataset format",
            BLOCKED,
            f"the first item has no field: {', '.join(absent)}",
            "Rename the fields, or set question_field and answer_field in [scoring].",
        )
    else:
        add("dataset format", OK, f"items have the fields {' and '.join(fields)}")


def _engine(spec, add) -> bool:
    name = spec["engine"]["name"]
    endpoint = spec["local"]["endpoint"].rstrip("/")
    try:
        listing = engines.call(f"{endpoint}/models", timeout=10)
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
    if observed is None:
        why = served.get("error") or f"{name} cannot say which weights it loaded"
        fix = (
            "Start the server from the directory hermeval runs in, or give it "
            "an absolute path to the model."
            if "not found" in why
            else "Load the model from a local file or directory."
        )
        add("weights", WARNING, f"not verified: {why}", fix)
    elif not declared:
        add(
            "weights",
            WARNING,
            "the weights are not pinned",
            f'Add to [model]: {field} = "{observed}"',
            [("model", field, observed)],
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


def _prompts(spec, spec_path, add) -> None:
    # Imported here: runner imports this module's siblings at load time.
    from hermeval import runner

    name = spec["engine"]["name"]
    endpoint = spec["local"]["endpoint"].rstrip("/")
    declared = spec["prompt"].get("tokens_sha256")
    dataset = (spec_path.parent / spec["local"]["dataset_path"]).resolve()
    question = spec.get("scoring", {}).get("question_field", "question")
    try:
        items = runner.load_items(dataset, spec["dataset"].get("items"))
        rendered = [
            engines.rendered_prompt(
                endpoint,
                name,
                runner.request_body(
                    spec, runner.render_messages(spec["prompt"], item[question])
                ),
            )
            for item in items
        ]
    except (OSError, ValueError, KeyError) as error:
        add("prompt", WARNING, f"could not render the prompts: {error}")
        return
    if not rendered or rendered[0] is None:
        status = BLOCKED if declared else WARNING
        add(
            "prompt",
            status,
            f"{name} cannot report the tokens it renders",
            "Remove prompt.tokens_sha256." if declared else "",
        )
        return
    observed = sha256_text("\n".join(prompt["tokens_sha256"] for prompt in rendered))
    tokens = sum(prompt["token_count"] for prompt in rendered)
    if not declared:
        add(
            "prompt",
            WARNING,
            f"{len(rendered)} prompts render to {tokens} tokens; not pinned",
            f'Add to [prompt]: tokens_sha256 = "{observed}"',
            [("prompt", "tokens_sha256", observed)],
        )
    elif declared != observed:
        add(
            "prompt",
            BLOCKED,
            f"the rendered prompts hash to {observed}, the spec declares {declared}",
            "The template, the model's chat template or its tokenizer changed.",
        )
    else:
        add("prompt", OK, f"{len(rendered)} prompts render to the declared tokens")


def _repeatability(spec, add) -> None:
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
    if settings.get("temperature", 1.0) != 0:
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
    if name == "vllm" and concurrency > 1 and "VLLM_BATCH_INVARIANT=1" not in flags:
        problems.append(
            (
                "vLLM batches requests without its batch-invariant mode",
                "Start vLLM with VLLM_BATCH_INVARIANT=1 and record it in engine.flags.",
            )
        )
    if (
        name == "sglang"
        and concurrency > 1
        and "--enable-deterministic-inference" not in flags
    ):
        problems.append(
            (
                "SGLang batches requests without its deterministic mode",
                "Start SGLang with --enable-deterministic-inference and record it in engine.flags.",
            )
        )
    if not problems:
        add("repeatability", OK, "the settings ask for repeatable answers")
    for message, fix, *apply in problems:
        add("repeatability", WARNING, message, fix, *apply)


def _environment(add) -> None:
    revision = os.environ.get("HERMEVAL_NIX_REVISION")
    if not revision:
        add(
            "environment",
            WARNING,
            "not in hermeval's Nix shell: the environment is not pinned",
            "Run inside: nix develop github:bharatsikka/hermeval",
        )
    elif revision.endswith("-dirty") or revision == "unknown":
        add(
            "environment",
            WARNING,
            "the Nix shell is from uncommitted changes",
            "Commit the changes, or use a released commit.",
        )
    else:
        add("environment", OK, f"pinned by commit {revision[:12]}")


def as_text(checks: list[Check]) -> str:
    """The checklist as lines for a terminal."""
    marks = {OK: "ok     ", WARNING: "warning", BLOCKED: "BLOCKED"}
    lines = []
    for check in checks:
        lines.append(f"{marks[check.status]}  {check.name}: {check.message}")
        if check.fix:
            lines.append(f"         -> {check.fix}")
    lines.append("")
    lines.append(f"hermetic: {'yes' if hermetic(checks) else 'no'}")
    return "\n".join(lines)


def as_json(checks: list[Check]) -> dict[str, Any]:
    return {
        "hermetic": hermetic(checks),
        "blocked": blocked(checks),
        "checks": [check.as_dict() for check in checks],
    }
