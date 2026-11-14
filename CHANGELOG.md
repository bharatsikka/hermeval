# Changelog

All notable changes to hermeval are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and hermeval uses
[semantic versioning](https://semver.org/): while the version starts with 0,
a new minor version (0.x.0) may change the spec format, the output files or
the command line; a new patch version (0.x.y) only fixes and adds without
breaking anything.

Every run's manifest records the version (`hermeval_version`) and the exact
commit (`hermeval_revision`), so a result can always be traced to the code
that produced it.

## [Unreleased]

## [0.1.1] - 2026-11-15

### Added

- `nix run github:bharatsikka/hermeval#ui` starts the browser UI directly,
  on `run.toml` or a spec named after `--`; `nix run` alone is the command
  line.
- `hermeval --help` lists the commands with examples, and every command's
  `--help` says what it does.

### Changed

- `hermeval ui` edits `run.toml` when no spec is named.
- Without the UI installed, `hermeval ui` points to `nix run
  github:bharatsikka/hermeval#ui`.

## [0.1.0] - 2026-11-15

The first version of hermeval: everything so far.

### Added

- **Specs**: one TOML file declares an evaluation; its hash identifies the
  declared inputs.
- **Verification**: the weights the engine loaded are hashed (an
  order-independent hash for GGUF files, so the same weights match across
  engines), and checked with the dataset and prompt hashes before a run.
- **Preflight checklist** (`hermeval check`), with the fix for each problem
  and the values it observed, including hidden engine defaults such as
  Ollama's repetition penalty.
- **Prompt control**: the rendered prompt hashed as tokens, and
  `render = "hermeval"`, which applies the model's own chat template in
  hermeval and sends finished text.
- **Repeatability**: repeats and seeds, prompt-cache and cold-start controls,
  batching as an input, the engines' deterministic modes.
- **Recording**: every answer with the engine's full reply and token
  probabilities, the extracted value and verdict, token counts, timing
  (streamed: time to first token and between tokens), and who answered;
  what the engine reports about itself; hardware; the environment.
- **Analysis** (`hermeval report`): bootstrap intervals, paired tests,
  disagreement, token-level divergence, log-probability drift, length error,
  Cohen's kappa, pass@k, the measures across runs of reference 2; Markdown,
  JSON or CSV.
- **Engines**: llama.cpp, Ollama, vLLM, SGLang, and OpenAI-compatible hosted
  services and routers.
- **Browser UI** (`hermeval ui`): builds and checks a spec, runs it (with
  stop and resume), compares runs answer by answer; tooltips throughout;
  light and dark.
- **Nix**: the package, the package with the UI, shells with the engines, an
  overlay; hash-locked installs for vLLM and SGLang.
- **Documentation**: the README, a plain-language guide, the UI guide, what a
  run records, licences, citation.
- **Checks**: about 140 Python tests and Nix checks for the installed
  command, every stored result, the shells, consistency, licences and the
  citation; CI on Linux, and on macOS when the flake changes.

[Unreleased]: https://github.com/bharatsikka/hermeval/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/bharatsikka/hermeval/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/bharatsikka/hermeval/releases/tag/v0.1.0
