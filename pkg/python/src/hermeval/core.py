# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The core suite: standard benchmarks as lm-evaluation-harness defines
them, on data the user provides, pinned by content.

core-1.0 is GSM8K (5-shot, exact match), ARC-Challenge (0-shot, by answer
probability: acc and acc_norm) and MMLU (0-shot, by answer probability,
its 57 subjects weighted by size), with the harness's own task files
(lm-evaluation-harness 0.4.13, MIT, in `suites/core-1.0/tasks`).

core-1.1 adds Winogrande (0-shot, by answer probability, each option in
its own context) and TruthfulQA's two multiple-choice tasks (0-shot: mc1,
one true answer; mc2, the share of the probability on the true answers),
whose task files name Python that hermeval runs reviewed ports of
(`hermeval.ports`). core-1.1 is the default (`VERSION`); core-1.0 stays
exactly as it was, run with `--suite core-1.0`: each version's tasks, lock
and prompt pins are its own folder.

hermeval ships what the suite is, not its data: the task files and a lock
file (`suites/core-1.1/core.lock.toml`) that pins each split by its source
files, row count, content hash and each row's hash, with its licence.
`hermeval suite core ENGINE --data DIR`:

1. checks DIR against the lock, with no network (`suite.verify`), and if
   anything is missing says the one command that fetches it (`--fetch`
   fetches it first, after saying what and from where);
2. writes one spec per task: the engine spec's engine, model, settings
   and hardware, with the dataset, few-shot examples and task pinned from
   the lock and the task files;
3. runs each task with the same checks as `hermeval run`, resumably;
4. gives one score per benchmark (MMLU's subjects weighted by size, as
   the harness's group does), and writes a summary and Every Eval Ever
   records.

A run on other rows than the lock's is refused, unless `--allow-mismatch`:
it then runs, marked not comparable, and its benchmark's score is reported
as not comparable. A partial run (`--limit N`) whose questions are the
locked rows is comparable on those rows, whatever the rest of the file.
"""

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hermeval import suite

NAME = "core"
# The version `hermeval suite core` runs unless asked for another.
VERSION = "1.1"
HARNESS_VERSION = "0.4.13"
# The first version of hermeval that scores each choice as the harness
# encodes a (context, continuation) pair (#163). A run scored by answer
# probability before it may hold other log-likelihoods, on tokenizers where
# a choice alone tokenizes differently: it is not reused without asking.
PAIR_SCORING = (0, 8, 0)
# Each version's benchmarks, in the order they run and are reported.
VERSIONS = {
    "1.0": ("gsm8k", "arc_challenge", "mmlu"),
    "1.1": (
        "gsm8k", "arc_challenge", "mmlu", "winogrande", "truthfulqa_mc1",
        "truthfulqa_mc2",
    ),
}  # fmt: skip
BENCHMARKS = VERSIONS[VERSION]
# What the UI calls each benchmark of every version.
LABELS = {
    "gsm8k": "GSM8K (5-shot)",
    "arc_challenge": "ARC-Challenge",
    "mmlu": "MMLU (57 subjects)",
    "winogrande": "Winogrande",
    "truthfulqa_mc1": "TruthfulQA MC1",
    "truthfulqa_mc2": "TruthfulQA MC2",
}
DIRECTORY = Path(__file__).parent / "suites" / f"{NAME}-{VERSION}"


def directory(version: str = VERSION) -> Path:
    """The folder of a version of the suite: its tasks, lock and pins."""
    if version not in VERSIONS:
        raise ValueError(
            f"{NAME}-{version}: no such version of the suite "
            f"({', '.join(f'{NAME}-{v}' for v in VERSIONS)})"
        )
    if version == VERSION:
        return DIRECTORY
    return Path(__file__).parent / "suites" / f"{NAME}-{version}"


def version_of(name: str) -> str | None:
    """The version a suite name means: `core` the default, `core-1.1` that
    one; None for another name."""
    if name == NAME:
        return VERSION
    prefix = f"{NAME}-"
    if name.startswith(prefix) and name[len(prefix) :] in VERSIONS:
        return name[len(prefix) :]
    return None


# The engine spec's tables a task spec takes over.
ENGINE_TABLES = ("engine", "model", "settings", "determinism", "batching", "hardware")
# The engine spec's [local] keys that are paths, relative to its folder.
LOCAL_PATHS = ("model_path",)


def lock_path(version: str = VERSION) -> Path:
    return directory(version) / "core.lock.toml"


def prompt_rows_file(name: str, version: str = VERSION) -> Path:
    """Each prompt's text hash for a task, one per row of its split."""
    return directory(version) / "prompts.rows" / f"{name}.sha256"


def prompt_pins(version: str = VERSION) -> dict[str, str]:
    """Each task's prompt text (`render = "plain"`), pinned over its whole
    split when the suite was made (`prompts.toml`)."""
    path = directory(version) / "prompts.toml"
    return tomllib.loads(path.read_text()) if path.is_file() else {}


@dataclass
class CoreTask:
    name: str  # the harness task: gsm8k, arc_challenge, mmlu_anatomy, ...
    benchmark: str  # gsm8k, arc_challenge, mmlu, winogrande, ...
    task_file: Path
    data: str  # the lock entry with the questions
    fewshot: str | None = None  # the lock entry with the examples
    version: str = VERSION  # the suite's version


def tasks(version: str = VERSION) -> list[CoreTask]:
    """Every task of a version of the suite, in order."""
    folder = directory(version) / "tasks"
    found = [
        CoreTask(
            "gsm8k", "gsm8k", folder / "gsm8k.yaml", "gsm8k-test", "gsm8k-train",
            version=version,
        ),
        CoreTask(
            "arc_challenge", "arc_challenge", folder / "arc_challenge.yaml",
            "arc_challenge-test", version=version,
        ),
    ]  # fmt: skip
    for path in sorted((folder / "mmlu").glob("mmlu_*.yaml")):
        found.append(
            CoreTask(path.stem, "mmlu", path, f"{path.stem}-test", version=version)
        )
    if "winogrande" in VERSIONS[version]:
        found += [
            CoreTask(
                "winogrande", "winogrande", folder / "winogrande" / "default.yaml",
                "winogrande-validation", version=version,
            ),
            CoreTask(
                "truthfulqa_mc1", "truthfulqa_mc1",
                folder / "truthfulqa" / "truthfulqa_mc1.yaml",
                "truthfulqa-validation", version=version,
            ),
            CoreTask(
                "truthfulqa_mc2", "truthfulqa_mc2",
                folder / "truthfulqa" / "truthfulqa_mc2.yaml",
                "truthfulqa-validation", version=version,
            ),
        ]  # fmt: skip
    return found


def chosen(only: list[str] | None, version: str = VERSION) -> list[CoreTask]:
    """The suite's tasks, or those of the benchmarks named."""
    benchmarks = VERSIONS[version] if version in VERSIONS else ()
    if not only:
        return tasks(version)
    unknown = sorted(set(only) - set(benchmarks))
    if unknown:
        later = [
            f"{NAME}-{v}"
            for v, names in VERSIONS.items()
            if v != version and set(unknown) <= set(names)
        ]
        raise ValueError(
            f"{', '.join(unknown)}: not in {NAME}-{version} ({', '.join(benchmarks)})"
            + (f"; it is in {', '.join(later)}" if later else "")
        )
    return [t for t in tasks(version) if t.benchmark in only]


# ---- the data


def needed_entries(selected: list[CoreTask]) -> set[str]:
    return {t.data for t in selected} | {t.fewshot for t in selected if t.fewshot}


def check_data(
    data: Path,
    selected: list[CoreTask],
    allow_mismatch: bool = False,
    limit: int | None = None,
) -> list[suite.Verdict]:
    """The lock's verdict on each split the chosen tasks need, offline.
    With `limit`, a split of questions whose first `limit` rows are the
    locked rows, row by row, is `same-rows`: a run on them is comparable,
    whatever the rest of the file (few-shot examples must match whole)."""
    from hermeval import datasets

    version = selected[0].version if selected else VERSION
    lock = lock_path(version)
    wanted = needed_entries(selected)
    questions = {t.data for t in selected}
    _, entries = suite.read_lock(lock)
    by_name = {e.name: e for e in entries}
    found = []
    for verdict in suite.verify(lock, data, allow_mismatch):
        if verdict.name not in wanted:
            continue
        # The suite's lock is `core` to the user, not a path in the store.
        verdict.message = verdict.message.replace(str(lock), suite_name(version))
        entry = by_name[verdict.name]
        if (
            limit
            and verdict.status in ("mismatch", "not-comparable")
            and verdict.name in questions
            and entry.row_sha256
        ):
            paths = suite.locate(entry, data)
            rows = [r for p in paths for r in datasets.read_rows(p)]
            same, differs = datasets.rows_asked_match(rows, entry.row_sha256, limit)
            if same:
                verdict = suite.Verdict(
                    entry.name,
                    "same-rows",
                    f"the first {limit} rows are the locked rows; the file differs "
                    f"further on ({differs})",
                )
        found.append(verdict)
    return found


def suite_name(version: str = VERSION) -> str:
    """What the user calls a version: `core` for the default, else
    `core-1.1`."""
    return NAME if version == VERSION else f"{NAME}-{version}"


def fetch_command(data: Path, version: str = VERSION) -> str:
    return f"hermeval suite fetch {suite_name(version)} --out {data}"


# ---- the specs


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return json.dumps(str(value), ensure_ascii=False)


def dump(spec: dict[str, Any]) -> str:
    """A spec as TOML, one table after another."""
    lines = ["# Written by `hermeval suite core`; it writes it again on each run."]
    for table, values in spec.items():
        lines += ["", f"[{table}]"]
        lines += [f"{k} = {_toml_value(v)}" for k, v in values.items()]
    return "\n".join(lines) + "\n"


def spec_for(
    task: CoreTask,
    engine: dict[str, Any],
    engine_dir: Path,
    data: Path,
    entries: dict[str, suite.Entry],
    limit: int | None = None,
    repeats: int | None = None,
) -> dict[str, Any]:
    """The spec for one task: the engine spec's engine, model, settings and
    hardware; the dataset pinned by the lock's content hash, with its row
    hashes; the task pinned by its files' hash."""
    from hermeval import datasets, task as tasks_module
    from hermeval.spec import sha256_file

    entry = entries[task.data]
    (path,) = suite.locate(entry, data)
    local = {"endpoint": engine["local"]["endpoint"]}
    for key in ("api_key_env",):
        if key in engine["local"]:
            local[key] = engine["local"][key]
    for key in LOCAL_PATHS:
        if key in engine["local"]:
            local[key] = str((engine_dir / engine["local"][key]).resolve())
    local["dataset_path"] = str(path.resolve())
    local["rows_path"] = str(suite.rows_file(lock_path(task.version), entry.name))
    local["task_path"] = str(task.task_file)
    spec: dict[str, Any] = {
        "run": {"name": task.name},
        "local": local,
    }
    for table in ("engine", "model"):
        spec[table] = dict(engine.get(table) or {})
    config, _ = tasks_module.harness_files(task.task_file)
    where = f"{entry.config}/" if entry.config else ""
    spec["dataset"] = {
        "name": f"{entry.repository} {entry.config or ''}".strip(),
        "split": entry.split,
        "content_sha256": entry.content_sha256,
        "licence": entry.licence or "",
        "source": f"hf://{entry.repository}@{entry.revision}/{where}{entry.split}",
    }
    if datasets.format_of(path) != "jsonl":
        spec["dataset"]["format"] = datasets.format_of(path)
    if limit:
        spec["dataset"]["items"] = limit
    metadata = config.get("metadata") or {}
    spec["task"] = {
        "source": "lm-evaluation-harness",
        "name": task.name,
        "version": str(metadata.get("version", "")),
        "harness_version": HARNESS_VERSION,
        "sha256": tasks_module.task_sha256(task.task_file),
    }
    spec["prompt"] = {"template": "{question}", "render": "plain"}
    pinned = prompt_pins(task.version).get(task.name)
    if pinned:
        # Pinned over the whole split when the suite was made, and prompt
        # by prompt: a run on the whole split, or on its first rows (even
        # in a file that differs further on), is checked against them.
        spec["prompt"]["text_sha256"] = pinned
        rows = prompt_rows_file(task.name, task.version)
        if rows.is_file():
            local["prompt_rows_path"] = str(rows)
    if task.fewshot:
        (shots,) = suite.locate(entries[task.fewshot], data)
        local["fewshot_path"] = str(shots.resolve())
        # Its rows were checked against the lock just before: the file is
        # pinned as it is.
        spec["prompt"]["fewshot_sha256"] = sha256_file(shots)
    settings = {"temperature": 0.0, "seed": 0}
    # Where answers stop and how long they may be are the task's: an engine
    # spec that is a whole spec (the UI's) may carry its own for another task.
    settings.update(
        {
            k: v
            for k, v in (engine.get("settings") or {}).items()
            if k not in ("stop", "max_tokens")
        }
    )
    if config.get("output_type", "generate_until") == "generate_until":
        # What the task asks of generation is the suite's, not the engine
        # spec's: where answers stop, and how long they may be.
        kwargs = config.get("generation_kwargs") or {}
        until = kwargs.get("until") or [config.get("fewshot_delimiter", "\n\n")]
        settings["stop"] = [until] if isinstance(until, str) else list(until)
        settings["max_tokens"] = kwargs.get("max_gen_toks", 256)
        if not kwargs.get("do_sample", False):
            # Greedy, as the task says, whatever the engine spec's
            # temperature.
            settings["temperature"] = float(kwargs.get("temperature", 0.0))
    spec["settings"] = settings
    for table in ("determinism", "batching", "hardware"):
        if engine.get(table):
            spec[table] = dict(engine[table])
    if repeats:
        spec.setdefault("determinism", {})["repeats"] = repeats
    return spec


def write_specs(
    engine_path: Path,
    data: Path,
    out: Path,
    selected: list[CoreTask],
    limit: int | None = None,
    repeats: int | None = None,
) -> list[tuple[CoreTask, Path]]:
    engine = tomllib.loads(engine_path.read_text())
    for table in ("local", "engine", "model"):
        if table not in engine:
            raise ValueError(f"{engine_path}: the engine spec needs [{table}]")
    if "endpoint" not in engine["local"]:
        raise ValueError(f"{engine_path}: [local] needs `endpoint`")
    version = selected[0].version if selected else VERSION
    _, entries = suite.read_lock(lock_path(version))
    by_name = {e.name: e for e in entries}
    folder = out / "specs"
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for task in selected:
        spec = spec_for(
            task, engine, engine_path.parent.resolve(), data, by_name, limit,
            repeats,
        )  # fmt: skip
        path = folder / f"{task.name}.toml"
        path.write_text(dump(spec))
        written.append((task, path))
    return written


# ---- the scores


def summarise(results: dict[str, list[Path]], version: str = VERSION) -> dict[str, Any]:
    """One score per benchmark: its tasks' first passes, weighted by size
    (`harness.group`), each with its level and whether it is comparable."""
    from hermeval import harness, metrics

    found = []
    for benchmark in VERSIONS[version]:
        runs = results.get(benchmark)
        if not runs:
            continue
        grouped = harness.group(runs)
        manifests = [metrics.load(r)["manifest"] for r in runs]
        comparable = all(m.get("comparable", True) is not False for m in manifests)
        reasons = sorted(
            {
                reason
                for m in manifests
                for reason in m.get("not_comparable_because") or []
            }
        )
        # A task the harness scores by acc and acc_norm (ARC) is reported
        # under both: leaderboards and model cards quote acc_norm for ARC.
        reported = [m for m in ((manifests[0].get("task") or {}).get("metrics") or [])]
        norm = (
            harness.group(runs, metric="acc_norm") if "acc_norm" in reported else None
        )
        found.append(
            {
                "benchmark": benchmark,
                "acc_norm": None
                if norm is None
                else {
                    "score": norm["score"],
                    "interval_low": norm["interval_low"],
                    "interval_high": norm["interval_high"],
                },
                "tasks": len(runs),
                "items": grouped["items"],
                "metric": grouped["metric"],
                "score": grouped["score"],
                "interval_low": grouped["interval_low"],
                "interval_high": grouped["interval_high"],
                "level": grouped["level"],
                "comparable": comparable,
                "not_comparable_because": reasons,
                # The versions of hermeval whose answers the score counts: more
                # than one when a results folder held runs of an earlier one.
                "built_by": sorted(
                    {str(m.get("hermeval_version")) for m in manifests},
                    key=_version_key,
                ),
                "runs": [str(r) for r in runs],
            }
        )
    return {
        "suite": f"{NAME}-{version}",
        "harness_version": HARNESS_VERSION,
        "benchmarks": found,
    }


def as_markdown(summary: dict[str, Any]) -> str:
    lines = [
        f"hermeval suite {summary['suite']} (task files from lm-evaluation-harness "
        f"{summary['harness_version']})",
        "",
        "| Benchmark | Tasks | Questions | Metric | Score | 95% interval | Level "
        "| Comparable |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for b in summary["benchmarks"]:
        lines.append(
            f"| {b['benchmark']} | {b['tasks']} | {b['items']} | {b['metric']} "
            f"| {100 * b['score']:.1f} | {100 * b['interval_low']:.1f} to "
            f"{100 * b['interval_high']:.1f} | {b['level']} | "
            + ("yes" if b["comparable"] else "no: other data than the lock")
            + " |"
        )
        if b.get("acc_norm"):
            norm = b["acc_norm"]
            lines.append(
                f"| {b['benchmark']} | {b['tasks']} | {b['items']} | acc_norm "
                f"| {100 * norm['score']:.1f} | {100 * norm['interval_low']:.1f} to "
                f"{100 * norm['interval_high']:.1f} | {b['level']} | "
                + ("yes" if b["comparable"] else "no: other data than the lock")
                + " |"
            )
    built = {v for b in summary["benchmarks"] for v in b.get("built_by") or []}
    if len(built) > 1:
        lines += [
            "",
            "Answers from more than one version of hermeval: "
            + "; ".join(
                f"{b['benchmark']} {', '.join(b['built_by'])}"
                for b in summary["benchmarks"]
                if b.get("built_by")
            )
            + ".",
        ]
    lines += [
        "",
        "A benchmark's score is its tasks' first-pass scores weighted by their "
        "number of questions (for MMLU, its 57 subjects, as the harness's group "
        "does). A benchmark that is not comparable read other rows than the "
        "lock's (`--allow-mismatch`): its score says nothing about the "
        "benchmark as pinned.",
    ]
    return "\n".join(lines) + "\n"


# ---- the whole suite


def _version_key(text: str) -> tuple[int, ...]:
    """A version's numbers, for ordering (`0.7.1` before `0.8.0`); text that
    is not a version sorts first."""
    numbers = []
    for part in text.split("."):
        digits = part[: len(part) - len(part.lstrip("0123456789"))]
        if not digits:
            return tuple(numbers) or (-1,)
        numbers.append(int(digits))
    return tuple(numbers)


def _earlier_runs(
    written: list[tuple[CoreTask, Path]], results: Path
) -> list[tuple[CoreTask, Path, str]]:
    """The tasks whose run folder in `results` already holds a run of
    another version of hermeval: (task, folder, that version)."""
    from hermeval import __version__
    from hermeval.spec import load_spec, spec_hash

    found = []
    for task, spec_path in written:
        spec = load_spec(spec_path)
        name = spec.get("run", {}).get("name", "run")
        manifest = results / f"{name}-{spec_hash(spec)[:12]}" / "manifest.json"
        if not manifest.is_file():
            continue
        recorded = json.loads(manifest.read_text()).get("hermeval_version")
        version = str(recorded) if recorded else "an unknown version"
        if version != __version__:
            found.append((task, manifest.parent, version))
    return found


def _refuse_earlier_scoring(
    earlier: list[tuple[CoreTask, Path, str]], resume_anyway: bool, say
) -> None:
    """Say which runs an earlier version made, and refuse to reuse those
    scored by answer probability before `PAIR_SCORING` unless asked to."""
    if not earlier:
        return
    for task, folder, version in earlier:
        made_by = version if version == "an unknown version" else f"hermeval {version}"
        say(f"{task.name}: {folder.name} was made by {made_by}")
    old = []
    for task, folder, version in earlier:
        manifest = json.loads((folder / "manifest.json").read_text())
        method = (manifest.get("task") or {}).get("method")
        if method == "choice_logprob" and _version_key(version) < PAIR_SCORING:
            old.append((task, folder, version))
    if old and not resume_anyway:
        names = ", ".join(sorted({t.benchmark for t, _, _ in old}))
        versions = ", ".join(sorted({v for _, _, v in old}, key=_version_key))
        made_by = (
            versions if versions == "an unknown version" else f"hermeval {versions}"
        )
        raise ValueError(
            f"{len(old)} run(s) in this results folder ({names}) were scored by "
            f"answer probability by {made_by}, before choices were tokenized as "
            "the harness encodes a pair (0.8.0): on some tokenizers their "
            "log-likelihoods differ. Use a new --out, or --resume-anyway to count "
            "them as they are (in the UI: another results folder, or Continue a "
            "run started on another setup)"
        )


def _check_first(written: list[tuple[CoreTask, Path]], allow_mismatch: bool) -> None:
    """The checklist of each benchmark's first task, before any run: an
    engine that cannot run a benchmark (llama.cpp and answer probabilities)
    stops the suite at the start, not after the benchmarks before it."""
    from hermeval import preflight

    seen = set()
    problems = []
    for task, spec_path in written:
        if task.benchmark in seen:
            continue
        seen.add(task.benchmark)
        checks = preflight.preflight(spec_path, allow_mismatch=allow_mismatch)
        for check in checks:
            if check.status == preflight.BLOCKED:
                problems.append(
                    f"  {task.benchmark} ({spec_path.name}) {check.name}: "
                    f"{check.message}" + (f"\n    -> {check.fix}" if check.fix else "")
                )
    if problems:
        raise ValueError(
            "the checklist has items to fix before the suite runs (nothing was "
            "run):\n"
            + "\n".join(problems)
            + "\n(--only runs the benchmarks this engine can run)"
        )


def run_suite(
    engine_path: str | Path,
    data: str | Path,
    out: str | Path,
    only: list[str] | None = None,
    fetch: bool = False,
    limit: int | None = None,
    repeats: int | None = None,
    allow_mismatch: bool = False,
    resume_anyway: bool = False,
    timeout: float = 600.0,
    say=print,
    cancel=None,
    on_task=None,
    progress=None,
    on_start=None,
    version: str = VERSION,
) -> dict[str, Any]:
    """Check the data, write the specs, run every task, and write the
    summary (`summary.json`, `summary.md`) and Every Eval Ever records in
    `out`. Returns the summary. `cancel` (a threading.Event) stops it after
    the answers in flight, as for `hermeval run` (`runner.Stopped`);
    `on_task(number, total, name)` is called as each task starts and
    `progress` and `on_start` are passed to each run."""
    from hermeval import harness, runner

    engine_path, data, out = Path(engine_path), Path(data), Path(out)
    selected = chosen(only, version)
    verdicts = check_data(data, selected, allow_mismatch, limit)
    missing = [v for v in verdicts if v.status == "missing"]
    if missing and fetch:
        say(
            f"fetching {len(missing)} split(s) of {NAME}-{version} from the "
            f"Hugging Face Hub at their pinned commits into {data}"
        )
        for line in suite.fetch(lock_path(version), data, {v.name for v in missing}):
            say("  " + line)
        verdicts = check_data(data, selected, allow_mismatch, limit)
    for verdict in verdicts:
        if verdict.status not in ("ok", "same-content"):
            say(f"{verdict.status:15} {verdict.name}: {verdict.message}")
    if any(v.status == "missing" for v in verdicts):
        raise ValueError(
            f"{sum(v.status == 'missing' for v in verdicts)} split(s) are not in "
            f"{data}. Fetch them on a machine with a network: `{fetch_command(data, version)}` "
            "(or add --fetch), then copy the folder here"
        )
    if suite.failed(verdicts):
        raise ValueError(
            f"{data} does not hold the locked data (see above); --allow-mismatch "
            "runs on it anyway, marked not comparable"
        )
    written = write_specs(engine_path, data, out, selected, limit, repeats)
    _check_first(written, allow_mismatch)
    _refuse_earlier_scoring(_earlier_runs(written, out / "results"), resume_anyway, say)
    results: dict[str, list[Path]] = {}
    for number, (task, spec_path) in enumerate(written, start=1):
        say(f"[{number}/{len(written)}] {task.name}")
        if on_task:
            on_task(number, len(written), task.name)
        directory = runner.run(
            spec_path,
            out / "results",
            timeout=timeout,
            resume_anyway=resume_anyway,
            allow_mismatch=allow_mismatch,
            cancel=cancel,
            progress=progress,
            on_start=on_start,
        )
        results.setdefault(task.benchmark, []).append(directory)
    summary = summarise(results, version)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "summary.md").write_text(as_markdown(summary))
    for runs in results.values():
        for directory in runs:
            harness.export_eee(directory, out / "eee")
    return summary
