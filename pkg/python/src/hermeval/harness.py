# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""hermeval around lm-evaluation-harness, not instead of it.

- `hermeval harness SPEC -- lm_eval ...` checks the engine the harness will
  evaluate (the weights it loaded, how it was started, its hidden sampling
  defaults, its build, the hardware and environment) before the harness
  runs, refuses on a contradiction, then runs the harness and writes
  `hermeval-manifest.json` beside its output, with the checklist, what the
  engine reported and the hash of every file the harness wrote.
- `hermeval import-harness SAMPLES --out DIR` turns the harness's
  `--log_samples` file into a hermeval run directory, so that
  `hermeval report` compares harness runs (with each other, or with
  hermeval's) question by question, with its statistics.
- `hermeval group RUN...` combines runs of a group's tasks (MMLU's 57
  subjects, say) into one score weighted by each task's size, as the
  harness aggregates a group, with an interval.
- `hermeval fetch-dataset REPO` downloads a Hugging Face dataset split at
  a pinned revision into the JSONL file a spec pins by hash.
- `hermeval export-eee RUN --out DIR` writes a run in the Every Eval Ever
  schema (reference 11), for sharing results in a common format.
"""

import hashlib
import json
import os
import re
import shlex
import subprocess
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermeval import metrics, ports, stats
from hermeval.spec import canonical_json, sha256_file, sha256_text

# ---- importing the harness's samples


def _first(value: Any) -> Any:
    while isinstance(value, list) and value:
        value = value[0]
    return value


def _prompt(sample: dict) -> str | None:
    arguments = sample.get("arguments")
    if isinstance(arguments, dict):
        first = next(iter(arguments.values()), None)
        if isinstance(first, dict):
            return first.get("arg_0")
    if isinstance(arguments, list) and arguments:
        found = _first(arguments)
        return found if isinstance(found, str) else None
    return None


# Harness metric names, by what hermeval computes from them.
_METRIC_KIND = {
    "acc": "accuracy",
    "exact_match": "accuracy",
    "acc_norm": "acc_norm",
    "f1": "mean",
    "rouge1": "mean",
    "rougeL": "mean",
    "bleu": "mean",
}


def import_samples(
    samples_path: str | Path,
    out: str | Path,
    metric: str | None = None,
    filter_name: str | None = None,
    results_path: str | Path | None = None,
) -> Path:
    """Write the harness's samples file as a hermeval run directory under
    `out` (manifest.json, responses.jsonl, summary.json) and return it.

    Each document becomes an item, in the order of its `doc_id`, with the
    hash of the document as `item_sha256` (so it matches hermeval's answer
    to the same item), the text the model returned, and its verdict from
    `metric` (acc, exact_match or acc_norm; for f1 or ROUGE, the number
    itself as the graded score). A task with several filter pipelines
    writes one line per document per filter: `filter_name` chooses one
    (by default the first seen). `results_path`, the harness's results
    JSON, adds the harness's version and configuration to the manifest."""
    samples_path = Path(samples_path)
    rows = []
    with open(samples_path, encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError as error:
                    raise ValueError(
                        f"{samples_path}, line {number}: {error}"
                    ) from error
    if not rows:
        raise ValueError(f"{samples_path}: no samples")
    filters = list(dict.fromkeys(str(r.get("filter", "none")) for r in rows))
    chosen = filter_name or filters[0]
    if chosen not in filters:
        raise ValueError(f"no samples with filter {chosen!r}; there are {filters}")
    rows = [r for r in rows if str(r.get("filter", "none")) == chosen]
    rows.sort(key=lambda r: int(r.get("doc_id", 0)))
    names = [
        m
        for m in ("acc", "exact_match", "f1", "rouge1", "rougeL", "bleu")
        if m in rows[0]
    ]
    used = metric or (names[0] if names else None)
    if used is None or used not in rows[0]:
        raise ValueError(
            f"the samples have no metric {used!r}; name one with --metric "
            f"({', '.join(k for k in rows[0] if isinstance(rows[0][k], int | float))})"
        )
    kind = _METRIC_KIND.get(used, "mean")
    if kind == "accuracy" and any(
        float(_first(r[used])) not in (0.0, 1.0) for r in rows
    ):
        # A number per document, not a verdict: TruthfulQA mc2's acc is the
        # share of the probability on the true answers.
        kind = "mean"
    has_norm = all("acc_norm" in r for r in rows)
    multiple_choice = all(
        isinstance(r.get("filtered_resps"), list)
        and r["filtered_resps"]
        and isinstance(r["filtered_resps"][0], list)
        for r in rows
    )
    records = []
    for index, row in enumerate(rows):
        value = float(_first(row[used]))
        if multiple_choice:
            scores = [float(_first(choice)) for choice in row["filtered_resps"]]
            pick = max(range(len(scores)), key=scores.__getitem__) if scores else None
            text = str(pick)
        else:
            text = str(
                _first(row.get("filtered_resps")) or _first(row.get("resps")) or ""
            )
            pick = text
        record = {
            "item": index,
            "seed": None,
            "repeat": 0,
            "item_sha256": sha256_text(canonical_json(row.get("doc"))),
            "question": _prompt(row),
            "text": text,
            "predicted": pick,
            "expected": row.get("target"),
            "correct": value >= 0.5 if kind != "mean" else value >= 1.0,
            "harness_doc_id": row.get("doc_id"),
        }
        doc = row.get("doc")
        if (
            kind == "mean"
            and multiple_choice
            and isinstance(pick, int)
            and isinstance(doc, dict)
            and "mc2_targets" in doc
        ):
            # As hermeval judges an mc2 answer: right when the pick is a
            # true answer (hermeval.ports.truthfulqa_mc2_pick).
            record["correct"] = ports.truthfulqa_mc2_pick(doc, pick)
        if kind == "mean":
            record["graded"] = value
        if has_norm:
            record["correct_norm"] = float(_first(row["acc_norm"])) >= 0.5
        if kind == "acc_norm":
            record["correct_norm"] = value >= 0.5
        records.append(record)
    results = {}
    if results_path:
        results = json.loads(Path(results_path).read_text())
    task_name = rows[0].get("task_name") or _task_from_name(samples_path.name)
    # The metric and filter are part of the name: the same samples file
    # imported with another metric or filter is another run.
    directory = Path(out) / (
        f"harness-{_slug(task_name)}-{used}-{_slug(chosen)}-"
        f"{sha256_file(samples_path)[:12]}"
    )
    directory.mkdir(parents=True, exist_ok=True)
    metric_name = {"accuracy": "accuracy", "acc_norm": "acc_norm", "mean": "mean"}[kind]
    manifest = {
        "hermeval_version": _version(),
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": "lm-evaluation-harness",
        "imported_from": {
            "file": samples_path.name,
            "sha256": sha256_file(samples_path),
            "filter": chosen,
            "metric": used,
            "results": Path(results_path).name if results_path else None,
        },
        "task": {
            "source": "lm-evaluation-harness",
            "name": task_name,
            "method": "choice_logprob" if multiple_choice else "harness",
            "kind": "loglikelihood" if multiple_choice else "generate",
            "metric": metric_name,
        },
        "harness": {
            "version": results.get("lm_eval_version"),
            "git_hash": results.get("git_hash"),
            "config": results.get("config"),
            "task_config": (results.get("configs") or {}).get(task_name),
        },
        # Not checked by hermeval: the harness ran it.
        "level": "imported",
        "prompts": {"items": len(records)},
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2))
    with open(directory / "responses.jsonl", "w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record) + "\n")
    (directory / "summary.json").write_text(
        json.dumps(metrics.summarise(directory), indent=2, default=str)
    )
    return directory


def _task_from_name(name: str) -> str:
    found = re.match(r"samples_(.+?)_\d{4}-\d{2}-\d{2}T", name)
    return found.group(1) if found else Path(name).stem


def _version() -> str:
    from hermeval import __version__

    return __version__


# ---- running the harness with hermeval's checks around it


def output_path(command: list[str]) -> Path | None:
    """The harness's --output_path (or -o) in its command line."""
    for index, word in enumerate(command):
        if word in ("--output_path", "-o") and index + 1 < len(command):
            return Path(command[index + 1])
        if word.startswith("--output_path="):
            return Path(word.split("=", 1)[1])
    return None


def _hashes(folder: Path, since: float) -> dict[str, str]:
    found = {}
    if folder.is_dir():
        for path in sorted(folder.rglob("*")):
            if (
                path.is_file()
                and path.stat().st_mtime >= since
                and path.name != ("hermeval-manifest.json")
            ):
                found[str(path.relative_to(folder))] = sha256_file(path)
    return found


def model_args(command: list[str]) -> dict[str, str]:
    """The harness's --model_args (key=value pairs, comma-separated)."""
    for index, word in enumerate(command):
        text = None
        if word == "--model_args" and index + 1 < len(command):
            text = command[index + 1]
        elif word.startswith("--model_args="):
            text = word.split("=", 1)[1]
        if text is not None:
            found = {}
            for part in text.split(","):
                key, _, value = part.partition("=")
                if key.strip():
                    found[key.strip()] = value.strip()
            return found
    return {}


def _where(url: str) -> tuple[str, int | None]:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if host in ("localhost", "::1"):
        host = "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    return host, port


def command_problems(spec: dict[str, Any], command: list[str]) -> list[str]:
    """Where the harness command does not talk to the engine the spec
    describes: another address in `base_url`, or another model name."""
    found = model_args(command)
    problems = []
    endpoint = spec["local"]["endpoint"]
    base_url = found.get("base_url")
    if base_url is None:
        problems.append(
            "the command gives no --model_args base_url, so it is not known which "
            "engine the harness talks to"
        )
    elif _where(base_url) != _where(endpoint):
        problems.append(
            f"the harness talks to {base_url}, the spec's engine is at {endpoint}"
        )
    served = spec["model"].get("served_name", spec["model"].get("name"))
    if found.get("model") and served and found["model"] != served:
        problems.append(
            f"the harness asks for model {found['model']}, the engine serves {served}"
        )
    return problems


# What the harness gets when hermeval is offline: Hugging Face's libraries
# then read datasets and models from their caches only.
OFFLINE_ENVIRONMENT = {
    "HF_HUB_OFFLINE": "1",
    "HF_DATASETS_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
}


def run_harness(spec_path: str | Path, command: list[str], anyway: bool = False) -> int:
    """Check the engine (`preflight.engine_checks`), run the harness command
    if nothing blocks (or `anyway`), then write `hermeval-manifest.json` in
    its --output_path. Returns the command's exit status (1 when the checks
    block and `anyway` is not set)."""
    from hermeval import manifest, preflight

    import time
    import tomllib

    spec_path = Path(spec_path)
    checks = preflight.engine_checks(spec_path)
    try:
        spec = tomllib.loads(spec_path.read_text())
        mismatches = command_problems(spec, command)
    except (OSError, ValueError, KeyError):
        spec, mismatches = {}, []
    for problem in mismatches:
        checks.append(
            preflight.Check(
                "harness command",
                preflight.BLOCKED,
                problem,
                "Point the harness at the engine the spec checks (--model_args "
                "base_url=...,model=...), or correct the spec.",
            )
        )
    print(preflight.as_text(checks))
    if preflight.blocked(checks) and not anyway:
        print("\nhermeval: not running the harness: fix the items above (or --anyway)")
        return 1
    endpoint = spec["local"]["endpoint"].rstrip("/")
    before = manifest.engine_reported(endpoint)
    configuration_before = _configuration(spec)
    started = time.time()
    from hermeval import suite

    environment = dict(os.environ)
    if suite.offline():
        # Offline, the harness must not reach the Hub either: the libraries
        # it uses read these.
        environment.update(OFFLINE_ENVIRONMENT)
    status = subprocess.call(command, env=environment)
    after = manifest.engine_reported(endpoint)
    configuration_after = _configuration(spec)
    folder = output_path(command)
    record = {
        "hermeval_version": _version(),
        "hermeval_revision": manifest.hermeval_revision(),
        "started_at": datetime.fromtimestamp(started, UTC).isoformat(
            timespec="seconds"
        ),
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "command": shlex.join(command),
        "exit_status": status,
        "spec": spec,
        "checks": preflight.as_json(checks),
        "blocked": preflight.blocked(checks),
        "host": manifest.host(),
        "gpus": manifest.gpus(),
        "cuda": manifest.cuda_version(),
        "environment": manifest.environment(),
        "offline": suite.offline(),
        "harness_environment": {
            k: environment[k] for k in sorted(OFFLINE_ENVIRONMENT) if k in environment
        },
        "engine_reported": before,
        "engine_reported_after": after,
        # A change means the engine was restarted or swapped during the run.
        "engine_changed_during_run": _stable(before) != _stable(after)
        or configuration_before != configuration_after,
        "engine_configuration": configuration_before,
        "output_files": _hashes(folder, started) if folder else {},
    }
    target = folder if folder else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    (target / "hermeval-manifest.json").write_text(
        json.dumps(record, indent=2, default=str)
    )
    print(f"\nhermeval: wrote {target / 'hermeval-manifest.json'}")
    return status


def _stable(value: Any) -> Any:
    """An engine's model list (`/v1/models`) without its clock: llama.cpp
    and vLLM give each model's `created` as the current time on every call,
    which is not a change of engine. Only that list is filtered, and only
    its `created` key, so that a configuration key named like a clock is
    still compared."""
    if not isinstance(value, dict):
        return value
    models = value.get("data")
    if not isinstance(models, list):
        return value
    return {
        **value,
        "data": [
            {k: v for k, v in m.items() if k != "created"} if isinstance(m, dict) else m
            for m in models
        ],
    }


def _configuration(spec: dict[str, Any]) -> Any:
    from hermeval import engines

    try:
        found = engines.configuration(
            spec["local"]["endpoint"].rstrip("/"), spec["engine"]["name"]
        )
    except (OSError, ValueError, KeyError):
        return None
    # Counters that grow with every request are not the configuration.
    reported = dict(found.get("reported") or {})
    for key in list(reported):
        if "prefix_cache" in key or key.endswith(("_total", "_count")):
            reported.pop(key)
    return {**found, "reported": reported}


def _setup(manifest: dict[str, Any]) -> dict[str, Any]:
    """What must be the same across a group's runs: the model and its
    weights, the engine, and the settings (for imported harness runs, the
    harness's model and generation settings)."""
    spec = manifest.get("spec")
    if spec:
        return {
            "engine": {
                k: (spec.get("engine") or {}).get(k) for k in ("name", "version")
            },
            "model": {
                k: (spec.get("model") or {}).get(k)
                for k in ("name", "sha256", "weights_sha256", "quantisation")
            },
            "settings": manifest.get("settings_sent") or spec.get("settings"),
        }
    harness_config = (manifest.get("harness") or {}).get("config") or {}
    return {
        "harness_model": harness_config.get("model"),
        "harness_model_args": harness_config.get("model_args"),
        "gen_kwargs": harness_config.get("gen_kwargs"),
    }


# ---- groups of tasks


def group(
    directories: list[str | Path],
    allow_overlap: bool = False,
    metric: str | None = None,
) -> dict[str, Any]:
    """Runs of a group's tasks as one score: each task's first-pass score
    weighted by its number of questions (the harness's default for groups
    such as MMLU, `weight_by_size`), with a 95% interval from a bootstrap
    that resamples questions within each task. `metric` (acc_norm, say)
    scores every run under it; by default each run's own."""
    import numpy as np

    runs = [metrics.load(d) for d in directories]
    seen_paths = [str(Path(r["directory"]).resolve()) for r in runs]
    if len(set(seen_paths)) != len(seen_paths):
        raise ValueError("the same run is given twice")
    setups = {run["name"]: _setup(run["manifest"]) for run in runs}
    distinct = {json.dumps(v, sort_keys=True, default=str) for v in setups.values()}
    if len(distinct) > 1:
        raise ValueError(
            "the runs differ in model, weights, engine or settings, so they are not "
            "one group's tasks on one setup: "
            + "; ".join(f"{name}: {setup}" for name, setup in setups.items())
        )
    tasks_seen = [
        (r["manifest"].get("task") or {}).get("name")
        or ((r["manifest"].get("spec") or {}).get("dataset") or {}).get("name")
        for r in runs
    ]
    named = [t for t in tasks_seen if t]
    if len(set(named)) != len(named):
        raise ValueError(f"a task appears twice: {tasks_seen}")
    # Tasks are told apart by their questions, not only their names.
    seen: dict[str, str] = {}
    for run in runs:
        for record in run["passes"][0]["records"]:
            key = record.get("item_sha256")
            if key is None:
                continue
            if key in seen and seen[key] != run["name"] and not allow_overlap:
                raise ValueError(
                    f"{run['name']} and {seen[key]} share questions (the same "
                    "item, by its hash); a group pools distinct tasks. Use "
                    "--allow-overlap if that is intended"
                )
            seen.setdefault(key, run["name"])
    values = []
    rows = []
    wanted = metric
    for run in runs:
        metric = wanted or metrics.metric_of(run)
        if metric == "corpus_bleu":
            raise ValueError(f"{run['name']}: corpus BLEU cannot be pooled by size")
        records = run["passes"][0]["records"]
        item_values = metrics._item_values(records, metric)
        values.append(np.asarray(item_values, dtype=float))
        rows.append(
            {
                "name": run["name"],
                "metric": metric,
                "items": len(records),
                "score": float(np.mean(item_values)),
            }  # fmt: skip
        )
    metrics_used = {r["metric"] for r in rows}
    if len(metrics_used) > 1:
        raise ValueError(f"the runs use different metrics: {sorted(metrics_used)}")
    total = sum(len(v) for v in values)
    score = sum(v.sum() for v in values) / total
    metric = next(iter(metrics_used))
    if metric in ("accuracy", "acc_norm"):
        # Weighted by size, the group's score is the share right over all
        # its questions: Wilson's interval, which does not collapse at 0% or
        # 100%.
        low, high = stats.wilson(float(sum(v.sum() for v in values)), total)
    else:
        rng = np.random.default_rng(0)
        draws = []
        for _ in range(2000):
            draws.append(
                sum(v[rng.integers(0, len(v), len(v))].sum() for v in values) / total
            )
        low, high = np.quantile(draws, [0.025, 0.975])
    levels = [metrics.measure(run).get("level") for run in runs]
    order = {"declared": 0, "verified": 1, "hermetic": 2, "reproduced": 3}
    macro = sum(r["score"] for r in rows) / len(rows)
    return {
        "tasks": rows,
        "items": total,
        "metric": metric,
        "score": float(score),
        "interval_low": float(low),
        "interval_high": float(high),
        # The lowest level among the runs: the group is no better than its
        # weakest task.
        "level": min(levels, key=lambda level: order.get(level, -1)),
        # The plain mean of the task scores, which some papers report.
        "macro_average": macro,
    }


# ---- Hugging Face datasets at a pinned revision

_HUB = "https://huggingface.co"


def _tree(url: str) -> list[dict]:
    """Every entry of a Hub tree listing, following its pages (the `Link`
    header's `rel="next"`)."""
    from hermeval import suite

    suite.refuse_network("listing a Hugging Face repository")
    entries: list[dict] = []
    while url:
        request = urllib.request.Request(url, headers={"User-Agent": "hermeval"})
        with urllib.request.urlopen(request, timeout=120) as response:
            entries += json.loads(response.read())
            link = response.headers.get("Link") or ""
        found = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = found.group(1) if found else ""
    return entries


def _get(url: str) -> bytes:
    from hermeval import suite

    suite.refuse_network(f"downloading {url}")
    return _fetch(url)


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hermeval"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def fetch_dataset_files(
    repository: str,
    revision: str,
    split: str,
    config: str | None = None,
) -> list[dict[str, Any]]:
    """The files of a split of a Hugging Face dataset at `revision` (a
    commit), as the Hub lists them (path, size, and `lfs.oid`, its sha256):
    `<config>/<split>-*.parquet`, `.jsonl`, `.json`, or a folder per config.
    The split's name is matched exactly, and `config` is required when
    several configurations have the split."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError(
            "--revision must be a commit (40 hexadecimal characters), not a branch "
            "or tag, which can move"
        )
    listing = _tree(
        f"{_HUB}/api/datasets/{urllib.parse.quote(repository, safe='/')}"
        f"/tree/{revision}?recursive=true"
    )
    paths = [entry["path"] for entry in listing if entry.get("type") == "file"]

    def split_of(path: str) -> str | None:
        """The split a file holds, by its name: `test.jsonl`,
        `test-00000-of-00001.parquet`, or `test/...` (exactly, so `train`
        is not `train_sft`)."""
        parts = path.split("/")
        found = re.match(r"(.+?)(?:-\d{5}-of-\d{5})?\.(parquet|jsonl|json)$", parts[-1])
        if found and found.group(1) == split:
            return split
        if split in parts[:-1] and parts[-1].endswith((".parquet", ".jsonl", ".json")):
            return split
        return None

    def config_of(path: str) -> str:
        return "/".join(p for p in path.split("/")[:-1] if p not in ("data", split))

    candidates = [p for p in paths if split_of(p)]
    configs = sorted({config_of(p) for p in candidates})
    if config is None and len(configs) > 1:
        raise ValueError(
            f"the {split} split exists in several configurations "
            f"({', '.join(c or '(top level)' for c in configs)}); choose one with "
            "--config"
        )
    chosen = sorted(
        p
        for p in candidates
        if config is None or config_of(p) == config or config in p.split("/")[:-1]
    )
    if not chosen:
        raise ValueError(
            f"no {split} files for {repository}"
            + (f" ({config})" if config else "")
            + f" at {revision[:12]}; files: {', '.join(paths[:20])}"
        )
    by_path = {e["path"]: e for e in listing if e.get("type") == "file"}
    return [by_path[p] for p in chosen]


def dataset_info(repository: str, revision: str) -> dict[str, Any]:
    """What the Hub says about a dataset at a commit: its licence (from its
    card) and whether it is gated (hermeval downloads without a token, so a
    gated dataset cannot be downloaded this way)."""
    from hermeval import suite

    suite.refuse_network(f"reading {repository}'s card")
    found = json.loads(
        _get(
            f"{_HUB}/api/datasets/{urllib.parse.quote(repository, safe='/')}"
            f"/revision/{revision}"
        )
    )
    licence = (found.get("cardData") or {}).get("license")
    if isinstance(licence, list):
        licence = ", ".join(str(item) for item in licence)
    return {"licence": licence or None, "gated": bool(found.get("gated"))}


def fetch_dataset(
    repository: str,
    revision: str,
    split: str,
    out: str | Path,
    config: str | None = None,
) -> dict[str, Any]:
    """Download a split of a Hugging Face dataset at `revision` (a commit)
    into a JSONL file (Parquet converted here, so that nothing needs pyarrow
    later), and return what a spec pins about it: the file's hash, its
    content hash and where it came from."""
    from hermeval import datasets as dataset_files

    entries = fetch_dataset_files(repository, revision, split, config)
    chosen = [e["path"] for e in entries]
    rows: list[dict] = []
    for path in chosen:
        data = _get(f"{_HUB}/datasets/{repository}/resolve/{revision}/{path}")
        if path.endswith(".parquet"):
            rows += _parquet_rows(data)
        elif path.endswith(".jsonl"):
            rows += [
                json.loads(line) for line in data.decode().split("\n") if line.strip()
            ]
        else:
            loaded = json.loads(data)
            rows += loaded if isinstance(loaded, list) else loaded.get("data", [])
    out = Path(out)
    with open(out, "w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    return {
        "repository": repository,
        "revision": revision,
        "config": config,
        "split": split,
        "files": chosen,
        "rows": len(rows),
        "sha256": sha256_file(out),
        "content_sha256": dataset_files.content_sha256(rows),
    }


# The pyarrow uv installs when hermeval's environment has none, the same as
# `hermeval[hub]` pins: 26.0.1 (23.0.1 fixed a use-after-free in reading Arrow
# IPC files; hermeval reads Parquet only). nixpkgs' Linux shells have 24.0.0
# until nixpkgs moves.
PYARROW = "pyarrow==26.0.1"


def _parquet_rows(data: bytes) -> list[dict]:
    """The rows of a Parquet file: with pyarrow when installed, else with
    pyarrow's own wheel through uv (which hermeval's Nix shell has; on
    macOS, nixpkgs' pyarrow is built from source and is only in the `hub`
    shell)."""
    try:
        import io

        import pyarrow.parquet as parquet
    except ImportError:
        pass
    else:
        try:
            return parquet.read_table(io.BytesIO(data)).to_pylist()
        except (OSError, ValueError) as error:
            raise ValueError(f"not readable Parquet: {error}") from error
    import shutil
    import tempfile

    from hermeval import suite
    from hermeval.datasets import NeedsPyarrow

    # Offline, uv may still read pyarrow from its own cache (`uv run --offline`).
    offline = suite.offline()
    uv = shutil.which("uv")
    if uv is None:
        reason = "pyarrow is not installed and uv is not on the PATH" + (
            " (and hermeval is offline)" if offline else ""
        )
        raise NeedsPyarrow(
            f"the split is stored as Parquet, which needs pyarrow ({reason}): "
            'pip install "hermeval[hub]", or run in hermeval\'s shell, which has uv',
            reason,
        )
    reader = (
        "import json, sys\n"
        "import pyarrow.parquet as pq\n"
        "for row in pq.read_table(sys.argv[1]).to_pylist():\n"
        "    print(json.dumps(row, ensure_ascii=False, default=str))\n"
    )
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "split.parquet"
        source.write_bytes(data)
        script = Path(folder) / "read.py"
        script.write_text(reader)
        done = subprocess.run(
            [
                uv,
                "run",
                "--no-project",
                "--quiet",
                *(["--offline"] if offline else []),
                "--with",
                PYARROW,
                "python",
                "-I",
                str(script),
                str(source),
            ],  # fmt: skip
            capture_output=True,
            text=True,
        )
    if done.returncode != 0:
        detail = done.stderr.strip()[-500:]
        if "Traceback" in done.stderr:
            # pyarrow was had and ran: the file itself is not readable. Its
            # error is the traceback's last line; the temporary copy's path
            # means nothing to the reader.
            last = done.stderr.strip().splitlines()[-1]
            raise ValueError(
                "not readable Parquet: " + last.replace(str(source), "the file")
            )
        reason = (
            "offline, and uv has no pyarrow in its cache"
            if offline
            else "uv could not install pyarrow"
        )
        raise NeedsPyarrow(f"{reason}: {detail}", reason)
    return [json.loads(line) for line in done.stdout.split("\n") if line.strip()]


# ---- Every Eval Ever

EEE_SCHEMA = "0.3.0"


def export_eee(
    directory: str | Path,
    out: str | Path,
    developer: str | None = None,
    model_id: str | None = None,
) -> Path:
    """Write a hermeval run as an Every Eval Ever aggregate record and its
    instance-level samples (schema 0.3.0), under
    `out/data/<benchmark>/<developer>/<model>/<uuid>.json`. What hermeval
    knows and the schema has no field for (the level, the hashes, the
    engine's configuration) goes into `additional_details`."""
    run = metrics.load(directory)
    measured = metrics.measure(run)
    manifest = run["manifest"]
    spec = manifest.get("spec") or {}
    model = spec.get("model") or {}
    engine = spec.get("engine") or {}
    dataset = spec.get("dataset") or {}
    task = manifest.get("task") or {}
    imported = manifest.get("source") == "lm-evaluation-harness"
    harness_run = manifest.get("harness") or {}
    harness_args = _harness_model_args(
        (harness_run.get("config") or {}).get("model_args")
    )
    # The Hugging Face repository id when given; the served name otherwise,
    # which may not be one; for an imported harness run, the model in its
    # configuration.
    model_name = (
        model.get("name") or harness_args.get("pretrained") or harness_args.get("model")
    )
    model_id = model_id or model_name or "unknown"
    developer = developer or (model_id.split("/")[0] if "/" in model_id else "unknown")
    benchmark = _slug(task.get("name") or dataset.get("name") or "evaluation")
    model_slug = _slug(model_id.split("/")[-1])
    run_id = str(
        uuid.UUID(hashlib.sha256(run["directory"].encode()).hexdigest()[:32], version=4)
    )
    folder = Path(out) / "data" / benchmark / _slug(developer) / model_slug
    folder.mkdir(parents=True, exist_ok=True)
    timestamp = str(int(datetime.now(UTC).timestamp()))
    evaluation_id = f"{benchmark}/{model_id}/{timestamp}"
    samples_relative = (
        f"data/{benchmark}/{_slug(developer)}/{model_slug}/{run_id}_samples.jsonl"
    )
    records = run["passes"][0]["records"]
    metric = measured.get("metric", "accuracy")
    # A score the harness calls acc but that is a mean of values per answer
    # (TruthfulQA mc2: hermeval's reviewed port of its process_results, or
    # its samples imported) goes out under the harness's name, as the
    # schema's own lm-eval converter writes it, so the two join.
    harness_acc = metric == "mean" and (
        task.get("scored_by") == "utils.process_results_mc2"
        or (manifest.get("imported_from") or {}).get("metric") == "acc"
    )
    result_id = f"{benchmark}.{'acc' if harness_acc else metric}"
    lines = []
    for record in records:
        value = (
            float(record.get("graded", 0.0))
            if metric == "mean"
            else float(
                bool(record.get("correct_norm" if metric == "acc_norm" else "correct"))
            )
        )
        lines.append(
            json.dumps(
                {
                    "schema_version": EEE_SCHEMA,
                    "evaluation_id": evaluation_id,
                    "model_id": model_id,
                    "evaluation_name": benchmark,
                    "evaluation_result_id": result_id,
                    "sample_id": str(record["item"]),
                    "sample_hash": record.get("item_sha256"),
                    "interaction_type": "single_turn",
                    "input": {
                        "raw": str(record.get("question") or ""),
                        "reference": []
                        if record.get("expected") is None
                        else [str(record.get("expected"))],
                    },
                    "output": {"raw": [str(record.get("text", ""))]},
                    "answer_attribution": [
                        {
                            "turn_idx": 0,
                            "source": "output.raw",
                            "extracted_value": ""
                            if record.get("predicted") is None
                            else str(record.get("predicted")),
                            "extraction_method": str(task.get("method") or "unknown"),
                            "is_terminal": True,
                        }
                    ],
                    "evaluation": {
                        "score": value,
                        "is_correct": bool(record.get("correct")),
                    },
                }
            )
        )
    samples_path = folder / f"{run_id}_samples.jsonl"
    samples_path.write_text("\n".join(lines) + "\n")
    details = {
        "hermeval_level": str(measured.get("level")),
        "hermeval_version": str(manifest.get("hermeval_version")),
        "hermeval_revision": str(manifest.get("hermeval_revision")),
        "spec_hash": str(manifest.get("spec_hash")),
        "dataset_sha256": str((manifest.get("dataset") or {}).get("sha256_observed")),
        "settings_sent": json.dumps(manifest.get("settings_sent") or {}),
        "hardware": json.dumps(
            manifest.get("gpus") or (manifest.get("host") or {}).get("cpu")
        ),
    }
    aggregate = {
        "schema_version": EEE_SCHEMA,
        "evaluation_id": evaluation_id,
        "evaluation_timestamp": str(
            int(datetime.fromisoformat(manifest["started_at"]).timestamp())
            if manifest.get("started_at")
            else timestamp
        ),
        "retrieved_timestamp": timestamp,
        "source_metadata": {
            "source_name": "hermeval",
            "source_type": "evaluation_run",
            "source_organization_name": developer
            if developer != "unknown"
            else "unknown",
            "evaluator_relationship": "third_party",
            "additional_details": details,
        },
        # An imported run was evaluated by lm-evaluation-harness.
        "eval_library": {
            "name": "lm_eval" if imported else "hermeval",
            # An imported run without the harness's results file does not
            # say which lm_eval ran it.
            "version": str(
                (harness_run.get("version") or "unknown")
                if imported
                else (manifest.get("hermeval_version") or "unknown")
            ),
        },
        "model_info": {
            "name": str(model_name or "unknown"),
            "id": model_id,
            **(
                {
                    "inference_engine": {
                        "name": str(engine["name"]),
                        **(
                            {"version": str(engine["version"])}
                            if engine.get("version")
                            else {}
                        ),
                    }
                }
                if engine.get("name")
                else {}
            ),
            "additional_details": {
                "deployment_type": "externally_managed"
                if engine.get("name") == "hosted"
                else ("unknown" if imported else "self_deployed"),
                "model_availability": "closed_weights"
                if engine.get("name") == "hosted"
                else ("unknown" if imported else "open_weights"),
                "quantisation": str(model.get("quantisation")),
                "weights_sha256": str(
                    model.get("weights_sha256") or model.get("sha256")
                ),
            },
        },
        "evaluation_results": [
            {
                "evaluation_result_id": result_id,
                "evaluation_name": benchmark,
                "source_data": {
                    "dataset_name": str(dataset.get("name") or benchmark),
                    "source_type": "other",
                    "additional_details": {
                        "sha256": details["dataset_sha256"],
                        # The rows' hash: what makes the number comparable,
                        # whatever file the rows were read from.
                        "content_sha256": (manifest.get("dataset") or {}).get(
                            "content_sha256_observed"
                        ),
                        "split": str(dataset.get("split")),
                        "licence": str(dataset.get("licence")),
                    },
                },
                "metric_config": {
                    "metric_id": metric,
                    "metric_name": metric,
                    **(
                        {
                            "metric_id": "accuracy",
                            "metric_name": "acc",
                            "metric_kind": "accuracy",
                            "score_type": "continuous",
                            "evaluation_description": (
                                "lm-evaluation-harness's acc for this task: each "
                                "answer's share of the probability on the true "
                                "answers, averaged (hermeval's graded mean)"
                            ),
                        }
                        if harness_acc
                        else {}
                    ),
                    "metric_unit": "proportion",
                    "lower_is_better": False,
                    "min_score": 0,
                    "max_score": 1,
                },
                "score_details": {
                    "score": measured["score"],
                    "uncertainty": {
                        "confidence_interval": {
                            "lower": measured["interval_low"],
                            "upper": measured["interval_high"],
                            "confidence_level": 0.95,
                            "method": "wilson"
                            if metric in ("accuracy", "acc_norm")
                            else "bootstrap",
                        },
                        "num_samples": measured["items"],
                    },
                },
                "generation_config": {
                    "generation_args": {
                        k: v
                        for k, v in {
                            "temperature": (spec.get("settings") or {}).get(
                                "temperature"
                            ),
                            "top_p": (manifest.get("settings_sent") or {}).get("top_p"),
                            "top_k": (manifest.get("settings_sent") or {}).get("top_k"),
                            "max_tokens": (spec.get("settings") or {}).get(
                                "max_tokens"
                            ),
                            "prompt_template": (spec.get("prompt") or {}).get(
                                "template"
                            ),
                        }.items()
                        if v is not None
                    }
                },
            }
        ],
        "detailed_evaluation_results": {
            "format": "jsonl",
            "file_path": samples_relative,
            "hash_algorithm": "sha256",
            "checksum": sha256_file(samples_path),
            "total_rows": len(lines),
        },
    }
    if metric == "accuracy" and records and all("correct_norm" in r for r in records):
        # A multiple-choice task scored by probability also has acc_norm
        # (each choice's probability per character), which leaderboards
        # quote for ARC: a second result, from the same answers.
        import copy

        right = sum(bool(r["correct_norm"]) for r in records)
        low, high = stats.wilson(float(right), len(records))
        norm = copy.deepcopy(aggregate["evaluation_results"][0])
        norm["evaluation_result_id"] = f"{benchmark}.acc_norm"
        norm["metric_config"]["metric_id"] = "acc_norm"
        norm["metric_config"]["metric_name"] = "acc_norm"
        norm["score_details"]["score"] = right / len(records)
        interval = norm["score_details"]["uncertainty"]["confidence_interval"]
        interval.update({"lower": low, "upper": high, "method": "wilson"})
        aggregate["evaluation_results"].append(norm)
    path = folder / f"{run_id}.json"
    path.write_text(json.dumps(_known(aggregate), indent=2))
    return path


def _known(value: Any) -> Any:
    """The record without the values hermeval does not know: a key whose
    value is None (or was written as "None") is left out, rather than
    written as a model or engine called "None"."""
    if isinstance(value, dict):
        return {
            key: _known(item)
            for key, item in value.items()
            if item is not None and item != "None"
        }
    if isinstance(value, list):
        return [_known(item) for item in value]
    return value


def _harness_model_args(text: Any) -> dict[str, str]:
    """The harness's model_args as recorded in its results (text or a
    mapping)."""
    if isinstance(text, dict):
        return {str(k): str(v) for k, v in text.items()}
    if not isinstance(text, str):
        return {}
    found = {}
    for part in text.split(","):
        key, _, value = part.partition("=")
        if key.strip():
            found[key.strip()] = value.strip()
    return found


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", str(text)).strip("-") or "unknown"


__all__ = [
    "export_eee",
    "fetch_dataset",
    "group",
    "import_samples",
    "output_path",
    "run_harness",
]
