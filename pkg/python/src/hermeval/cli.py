# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Command line: `hermeval run|check|ui|report|hash|weights`."""

import argparse
import http.client
import json
import sys
import tomllib
import urllib.error

from hermeval import gguf, preflight, report, runner
from hermeval.spec import load_spec, sha256_file, spec_hash, unpinned


def main(arguments: list[str] | None = None) -> None:
    """Run a command; a problem the user can fix is one line, not a traceback."""
    try:
        _main(arguments)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()[:300]
        sys.exit(
            f"hermeval: the engine answered {error.code} {error.reason}"
            + (f": {detail}" if detail else "")
        )
    except urllib.error.URLError as error:
        sys.exit(f"hermeval: cannot reach the engine ({error.reason}); is it running?")
    except runner.Stopped as error:
        sys.exit(f"hermeval: {error}")
    except (http.client.HTTPException, ConnectionError) as error:
        sys.exit(
            f"hermeval: the connection to the engine failed ({type(error).__name__}: "
            f"{error}); the answers so far are kept, so running again continues"
        )
    except (ValueError, OSError, tomllib.TOMLDecodeError) as error:
        sys.exit(f"hermeval: {error}")


def _main(arguments: list[str] | None = None) -> None:
    from hermeval import __version__

    parser = argparse.ArgumentParser(
        prog="hermeval",
        description="Hermetic LLM evaluation: pin, check, run and compare evaluations.",
    )
    parser.add_argument(
        "--version", action="version", version=f"hermeval {__version__}"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a spec against its engine")
    run.add_argument("spec", help="the spec file (TOML)")
    run.add_argument(
        "--out", default="results", help="directory for results (default: results)"
    )
    run.add_argument("--timeout", type=float, default=600.0, help="seconds per item")

    check = commands.add_parser(
        "check", help="is this spec hermetic on the engine now running?"
    )
    check.add_argument("spec", help="the spec file (TOML)")
    check.add_argument("--json", action="store_true", help="the checklist as JSON")

    browser = commands.add_parser("ui", help="build and check a spec in the browser")
    browser.add_argument("spec", help="the spec file to edit; created if missing")
    browser.add_argument("--port", type=int, default=8765, help="default: 8765")
    browser.add_argument(
        "--no-browser", action="store_true", help="do not open a browser window"
    )

    weights = commands.add_parser("weights", help="print a model file's hashes")
    weights.add_argument("file", help="a model file (GGUF or any other)")

    table = commands.add_parser("report", help="compare runs; the first is baseline")
    table.add_argument("runs", nargs="+", help="result directories")
    table.add_argument(
        "--format",
        choices=["markdown", "json", "csv"],
        default="markdown",
        help="markdown to read, json or csv for other programs",
    )

    hashing = commands.add_parser("hash", help="print a spec's hash")
    hashing.add_argument("spec", help="the spec file (TOML)")

    options = parser.parse_args(arguments)
    if options.command == "run":

        def show(stored: int, total: int, record: dict) -> None:
            mark = "right" if record["correct"] else "wrong"
            print(
                f"{stored}/{total}  {mark}  {record['seconds']:.1f}s",
                file=sys.stderr,
                flush=True,
            )

        print(runner.run(options.spec, options.out, options.timeout, show))
    elif options.command == "check":
        checks = preflight.preflight(options.spec)
        if options.json:
            print(json.dumps(preflight.as_json(checks), indent=2))
        else:
            print(preflight.as_text(checks))
        if preflight.blocked(checks):
            sys.exit(1)
    elif options.command == "ui":
        from hermeval.ui import make_app

        try:
            import shiny
        except ImportError:
            sys.exit(
                "hermeval: the UI needs Shiny for Python. With Nix, use "
                "github:bharatsikka/hermeval#with-ui; with pip, "
                "pip install 'hermeval[ui]'."
            )
        print(f"hermeval UI for {options.spec}: http://127.0.0.1:{options.port}")
        shiny.run_app(
            make_app(options.spec),
            port=options.port,
            launch_browser=not options.no_browser,
        )
    elif options.command == "weights":
        print(f"sha256          {sha256_file(options.file)}")
        if gguf.is_gguf(options.file):
            print(f"weights_sha256  {gguf.weights_hash(options.file)}")
    elif options.command == "report":
        render = {
            "markdown": report.table,
            "json": report.as_json,
            "csv": report.as_csv,
        }[options.format]
        print(render(options.runs), end="" if options.format == "csv" else "\n")
    else:
        spec = load_spec(options.spec)
        print(spec_hash(spec))
        for name in unpinned(spec):
            print(f"not pinned: {name}")


if __name__ == "__main__":
    main()
