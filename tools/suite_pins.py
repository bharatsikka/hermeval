# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Pin a version of the core suite's prompts, from its locked data.

    python3 tools/suite_pins.py 1.1 --data DIR

DIR holds the version's data (`hermeval suite fetch core-1.1 --out DIR`).
For each task, the prompt text of every row (`render = "plain"`) is hashed
as `hermeval suite core` will send it, and written to the version's
`prompts.rows/<task>.sha256`, with their combined hash in `prompts.toml`.

A task already pinned is checked, not rewritten: a pin that would change
stops the tool, since results are compared against the pins and they
change only with a new suite version. Run it in hermeval's dev shell
(`nix develop .#dev`), where the source is on PYTHONPATH.
"""

import argparse
import sys
import tempfile
from pathlib import Path

from hermeval import core, runner, suite
from hermeval.spec import load_spec, sha256_text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("version", choices=sorted(core.VERSIONS))
    parser.add_argument("--data", required=True, type=Path)
    options = parser.parse_args()
    version = options.version
    lock = core.lock_path(version)
    verdicts = suite.verify(lock, options.data)
    if suite.failed(verdicts) or any(v.status == "missing" for v in verdicts):
        for v in verdicts:
            if v.status not in ("ok", "same-content"):
                print(f"{v.status:15} {v.name}: {v.message}", file=sys.stderr)
        return 1
    _, entries = suite.read_lock(lock)
    by_name = {e.name: e for e in entries}
    pins = core.prompt_pins(version)
    engine = {
        "local": {"endpoint": "http://127.0.0.1:1/v1"},
        "engine": {"name": "vllm"},
        "model": {"name": "any"},
    }
    changed = []
    with tempfile.TemporaryDirectory() as scratch:
        for task in core.tasks(version):
            path = Path(scratch) / f"{task.name}.toml"
            spec = core.spec_for(task, engine, Path(scratch), options.data, by_name)
            spec["prompt"].pop("text_sha256", None)
            spec["local"].pop("prompt_rows_path", None)
            path.write_text(core.dump(spec))
            loaded = load_spec(path)
            rows = runner.load_items(Path(loaded["local"]["dataset_path"]), None, None)
            hashes = runner.plain_text_hashes(loaded, path, rows)
            combined = sha256_text("\n".join(hashes))
            if task.name in pins:
                if pins[task.name] != combined:
                    changed.append(task.name)
                continue
            rows_file = core.prompt_rows_file(task.name, version)
            rows_file.parent.mkdir(exist_ok=True)
            rows_file.write_text("\n".join(hashes) + "\n")
            pins[task.name] = combined
            print(f"pinned {task.name}: {len(hashes)} prompts, {combined}")
    if changed:
        print(
            f"these pins would change, and were not rewritten: {', '.join(changed)}",
            file=sys.stderr,
        )
        return 1
    header = [
        line
        for line in (core.directory(version) / "prompts.toml").read_text().splitlines()
        if line.startswith("#")
    ]
    names = [t.name for t in core.tasks(version)]
    body = [f'{name} = "{pins[name]}"' for name in names]
    (core.directory(version) / "prompts.toml").write_text(
        "\n".join(header + body) + "\n"
    )
    print(f"every pin of core-{version} matches its data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
