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
import re
import shlex
import subprocess
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermeval import metrics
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
        if kind == "mean":
            record["graded"] = value
        if has_norm:
            record["correct_norm"] = float(_first(row["acc_norm"])) >= 0.5
        records.append(record)
    results = {}
    if results_path:
        results = json.loads(Path(results_path).read_text())
    task_name = rows[0].get("task_name") or _task_from_name(samples_path.name)
    directory = Path(out) / f"harness-{task_name}-{sha256_file(samples_path)[:12]}"
    directory.mkdir(parents=True, exist_ok=True)
    metric_name = {"accuracy": "accuracy", "acc_norm": "accuracy", "mean": "mean"}[kind]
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


def run_harness(spec_path: str | Path, command: list[str], anyway: bool = False) -> int:
    """Check the engine (`preflight.engine_checks`), run the harness command
    if nothing blocks (or `anyway`), then write `hermeval-manifest.json` in
    its --output_path. Returns the command's exit status (1 when the checks
    block and `anyway` is not set)."""
    from hermeval import manifest, preflight

    spec_path = Path(spec_path)
    checks = preflight.engine_checks(spec_path)
    print(preflight.as_text(checks))
    if preflight.blocked(checks) and not anyway:
        print("\nhermeval: not running the harness: fix the items above (or --anyway)")
        return 1
    import time
    import tomllib

    spec = tomllib.loads(spec_path.read_text())
    endpoint = spec["local"]["endpoint"].rstrip("/")
    started = time.time()
    status = subprocess.call(command)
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
        "engine_reported": manifest.engine_reported(endpoint),
        "output_files": _hashes(folder, started) if folder else {},
    }
    target = folder if folder else Path(".")
    target.mkdir(parents=True, exist_ok=True)
    (target / "hermeval-manifest.json").write_text(
        json.dumps(record, indent=2, default=str)
    )
    print(f"\nhermeval: wrote {target / 'hermeval-manifest.json'}")
    return status


# ---- groups of tasks


def group(directories: list[str | Path]) -> dict[str, Any]:
    """Runs of a group's tasks as one score: each task's first-pass score
    weighted by its number of questions (the harness's default for groups
    such as MMLU, `weight_by_size`), with a 95% interval from a bootstrap
    that resamples questions within each task."""
    import numpy as np

    runs = [metrics.load(d) for d in directories]
    values = []
    rows = []
    for run in runs:
        metric = metrics.metric_of(run)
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
    rng = np.random.default_rng(0)
    draws = []
    for _ in range(2000):
        draws.append(
            sum(v[rng.integers(0, len(v), len(v))].sum() for v in values) / total
        )
    low, high = np.quantile(draws, [0.025, 0.975])
    macro = sum(r["score"] for r in rows) / len(rows)
    return {
        "tasks": rows,
        "items": total,
        "metric": metrics_used.pop(),
        "score": float(score),
        "interval_low": float(low),
        "interval_high": float(high),
        # The plain mean of the task scores, which some papers report.
        "macro_average": macro,
    }


# ---- Hugging Face datasets at a pinned revision

_HUB = "https://huggingface.co"


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hermeval"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def fetch_dataset(
    repository: str,
    revision: str,
    split: str,
    out: str | Path,
    config: str | None = None,
) -> dict[str, Any]:
    """Download a split of a Hugging Face dataset at `revision` (a commit)
    into a JSONL file, and return what a spec pins about it: the file's
    hash and where it came from. The split's files are found among the
    repository's files at that revision (`<config>/<split>-*.parquet`,
    `.jsonl`, `.json`, or a folder per config); Parquet needs pyarrow."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError(
            "--revision must be a commit (40 hexadecimal characters), not a branch "
            "or tag, which can move"
        )
    listing = json.loads(
        _get(
            f"{_HUB}/api/datasets/{urllib.parse.quote(repository, safe='/')}"
            f"/tree/{revision}?recursive=true"
        )
    )
    paths = [entry["path"] for entry in listing if entry.get("type") == "file"]

    def matches(path: str) -> bool:
        parts = path.split("/")
        name = parts[-1]
        in_config = config is None or config in parts[:-1]
        return (
            in_config
            and re.match(
                rf"(.*[-_])?{re.escape(split)}([-_.].*)?\.(parquet|jsonl|json)$", name
            )
            is not None
        )

    chosen = sorted(p for p in paths if matches(p))
    if not chosen:
        raise ValueError(
            f"no {split} files for {repository}"
            + (f" ({config})" if config else "")
            + f" at {revision[:12]}; files: {', '.join(paths[:20])}"
        )
    rows: list[dict] = []
    for path in chosen:
        data = _get(f"{_HUB}/datasets/{repository}/resolve/{revision}/{path}")
        if path.endswith(".parquet"):
            try:
                import io

                import pyarrow.parquet as parquet
            except ImportError as error:
                raise ValueError(
                    "the split is stored as Parquet, which needs pyarrow "
                    '(pip install "hermeval[hub]")'
                ) from error
            rows += parquet.read_table(io.BytesIO(data)).to_pylist()
        elif path.endswith(".jsonl"):
            rows += [
                json.loads(line) for line in data.decode().splitlines() if line.strip()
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
    }


# ---- Every Eval Ever

EEE_SCHEMA = "0.3.0"


def export_eee(
    directory: str | Path, out: str | Path, developer: str | None = None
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
    model_id = model.get("name") or "unknown"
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
    result_id = f"{benchmark}.{metric}"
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
                        "reference": [str(record.get("expected"))],
                    },
                    "output": {"raw": [str(record.get("text", ""))]},
                    "answer_attribution": [
                        {
                            "turn_idx": 0,
                            "source": "output.raw",
                            "extracted_value": str(record.get("predicted")),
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
        "eval_library": {
            "name": "hermeval",
            "version": str(manifest.get("hermeval_version")),
        },
        "model_info": {
            "name": str(model.get("name")),
            "id": model_id,
            "inference_engine": {
                "name": str(engine.get("name")),
                "version": str(engine.get("version")),
            },
            "additional_details": {
                "deployment_type": "externally_managed"
                if engine.get("name") == "hosted"
                else "self_deployed",
                "model_availability": "closed_weights"
                if engine.get("name") == "hosted"
                else "open_weights",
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
                        "split": str(dataset.get("split")),
                        "licence": str(dataset.get("licence")),
                    },
                },
                "metric_config": {
                    "metric_id": "accuracy"
                    if metric in ("accuracy", "acc_norm")
                    else metric,
                    "metric_name": metric,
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
    path = folder / f"{run_id}.json"
    path.write_text(json.dumps(aggregate, indent=2))
    return path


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
