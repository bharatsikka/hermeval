# Working on hermeval

Instructions for coding agents (and people) changing hermeval's own code.
To *use* hermeval in another project, read the
[README](README.md) and [Using hermeval](docs/usage.md) instead; the docs
site's index for language models is
https://bharatsikka.github.io/hermeval/llms.txt.

## Layout

| Path | Contents |
|---|---|
| `pkg/python/src/hermeval/` | the package: `cli.py` (the command line), `spec.py` (the spec file and its schema), `preflight.py` (the checklist), `engines.py` (talking to engines), `runner.py`, `report.py`, `stats.py`, `suite.py`, `core.py` (the core suite), `ports.py` (reviewed ports of the harness's Python), `harness.py`, `ui/` (the Shiny UI) |
| `pkg/python/tests/` | the Python tests (pytest) |
| `tests/nix/` | `cli.sh` (the installed command, as a user runs it) and `consistency.py` (versions, links, locks and pages that must agree) |
| `engines/` | uv projects and lock files for vLLM, SGLang and the transformers reference engine |
| `docs/` | the guides; `site/` is the Sphinx configuration of the docs site |
| `experiments/` | specs, results and write-ups of experiments; results here are data, not code |
| `tools/release.py` | sets the version everywhere and dates the changelog |
| `flake.nix` | packages, shells, apps, the overlay and every check |

## Commands

```sh
nix develop .#dev          # Python with the dependencies, pytest, ruff; the source on PYTHONPATH
cd pkg/python && pytest    # the Python tests, while working
ruff check . && ruff format --check .
nix flake check -L         # everything CI runs; run it before opening a pull request
nix build .#docs           # the docs site in ./result (warnings fail the build)
```

`nix flake check` copies only files git knows about: `git add` a new file
before running it, and do not edit files while it runs.

## Rules

- Changes reach `main` only through pull requests, from a branch. Enable
  the hook that refuses direct pushes: `git config core.hooksPath .githooks`.
- Every source file (`.py`, `.nix`, `.sh`, `.css`) starts with the SPDX
  header the others carry (`SPDX-License-Identifier: Apache-2.0`).
- A change users will notice gets a line under `## [Unreleased]` in
  `CHANGELOG.md` (Added, Changed or Fixed). Update the docs the change
  touches; a new guide in `docs/` needs a line in `site/index.md`, and
  in `site/extra/llms.txt`, or the checks fail.
- Add tests for what you change, including the ways it can fail. Results
  written by earlier versions must still read, in every report format.
- A new spec key is refused when misspelt (add it to `SCHEMA` in
  `spec.py`) and documented in `docs/outputs.md`'s spec reference; the
  `consistency` check enforces both.
- *Verified* means compared with what the engine or a file reports. Never
  describe something the user declares and hermeval does not check as
  verified.
- Models and datasets in tests, examples and experiments are openly
  downloadable (no gated models) and licensed for commercial use
  (Apache-2.0, MIT, BSD, CC-BY); see `CONTRIBUTING.md`.

## Generated files: do not edit by hand

- **The version** (`pyproject.toml`, `__init__.py`, `CITATION.cff`, the
  README, the tag pins in the docs, the transformers lock): only through
  `python3 tools/release.py <version>`, in a release pull request
  ([Releasing](docs/releasing.md)).
- **`engines/*/uv.lock`**: re-lock with the uv of the flake's Linux shell
  (`nix develop`, then `uv lock` in the engine's folder), which keeps the
  lock's format; `uv lock --upgrade-package <name>` to move one package.
  vLLM and the reference engine are locked for Python 3.14, SGLang for
  3.12 (its `.#sglang` shell gives uv that Python).
- **`pkg/python/src/hermeval/suites/core-*/`** (core-1.0, core-1.1): each
  version's pinned data (its lock and `.rows` hashes, `prompts.toml`,
  `prompts.rows/`) and lm-evaluation-harness 0.4.13's task files (and, for
  ported tasks, the harness's Python beside them), shipped unchanged.
  Results are compared against these pins, so they change only with a new
  suite version, never in place. A new version's prompt pins come from
  `tools/suite_pins.py`, which also checks the ones it carries over.
- **`pkg/python/src/hermeval/ports.py`**: a port is keyed by the sha256 of
  the harness file it was reviewed against; a new harness version needs a
  new review, never a changed hash.
- **`flake.lock`**: `nix flake lock` or `nix flake update`.
- **`docs/images/ui-*.png`**: screenshots of the UI, retaken together when
  the UI changes.
