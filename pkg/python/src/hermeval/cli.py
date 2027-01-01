# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Command line: `hermeval guide|run|check|ui|report|parity|reference-server|hash|weights`."""

import argparse
import http.client
import json
import os
import signal
import sys
import tomllib
import urllib.error
from pathlib import Path

from hermeval import gguf, guide, preflight, report, runner
from hermeval.spec import (
    load_spec,
    sha256_file,
    sha256_model_directory,
    sha256_path,
    spec_hash,
    unpinned,
)


EPILOG = """\
new here? `hermeval guide` explains the steps, what "hermetic" means and
how to read a report.

examples:
  hermeval check run.toml           is everything pinned and matching?
  hermeval run run.toml             run it; prints the results directory
  hermeval report results/a results/b
                                    compare b with a
  hermeval ui                       the browser UI, on run.toml

Run `hermeval COMMAND --help` for a command's options.
Guide: https://github.com/bharatsikka/hermeval#readme
"""


def main(arguments: list[str] | None = None) -> None:
    """Run a command; a problem the user can fix is one line, not a traceback."""
    try:
        _main(arguments)
    except (runner.Stopped, KeyboardInterrupt) as error:
        # A second Ctrl-C while the stop is reported is ignored.
        try:
            signal.signal(signal.SIGINT, signal.SIG_IGN)
        except ValueError:  # not the main thread
            pass
        if isinstance(error, runner.Stopped):
            # Ctrl-C during a run: the answers so far are kept.
            print(f"hermeval: {error}", file=sys.stderr)
        else:
            print("hermeval: stopped", file=sys.stderr)
        sys.exit(130)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()[:300]
        sys.exit(
            f"hermeval: the engine answered {error.code} {error.reason}"
            + (f": {detail}" if detail else "")
        )
    except urllib.error.URLError as error:
        sys.exit(f"hermeval: cannot reach the engine ({error.reason}); is it running?")
    except (http.client.HTTPException, ConnectionError) as error:
        sys.exit(
            f"hermeval: the connection to the engine failed ({type(error).__name__}: "
            f"{error}); the answers so far are kept, so running again continues"
        )
    except FileNotFoundError as error:
        sys.exit(f"hermeval: {error.filename or error} does not exist")
    except (ValueError, OSError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"hermeval: {error}")


def _main(arguments: list[str] | None = None) -> None:
    from hermeval import __version__

    parser = argparse.ArgumentParser(
        prog="hermeval",
        description="Hermetic LLM evaluation: pin, check, run and compare evaluations.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"hermeval {__version__}"
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="use no network but the engine's: downloading anything is an error "
        "(also HERMEVAL_OFFLINE=1)",
    )
    commands = parser.add_subparsers(dest="command")

    suite_parser = commands.add_parser(
        "suite",
        help="lock files: datasets pinned by their content, fetched and verified",
        description="Lock files list the datasets an evaluation needs, pinned by "
        "their content. Fetch them on a machine with a network; verify them "
        "anywhere, offline included.",
    )
    suite_commands = suite_parser.add_subparsers(dest="suite_command", required=True)
    lock = suite_commands.add_parser(
        "lock", help="add a Hugging Face dataset to a lock file (fetches it once)"
    )
    lock.add_argument("lock", help="the lock file (TOML), created if missing")
    lock.add_argument("repository", help="for example openai/gsm8k")
    lock.add_argument("--revision", required=True, help="the commit (40 hex digits)")
    lock.add_argument("--split", required=True)
    lock.add_argument("--config")
    lock.add_argument(
        "--name", help="the dataset's name in the lock (default: repository)"
    )
    lock.add_argument("--licence", help="from the dataset's card, e.g. MIT")
    lock.add_argument("--obligations", help="what the licence asks, e.g. attribution")
    fetch_lock = suite_commands.add_parser(
        "fetch", help="download every dataset of a lock file, checked, as JSON Lines"
    )
    fetch_lock.add_argument(
        "lock",
        help="the lock file, or `core` for the core suite's (`core-1.0` for "
        "the earlier version's)",
    )
    fetch_lock.add_argument("--out", required=True, help="the folder to write to")
    verify = suite_commands.add_parser(
        "verify", help="check a folder against a lock file, with no network"
    )
    verify.add_argument(
        "lock",
        help="the lock file, or `core` for the core suite's (`core-1.0` for "
        "the earlier version's)",
    )
    verify.add_argument(
        "--data",
        required=True,
        help="a folder suite fetch wrote, a copy of the Hub's layout, or a "
        "Hugging Face cache",
    )
    verify.add_argument(
        "--allow-mismatch",
        action="store_true",
        help="accept other content, reported as not comparable",
    )

    core_parser = suite_commands.add_parser(
        "core",
        help="run the core suite (GSM8K, ARC-Challenge, MMLU, Winogrande, "
        "TruthfulQA) as the harness defines it, on data you provide",
        description="Run hermeval's core suite (core-1.1: GSM8K 5-shot; "
        "ARC-Challenge, MMLU, Winogrande and TruthfulQA mc1 and mc2 0-shot, with "
        "lm-evaluation-harness 0.4.13's task files) against the engine an "
        "engine spec describes. The data is yours: DIR is checked against the "
        "suite's lock file with no network, and anything missing is named with "
        "the command that fetches it. --suite core-1.0 runs the first three "
        "only, as earlier versions of hermeval did.",
    )
    core_parser.add_argument(
        "engine",
        help="the engine spec (TOML): [local] endpoint, [engine], [model], and "
        "optionally [settings], [determinism], [batching], [hardware]",
    )
    core_parser.add_argument(
        "--data", required=True, help="the folder with the suite's data"
    )
    core_parser.add_argument(
        "--out", default="core-results", help="default: core-results"
    )
    core_parser.add_argument(
        "--only",
        action="append",
        help="run only these benchmarks: gsm8k, arc_challenge, mmlu, winogrande, "
        "truthfulqa_mc1, truthfulqa_mc2 (the last three not in core-1.0; "
        "repeatable, or comma-separated)",
    )
    core_parser.add_argument(
        "--suite",
        default="core",
        help="the version of the suite: core (core-1.1, the default), "
        "core-1.1 or core-1.0",
    )
    core_parser.add_argument(
        "--fetch",
        action="store_true",
        help="download what is missing from the Hugging Face Hub first",
    )
    core_parser.add_argument(
        "--limit",
        type=int,
        help="the first N questions of each task (comparable on those rows)",
    )
    core_parser.add_argument("--repeats", type=int, help="passes over the questions")
    core_parser.add_argument(
        "--allow-mismatch",
        action="store_true",
        help="run on other rows than the lock's, marked not comparable",
    )
    core_parser.add_argument("--resume-anyway", action="store_true")
    core_parser.add_argument(
        "--timeout", type=float, default=600.0, help="seconds per item (default: 600)"
    )

    convert = commands.add_parser(
        "convert-dataset",
        help="a Parquet, JSON or CSV dataset as JSON Lines, with its content hash",
    )
    convert.add_argument("dataset", help="the file to convert")
    convert.add_argument("--out", required=True, help="the JSON Lines file to write")

    commands.add_parser(
        "guide",
        help="start here: the steps, what hermetic means, reading a report",
        description="Start here: how an evaluation with hermeval goes, what "
        '"hermetic" means and does not mean, why a run repeats its questions, '
        "and how to read a comparison.",
    )

    run = commands.add_parser(
        "run",
        help="run a spec against its engine",
        description="Run a spec against its engine. It stops first if the checklist "
        "has an item to fix; a stopped run continues where it stopped. Prints the "
        "run's results directory.",
    )
    run.add_argument("spec", help="the spec file (TOML)")
    run.add_argument(
        "--out", default="results", help="directory for results (default: results)"
    )
    run.add_argument(
        "--timeout", type=float, default=600.0, help="seconds per item (default: 600)"
    )
    run.add_argument(
        "--allow-mismatch",
        action="store_true",
        help="run on a dataset whose rows differ from the pinned content (its "
        "prompts then differ from their pin too); the results are marked not "
        "comparable",
    )
    run.add_argument(
        "--resume-anyway",
        action="store_true",
        help="continue a stopped run that another setup started: another "
        "hermeval revision or environment, engine configuration, weights or "
        "GPUs (each difference is recorded in its manifest)",
    )

    check = commands.add_parser(
        "check",
        help="is this spec hermetic on the engine now running?",
        description="Check everything the spec depends on against the engine now "
        "running. Exits with status 1 if an item must be fixed before a run.",
    )
    check.add_argument("spec", help="the spec file (TOML)")
    check.add_argument("--json", action="store_true", help="the checklist as JSON")
    check.add_argument(
        "--allow-mismatch",
        action="store_true",
        help="check as `run --allow-mismatch` would: other data than the pinned "
        "content (and so other prompts) is not an item to fix, but not comparable",
    )

    pin = commands.add_parser(
        "pin",
        help="fill in the values the checklist observed (hashes, versions, hardware)",
        description="Check the spec and write what the checklist observed into "
        "it: the dataset, weights and prompt hashes, the engine version, the "
        "context length the engine reports, the hardware. The same as the UI's "
        "Fill them in. Suggested settings (repeats, cache_prompt) change the "
        "experiment and are only listed, unless --settings. Only the lines for those keys change; comments are kept. Run it "
        "again after a change: a value can depend on another (the prompt on "
        "the template).",
    )
    pin.add_argument("spec", help="the spec file (TOML)")
    pin.add_argument(
        "--dry-run", action="store_true", help="print what would change, write nothing"
    )
    pin.add_argument(
        "--settings",
        action="store_true",
        help="also set the suggested settings (repeats, cache_prompt, ...), which "
        "change the experiment; without it they are only listed",
    )
    pin.add_argument(
        "--accept",
        action="store_true",
        help="also overwrite pins that no longer match (a changed prompt, say), "
        "after reading what changed; without it they are only listed",
    )

    wrapped = commands.add_parser(
        "harness",
        help="check the engine, then run lm-evaluation-harness, and record both",
        description="Check the engine another tool will evaluate (an engine spec: "
        "[local] endpoint, [engine], [model], [hardware]), run the command after "
        "--, and write hermeval-manifest.json in its --output_path with the "
        "checklist, what the engine reported and the hash of every file written. "
        "Refuses to run when an item blocks, unless --anyway.",
    )
    wrapped.add_argument("spec", help="the engine spec (TOML)")
    wrapped.add_argument("--anyway", action="store_true", help="run even if blocked")
    wrapped.add_argument(
        "harness_command", nargs=argparse.REMAINDER, help="-- lm_eval ..."
    )

    imported = commands.add_parser(
        "import-harness",
        help="turn lm-evaluation-harness samples into a run hermeval can report on",
        description="Write the harness's --log_samples file as a hermeval run "
        "directory, so that `hermeval report` compares harness runs question by "
        "question, with each other or with hermeval's.",
    )
    imported.add_argument("samples", help="the harness's samples_<task>_<date>.jsonl")
    imported.add_argument("--out", default="results", help="default: results")
    imported.add_argument("--metric", help="acc, exact_match, acc_norm, f1, ...")
    imported.add_argument("--filter", help="the filter pipeline (default: the first)")
    imported.add_argument("--results", help="the harness's results JSON")

    grouped = commands.add_parser(
        "group",
        help="one score for runs of a group's tasks, weighted by their size",
    )
    grouped.add_argument("runs", nargs="+", help="result directories, one per task")
    grouped.add_argument("--json", action="store_true", help="print JSON")
    grouped.add_argument(
        "--allow-overlap",
        action="store_true",
        help="pool runs that share questions (refused by default)",
    )

    fetch = commands.add_parser(
        "fetch-dataset",
        help="download a Hugging Face dataset split at a pinned commit",
        description="Download a split of a Hugging Face dataset at a commit into "
        "a JSONL file, and print the lines that pin it in a spec.",
    )
    fetch.add_argument("repository", help="for example openai/gsm8k")
    fetch.add_argument("--revision", required=True, help="the commit (40 hex digits)")
    fetch.add_argument("--split", required=True, help="for example test")
    fetch.add_argument(
        "--config", help="the dataset's configuration, if it has several"
    )
    fetch.add_argument("--out", required=True, help="the JSONL file to write")

    export = commands.add_parser(
        "export-eee",
        help="write a run in the Every Eval Ever schema",
    )
    export.add_argument("run", help="a result directory")
    export.add_argument("--out", default="eee", help="default: eee")
    export.add_argument(
        "--developer", help="the model's developer (default: from its name)"
    )
    export.add_argument(
        "--model-id",
        help="the model's Hugging Face repository id, e.g. Qwen/Qwen2.5-1.5B-Instruct "
        "(default: the name the engine serves it under, which may not be one)",
    )

    browser = commands.add_parser(
        "ui",
        help="build and check a spec in the browser",
        description="Edit, check and run a spec, and compare runs, in the browser. "
        "With Nix it comes with nix run github:bharatsikka/hermeval#ui.",
    )
    browser.add_argument(
        "spec",
        nargs="?",
        default="run.toml",
        help="the spec file to edit; created if missing (default: run.toml)",
    )
    browser.add_argument("--port", type=int, default=8765, help="default: 8765")
    browser.add_argument(
        "--no-browser", action="store_true", help="do not open a browser window"
    )

    weights = commands.add_parser(
        "weights",
        help="print a model file's or directory's hashes",
        description="Print a model file's SHA-256 and, for GGUF, the weights hash "
        "that does not depend on the order of the file's tensors. For a model "
        "directory (as vLLM and SGLang load), print the directory's hash: the "
        "one `hermeval check` compares with model.sha256.",
    )
    weights.add_argument(
        "file", help="a model file (GGUF or any other), or a model directory"
    )

    table = commands.add_parser(
        "report",
        help="compare runs; the first is baseline",
        description="Score runs and compare each with the first, on the same "
        "questions (see docs/outputs.md for every column).",
    )
    table.add_argument("runs", nargs="+", help="result directories")
    table.add_argument(
        "--format",
        choices=["markdown", "json", "csv"],
        default="markdown",
        help="markdown to read, json or csv for other programs",
    )
    table.add_argument(
        "--margin",
        type=float,
        metavar="POINTS",
        help="test whether each run's score is equivalent to the baseline's "
        "within this many points (two one-sided tests at the 5%% level)",
    )
    table.add_argument(
        "--adjust",
        choices=["bh", "none"],
        default="bh",
        help="adjust p-values for several comparisons: bh (Benjamini-Hochberg "
        "over the runs compared with the baseline in this report, the default) "
        "or none",
    )

    reference = commands.add_parser(
        "reference-server",
        help="serve a model with Hugging Face transformers, as a reference engine",
        description="Serve a model directory with transformers, one request at a "
        "time, greedy, by default in fp32: the reference engine the published "
        "studies compare other engines with. Specs use engine.name = "
        '"transformers". Needs pip install "hermeval[reference]".',
    )
    reference.add_argument("model", help="the model directory (safetensors)")
    reference.add_argument("--port", type=int, default=8100)
    reference.add_argument("--host", default="127.0.0.1")
    reference.add_argument(
        "--dtype", choices=["float32", "bfloat16", "float16"], default="float32"
    )
    reference.add_argument("--device", help="cuda or cpu (default: cuda if present)")
    reference.add_argument(
        "--served-name", help="the model's name in requests (default: the folder's)"
    )

    parity = commands.add_parser(
        "parity",
        help="compare a run with lm-evaluation-harness, question by question",
        description="Match each document in an lm-evaluation-harness samples file "
        "(lm_eval --log_samples) to the run's answer to the same item, and compare "
        "verdicts and picks (see docs/parity.md).",
    )
    parity.add_argument("run", help="a hermeval result directory")
    parity.add_argument("samples", help="the harness's samples_<task>_*.jsonl")
    parity.add_argument(
        "--metric",
        help="the harness metric that is the verdict (default: acc, "
        "exact_match or acc_norm, whichever the samples have)",
    )
    parity.add_argument("--json", action="store_true", help="print JSON")

    hashing = commands.add_parser(
        "hash",
        help="print a spec's hash",
        description="Print the spec's hash, and every input it does not pin yet.",
    )
    hashing.add_argument("spec", help="the spec file (TOML)")

    # --offline is accepted anywhere: `hermeval suite fetch ... --offline`
    # as well as `hermeval --offline suite ...`.
    arguments = list(sys.argv[1:] if arguments is None else arguments)
    if (
        "--offline" in arguments
        and "--" not in arguments[: arguments.index("--offline")]
    ):
        arguments.remove("--offline")
        arguments.insert(0, "--offline")
    options = parser.parse_args(arguments)
    if options.offline:
        os.environ["HERMEVAL_OFFLINE"] = "1"
    if options.command == "suite":
        from hermeval import suite

        if options.suite_command == "lock":
            path = Path(options.lock)
            meta, entries = (
                suite.read_lock(path) if path.exists() else ({"version": "1"}, [])
            )
            entry = suite.lock_entry(
                options.name or options.repository,
                options.repository,
                options.revision,
                options.split,
                options.config,
                options.licence,
                options.obligations,
            )
            entries = [e for e in entries if e.name != entry.name] + [entry]
            suite.write_lock(path, meta, entries)
            print(
                f"locked {entry.name}: {entry.rows} rows, content {entry.content_sha256}"
            )
        elif options.suite_command == "fetch":
            for line in suite.fetch(_lock(options.lock), options.out):
                print(line)
        elif options.suite_command == "core":
            from hermeval import core

            try:
                version = core.version_of(options.suite)
                if version is None:
                    raise ValueError(
                        f"--suite {options.suite}: choose core, "
                        + ", ".join(f"core-{v}" for v in core.VERSIONS)
                    )
                summary = core.run_suite(
                    options.engine,
                    options.data,
                    options.out,
                    only=[
                        name.strip()
                        for value in options.only or []
                        for name in value.split(",")
                        if name.strip()
                    ]
                    or None,
                    fetch=options.fetch,
                    limit=options.limit,
                    repeats=options.repeats,
                    allow_mismatch=options.allow_mismatch,
                    resume_anyway=options.resume_anyway,
                    timeout=options.timeout,
                    say=lambda line: print(line, file=sys.stderr, flush=True),
                    version=version,
                )
            except ValueError as error:
                raise SystemExit(f"hermeval suite core: {error}") from None
            print(core.as_markdown(summary), end="")
            print(
                f"\nWritten to {options.out}: summary.md, summary.json, specs/, "
                "results/, eee/"
            )
        else:
            verdicts = suite.verify(
                _lock(options.lock), options.data, options.allow_mismatch
            )
            for verdict in verdicts:
                print(f"{verdict.status:15} {verdict.name}: {verdict.message}")
            if suite.failed(verdicts):
                sys.exit(1)
        return
    if options.command == "convert-dataset":
        from hermeval import datasets

        rows = datasets.read_rows(Path(options.dataset))
        datasets.write_jsonl(rows, Path(options.out))
        print(
            f"wrote {len(rows)} rows to {options.out}; content_sha256 = "
            f'"{datasets.content_sha256(rows)}"'
        )
        return
    if options.command is None:
        # No command: the help, which points to `hermeval guide`. Asking for
        # it is not a mistake, so the exit status is 0.
        parser.print_help()
        sys.exit(0)
    if options.command == "guide":
        print(guide.as_text())
    elif options.command == "run":

        def show(stored: int, total: int, record: dict) -> None:
            mark = "right" if record["correct"] else "wrong"
            print(
                f"{stored}/{total}  {mark}  {record['seconds']:.1f}s",
                file=sys.stderr,
                flush=True,
            )

        def started(directory, stored: int, total: int) -> None:
            if total and stored >= total:
                print(
                    f"all {total} answers are already stored in {directory}; "
                    "nothing to ask",
                    file=sys.stderr,
                )

        directory = runner.run(
            options.spec,
            options.out,
            options.timeout,
            show,
            on_start=started,
            resume_anyway=options.resume_anyway,
            allow_mismatch=options.allow_mismatch,
            notice=lambda text: print(text, file=sys.stderr),
        )
        summary = json.loads((directory / "summary.json").read_text())
        print(_summary_line(summary), file=sys.stderr)
        print(directory)
    elif options.command == "check":
        checks = preflight.preflight(
            options.spec, allow_mismatch=options.allow_mismatch
        )
        if options.json:
            print(json.dumps(preflight.as_json(checks), indent=2))
        else:
            print(preflight.as_text(checks))
        if preflight.blocked(checks):
            sys.exit(1)
    elif options.command == "harness":
        from hermeval import harness

        command = list(options.harness_command)
        if command and command[0] == "--":
            command = command[1:]
        if not command:
            raise SystemExit("hermeval harness: give the command after --")
        sys.exit(harness.run_harness(options.spec, command, options.anyway))
    elif options.command == "import-harness":
        from hermeval import harness

        print(
            harness.import_samples(
                options.samples,
                options.out,
                options.metric,
                options.filter,
                options.results,
            )
        )
    elif options.command == "group":
        from hermeval import harness

        try:
            found = harness.group(options.runs, options.allow_overlap)
        except ValueError as error:
            raise SystemExit(f"hermeval group: {error}") from None
        if options.json:
            print(json.dumps(found, indent=2))
        else:
            unit = "%" if found["metric"] in ("accuracy", "acc_norm") else ""
            for task in found["tasks"]:
                print(
                    f"{task['name']}: {100 * task['score']:.1f}{unit} on {task['items']}"
                )
            print(
                f"group: {100 * found['score']:.1f}{unit} (95% interval "
                f"{100 * found['interval_low']:.1f} to {100 * found['interval_high']:.1f}) "
                f"on {found['items']} questions, weighted by size; macro average "
                f"{100 * found['macro_average']:.1f}{unit}; "
                f"level: {found['level']}"
            )
    elif options.command == "fetch-dataset":
        from hermeval import harness

        found = harness.fetch_dataset(
            options.repository,
            options.revision,
            options.split,
            options.out,
            options.config,
        )
        print(
            f"wrote {found['rows']} rows to {options.out} from {', '.join(found['files'])}"
        )
        print("\nIn the spec:\n[dataset]")
        print(f'name = "{options.repository}"')
        print(f'split = "{options.split}"')
        where = f"{options.config}/" if options.config else ""
        print(
            f'source = "hf://{options.repository}@{options.revision}/{where}'
            f'{options.split}"  # {", ".join(found["files"])}'
        )
        print(f'sha256 = "{found["sha256"]}"')
        print(f'content_sha256 = "{found["content_sha256"]}"')
    elif options.command == "export-eee":
        from hermeval import harness

        print(
            harness.export_eee(
                options.run, options.out, options.developer, options.model_id
            )
        )
    elif options.command == "pin":
        from hermeval.spec import set_in_text

        path = Path(options.spec)
        checks = preflight.preflight(path)
        text = path.read_text()
        changed, held, listed = [], [], []
        for item in checks:
            if item.status == preflight.BLOCKED and item.apply and not options.accept:
                held.append(
                    f"not set: {item.name}: {item.message}\n  (a pin that no longer "
                    "matches; if the change is intended, run again with --accept)"
                )
                continue
            for table, key, value in item.apply:
                if preflight.is_setting(table, key) and not options.settings:
                    listed.append(f"[{table}] {key} = {value!r}")
                    continue
                text = set_in_text(text, table, key, value)
                changed.append(f"[{table}] {key} = {value!r}")
        for line in held:
            print(line)
        for line in changed:
            print(("would set " if options.dry_run else "set ") + line)
        if listed:
            print(
                "suggested settings, not set (they change the experiment; "
                "--settings sets them): " + "; ".join(listed)
            )
        if not (changed or held or listed):
            print("nothing to fill in: the checklist offers no values")
        elif not changed or options.dry_run:
            print(f"{path} was not written")
        if changed and not options.dry_run:
            path.write_text(text)
            checks = preflight.preflight(path)
            print("\n" + preflight.as_text(checks))
        if preflight.blocked(checks):
            sys.exit(1)
    elif options.command == "ui":
        from hermeval.ui import make_app

        try:
            import shiny
        except ImportError:
            sys.exit(
                "hermeval: the UI needs Shiny for Python. With Nix: nix run "
                "github:bharatsikka/hermeval#ui; with pip: pip install "
                '"hermeval[ui] @ git+https://github.com/bharatsikka/hermeval'
                '#subdirectory=pkg/python".'
            )
        from hermeval.ui._logic import read_or_new

        read_or_new(options.spec)  # a broken file is refused here, in one line
        print(f"hermeval UI for {options.spec}: http://127.0.0.1:{options.port}")
        shiny.run_app(
            make_app(options.spec),
            port=options.port,
            launch_browser=not options.no_browser,
        )
    elif options.command == "weights":
        if Path(options.file).is_dir():
            # The hash `check` and the manifest use for a model directory:
            # its weights, configuration and tokenizer files.
            print(f"sha256          {sha256_model_directory(options.file)}")
            everything = sha256_path(options.file)
            print(f"all files       {everything}  (the hash before 0.4.0)")
        else:
            print(f"sha256          {sha256_file(options.file)}")
            if gguf.is_gguf(options.file):
                hashes = gguf.weights_hashes(options.file)
                print(f"weights_sha256  {hashes['weights_sha256']}")
                if hashes["weights_sha256_padded"] != hashes["weights_sha256"]:
                    padded = hashes["weights_sha256_padded"]
                    print(f"padded          {padded}  (the hash of 0.1.3 to 0.3)")
                if hashes["weights_sha256_legacy"] != hashes["weights_sha256_padded"]:
                    # Only for a file with split.* keys; specs pinned with it
                    # by hermeval 0.1.2 or earlier still verify.
                    legacy = hashes["weights_sha256_legacy"]
                    print(f"legacy          {legacy}  (with the split.* keys)")
    elif options.command == "reference-server":
        from hermeval import reference

        reference.serve(
            options.model,
            options.served_name or Path(options.model).resolve().name.lower(),
            options.host,
            options.port,
            options.dtype,
            options.device,
        )
    elif options.command == "parity":
        from hermeval import parity

        _is_run(options.run)
        found = parity.compare(options.run, options.samples, options.metric)
        print(json.dumps(found, indent=2) if options.json else parity.as_text(found))
    elif options.command == "report":
        for run_path in options.runs:
            _is_run(run_path)
        render = {
            "markdown": report.table,
            "json": report.as_json,
            "csv": report.as_csv,
        }[options.format]
        if options.margin is not None and not 0 < options.margin < 100:
            raise SystemExit("hermeval: --margin is in points, above 0 and below 100")
        margin = None if options.margin is None else options.margin / 100
        print(
            render(options.runs, margin, options.adjust),
            end="" if options.format == "csv" else "\n",
        )
        if options.format == "markdown":
            print("\n" + guide.report_legend())
    else:
        spec = load_spec(options.spec)
        print(spec_hash(spec))
        for name in unpinned(spec):
            print(f"not pinned: {name}")


def _lock(name: str) -> Path:
    """A lock file's path; `core` is the core suite's, which hermeval ships
    (`core-1.0` the earlier version's), unless a file of that name is here (a
    folder of that name, as `--out core` makes, is not a lock)."""
    from hermeval import core

    version = core.version_of(name)
    if version is not None and not Path(name).is_file():
        return core.lock_path(version)
    return Path(name)


def _summary_line(summary: dict) -> str:
    """The run's outcome in one line, for the terminal."""

    def percent(value):
        return f"{100 * value:.1f}%" if isinstance(value, int | float) else "?"

    line = f"score {percent(summary.get('score'))}"
    if summary.get("interval_low") is not None:
        line += (
            f" (95% interval {percent(summary['interval_low'])} to "
            f"{percent(summary['interval_high'])})"
        )
    passes = summary.get("passes", 1)
    line += f" on {summary.get('items')} questions, {passes} pass{'es' if passes != 1 else ''}"
    if summary.get("level"):
        line += f"; level: {summary['level']}"
        if summary.get("level_reason"):
            line += f" ({summary['level_reason']})"
    else:
        line += f"; hermetic: {'yes' if summary.get('hermetic') else 'no'}"
    if summary.get("comparable") is False:
        line += "; not comparable (other data than the pin)"
    return line


def _is_run(path: str) -> None:
    """Refuse, with a hint, a path that is not a run's results directory."""
    folder = Path(path)
    if (folder / "manifest.json").is_file():
        return
    if not folder.exists():
        raise ValueError(f"{path} does not exist")
    inside = sorted(p.name for p in folder.iterdir() if (p / "manifest.json").is_file())
    if inside:
        example = " ".join(str(folder / name) for name in inside[:2])
        raise ValueError(
            f"{path} holds runs, but is not one; name the runs inside it, "
            f"for example: hermeval report {example}"
        )
    raise ValueError(
        f"{path} is not a run's results directory (it has no manifest.json)"
    )


if __name__ == "__main__":
    main()
