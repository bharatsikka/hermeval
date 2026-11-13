"""Command line: `python -m hermetic_eval run|report|hash`."""

import argparse

from hermetic_eval import report, runner
from hermetic_eval.spec import load_spec, spec_hash, unpinned


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="hermetic-eval")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a spec against its engine")
    run.add_argument("spec")
    run.add_argument("--out", default="results")
    run.add_argument("--timeout", type=float, default=600.0, help="seconds per item")

    table = commands.add_parser("report", help="compare runs; the first is baseline")
    table.add_argument("runs", nargs="+", help="result directories")

    hashing = commands.add_parser("hash", help="print a spec's hash")
    hashing.add_argument("spec")

    options = parser.parse_args(arguments)
    if options.command == "run":
        print(runner.run(options.spec, options.out, options.timeout))
    elif options.command == "report":
        print(report.table(options.runs))
    else:
        spec = load_spec(options.spec)
        print(spec_hash(spec))
        for name in unpinned(spec):
            print(f"not pinned: {name}")


if __name__ == "__main__":
    main()
