"""Command line: `hermeval run|check|report|hash|weights`."""

import argparse
import json
import sys
import urllib.error

from hermeval import gguf, report, runner
from hermeval.spec import load_spec, sha256_file, spec_hash, unpinned


def main(arguments: list[str] | None = None) -> None:
    """Run a command; a problem the user can fix is one line, not a traceback."""
    try:
        _main(arguments)
    except urllib.error.URLError as error:
        sys.exit(f"hermeval: cannot reach the engine ({error.reason}); is it running?")
    except (ValueError, FileNotFoundError, TimeoutError) as error:
        sys.exit(f"hermeval: {error}")


def _main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="hermeval")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a spec against its engine")
    run.add_argument("spec")
    run.add_argument("--out", default="results")
    run.add_argument("--timeout", type=float, default=600.0, help="seconds per item")

    check = commands.add_parser(
        "check", help="is this spec hermetic on the engine now running?"
    )
    check.add_argument("spec")

    weights = commands.add_parser("weights", help="print a model file's hashes")
    weights.add_argument("file")

    table = commands.add_parser("report", help="compare runs; the first is baseline")
    table.add_argument("runs", nargs="+", help="result directories")

    hashing = commands.add_parser("hash", help="print a spec's hash")
    hashing.add_argument("spec")

    options = parser.parse_args(arguments)
    if options.command == "run":
        print(runner.run(options.spec, options.out, options.timeout))
    elif options.command == "check":
        record = runner.prepare(options.spec)["manifest"]
        print(f"hermetic: {'yes' if record['hermetic'] else 'no'}")
        for name in record["unpinned"]:
            print(f"not pinned: {name}")
        print(json.dumps({k: record[k] for k in ("model", "prompts")}, indent=2))
    elif options.command == "weights":
        print(f"sha256          {sha256_file(options.file)}")
        if gguf.is_gguf(options.file):
            print(f"weights_sha256  {gguf.weights_hash(options.file)}")
    elif options.command == "report":
        print(report.table(options.runs))
    else:
        spec = load_spec(options.spec)
        print(spec_hash(spec))
        for name in unpinned(spec):
            print(f"not pinned: {name}")


if __name__ == "__main__":
    main()
