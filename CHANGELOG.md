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

## [0.8.2] - 2027-01-02

### Added

- A blog on the documentation site, with a first post for readers new to
  LLM evaluation: *Same student, same exam, different marks* (#196).

### Changed

- pyarrow 26.0.1 for `hermeval[hub]` and for the `uv` path that reads
  Parquet where hermeval's environment has no pyarrow (was 23.0.1) (#191).

### Fixed

- `hermeval run` says when a finished run it reuses was made by another
  version of hermeval, and refuses one scored by answer probability before
  0.8.0 unless `--resume-anyway`, as `hermeval suite core` already did; the
  check is now the runner's, so both commands share it (#181).
- The docs site's footer names the years up to the commit's
  (`2026-2027`); in 2027 it stayed at 2026 and the docs check failed (#194).
- `hermeval suite fetch core` and `suite verify core` use the shipped lock
  when the working directory has a folder named `core` (as `--out core`
  makes); before, they took that folder for the lock and failed (#182).
- On Arm Linux the processor is named, by its implementer and part codes
  (`Arm implementer 0x41 part 0xd49`), since its `/proc/cpuinfo` has no
  `model name`: `hermeval pin` records it, and CPU runs there can reach
  *hermetic*. Before, they stopped at *verified*, the checklist saying
  `[hardware]` does not name the processor. x86 and macOS names are
  unchanged (#186).
- On macOS, hermeval finds `sysctl`, `lsof` and `ps` at their fixed places
  when they are not on PATH, as in a Nix build, a launchd service or a
  minimal environment. Without them it found neither the processor nor
  the engine's process, and runs stopped at *verified* (#186).

## [0.8.1] - 2026-12-27

### Fixed

- The UI's screenshots are retaken with this version: the Suite tab shows
  core-1.1's six benchmarks. 0.8.0 shipped those of 0.7.0, with three
  (#170).
- The UI's Suite tab says when the results folder holds another version's
  run (core-1.0, from 0.7): running there adds core-1.1's tasks and
  replaces that summary, and core-1.0 runs from the command line
  (`--suite core-1.0`). It said "continue or repeat it". The benchmarks'
  labels are `core.LABELS`, beside the versions (#174).
- The parity check on pull requests covers core-1.1's tasks (Winogrande,
  TruthfulQA mc1 and mc2, against the harness, and core-1.0's ARC against
  the archived run), and runs when the code that tokenizes and scores
  choices changes (`task.py`, `engines.py`, `ports.py`, `runner.py`).
  `experiments/parity-core/run.sh` names core-1.0, which it is the
  experiment of, so data or a cache from before 0.8.0 no longer stops it
  (#172).
- `hermeval suite core` no longer reuses an earlier version's runs without
  saying so. Re-run into a results folder that 0.7.x filled, it reused
  the finished ARC-Challenge and MMLU runs: same spec, same folder, and a
  finished run's build was not checked. Those runs were scored with 0.7.x's
  tokenization of choices. The suite now names each run another version
  made, refuses those scored by answer probability before 0.8.0 unless
  `--resume-anyway`, and lists under `built_by` in `summary.json` (and in
  `summary.md` when there is more than one) the versions of hermeval whose
  answers each benchmark counts (#171). A run that records no version is
  refused too, as made by an unknown version, and the message says what to
  do in the UI as well (#180). If you have such a folder, re-run into a new
  `--out`.
- The docs describe the core suite as its six benchmarks, on PyPI too
  (`pkg/python/README.md`), and the README's "What we found" has
  core-1.1's parity results. Two claims are now as the parity results
  state them: the GPU sample covered Winogrande and MC1 (one pass,
  *verified*), and the 0.8.0 entry on tokenizing choices says the lone
  "▁" was seen in llama.cpp's Gemma 3 tokenizer, not yet measured in a
  scored run. `suite fetch` and `suite verify` name `core-1.0` as the
  other version (#173).

## [0.8.0] - 2026-12-27

### Added

- core-1.1 of the core suite: core-1.0 unchanged, with Winogrande (1,267
  questions) and TruthfulQA's MC1 and MC2 (817 each), by answer
  probability, with its parity report against lm-evaluation-harness
  ([the results](experiments/parity-core-1.1/RESULTS.md), #153, #154).
- Reviewed ports of lm-evaluation-harness's Python (`hermeval/ports.py`):
  Winogrande's `doc_to_text`, `doc_to_target` and `doc_to_choice`, and
  TruthfulQA's `process_results_mc2`. A port is used only for the harness
  file it was reviewed against, by its sha256, and the file is pinned with
  the task (`task.sha256`, `task.ported` in the manifest); any other
  `!function` is refused as before. `hermeval export-eee` writes mc2's
  score under the harness's name (`acc`, metric id `accuracy`), as Every
  Eval Ever's own lm-eval converter does.
- Harness tasks with multiple inputs (Winogrande): each choice is scored as
  the end of its own context, with the same continuation after each, as the
  harness scores it.
- `tools/suite_pins.py` pins a suite version's prompts from its locked
  data, and checks the pins it does not rewrite.

### Changed

- `hermeval suite core` runs core-1.1 by default, and `hermeval suite
  fetch core` fetches its data (Winogrande's and TruthfulQA's splits too),
  now that its parity report is in. core-1.0 is unchanged: `--suite
  core-1.0` runs it, and `hermeval suite fetch core-1.0` fetches its data.
  The UI's Suite tab offers all six benchmarks. Results written by earlier
  versions keep their suite's name (`core-1.0`) and still read.
- The docs say what *declared*, *verified* and *hermetic* will mean for
  agent runs, before any of it is built ([Agent runs](docs/background.md#agent-runs-planned), #136).
- HellaSwag is no longer planned for the core suite: its source repository
  is blocked by a DMCA notice and its data states no licence (#156). The
  roadmap lists the benchmarks planned for core-1.1 instead (#149).
- The reference engine (`hermeval reference-server`) sets
  `USE_HUB_KERNELS=NO`, overriding the environment, so transformers never
  downloads and runs kernels from the Hugging Face Hub, which hermeval
  neither pins nor records (#132).

### Fixed

- Multiple choice by probability tokenizes each choice as
  lm-evaluation-harness encodes a pair: the prompt and the choice together,
  keeping the tokens after the prompt's own. hermeval tokenized the choice
  alone, which gives the same tokens for byte-level BPE tokenizers (Qwen's,
  on which core-1.0's parity was shown) but not for every SentencePiece one:
  with llama.cpp's Gemma 3 tokenizer, a choice alone began with a lone "▁"
  token, so hermeval would have asked for other tokens than the harness.
  Choice log-probabilities, and so picks, can change on such models; no
  engine run has measured how much yet. A choice whose first token spans
  the join is recorded (`boundary_differs`). Found in the expert review of
  core-1.1.
  Mistral-7B-Instruct-v0.3's Hugging Face tokenizer gives the same tokens
  either way for choices that start with a space
  ([the core-1.1 parity results](experiments/parity-core-1.1/RESULTS.md)).
- `hermeval import-harness` and `hermeval parity` read a harness metric
  whose values are not all 0 or 1 (TruthfulQA mc2's acc) as a number per
  document (`graded`), not as verdicts at 0.5; parity then compares the
  values (largest and mean difference, a paired test) and counts the
  harness's NaN values apart.
- The checklist finds a local engine's process from `/proc` on Linux,
  without `lsof`, which containers often lack: there the engine's build
  was reported as not found, which kept a run below *hermetic*. hermeval's
  Nix shells include `lsof`, and the checklist says when it is missing.
- The reference engine's lock (`engines/transformers`) and the parity
  harness's move from transformers 5.20.2 to 5.25.1, which fixes
  GHSA-p9cj-vqc4-6qf6 (a model-pin bypass in `transformers serve`, which
  hermeval does not use). On an A40 (fp32, 40 questions twice) it gave
  the same answers, word for word, as 5.20.2; the parity workflow checks
  it on a CPU.
- vLLM's lock (`engines/vllm`) moves from vLLM 0.33.0 to 0.35.0, the
  first that allows transformers 5.25.1, so it gets the same fix.
  PyTorch stays 2.14.0. On an A40, 0.35.0 passed `hermeval check` and
  repeated its answers exactly, in bf16 and in batch-invariant mode; 76
  to 78 of 80 verdicts were those of 0.33.0's greedy runs (on an RTX
  4090, so the texts are not expected to match). SGLang's
  lock keeps transformers 5.19.0 until SGLang allows a fixed one.
- vLLM's lock moves from vLLM 0.35.0 to 0.36.0, which depends on
  meteorjson, Trail of Bits' fork of orjson 3.13.0 with fixes, in place
  of orjson; this closes the lock's four orjson alerts (#164).
  transformers stays 5.25.1. On an RTX 4090 (Mistral-7B-Instruct-v0.3,
  bf16), 0.36.0 gave the same log-probability, bit for bit, as 0.35.0 for
  every choice of 700 multiple-choice questions (Winogrande, TruthfulQA
  mc1, ARC-Challenge; `experiments/parity-core-1.1`). SGLang stays at 0.5.23: SGLang 1.0.1 makes
  the same move but requires Pillow below 13, which has more advisories
  than the 13.0.0 its lock has now (#131).

## [0.7.1] - 2026-12-19

### Changed

- The Nix flake builds Linux and Apple-silicon Macs from nixpkgs 26.11 (the
  input `nixpkgs-current`) and Intel Macs from nixpkgs 26.05 (the input
  `nixpkgs`), which 26.11 no longer supports; 26.05 moved to its latest
  commit. A flake that follows hermeval's nixpkgs for the overlay now
  follows `hermeval/nixpkgs-current`.
- hermeval's Python in the flake is nixpkgs' default: 3.14 (3.13 on Intel
  Macs), was 3.12. Everything it needs is ready-built in nixpkgs' binary
  cache for it, the browser UI included. With pip, Python 3.12 and later
  are still supported.
- The engines uv installs (vLLM, the reference engine) and the parity
  runs' harness are locked for Python 3.14, at the same package versions.
  SGLang stays on Python 3.12, as locked: a dependency it pins
  (outlines-core 0.1.26) has no package for later Pythons; the `.#sglang`
  shell gives uv Python 3.12.
- The shells bring llama.cpp build 12359 (nixpkgs calls it 1.0.0; the
  server reports `b12359-b1b770d`) and Ollama 0.40.17 (Intel Macs: build
  9190 and 0.40.3), and pyarrow everywhere except on Intel Macs, so
  `.#hub` is now the same as `.#ui`.
- On Apple-silicon Macs the flake builds llama.cpp on the machine: in
  nixpkgs 26.11 it fails one of its own tests there (the quantisation
  types chosen for a Qwen3.6-27B MXFP4 file), so the binary cache has no
  build. The flake skips that test alone.
- The quick start downloads its example spec from the release's tag, and
  the example no longer declares llama.cpp's version: `hermeval pin`
  writes the one the engine reports.
- Checked on an RTX 4090 with the new shells: llama.cpp build 12359,
  Ollama 0.40.17, vLLM on Python 3.14, SGLang and the reference engine
  each pass `hermeval check` and run at level *verified*. The reference
  engine and SGLang give the same answers, word for word, as in the
  November review; results written then still read.

### Added

- CI on ARM Linux (aarch64-linux), and a small parity workflow: hermeval's
  `suite core` against lm-evaluation-harness on the first question of
  every task for a pull request (the first 3 weekly), failing unless
  every prompt, verdict, pick, answer and log-probability agrees (`experiments/parity-core/check.py`).
- `llms.txt` on the documentation site
  (https://bharatsikka.github.io/hermeval/llms.txt), an index of the guides
  and the main commands for language models, and `AGENTS.md` in the
  repository, for coding agents working on hermeval; the consistency check
  keeps both in step with the guides, the commands and the flake.

### Fixed

- `hermeval pin --accept` now updates a declared engine version that no
  longer matches the one the engine reports (the shells' llama.cpp and
  Ollama are new in this release); without `--accept` it is listed and
  left as it is, as for any pin that no longer matches.

### Documentation

- A documentation site, https://bharatsikka.github.io/hermeval/: the
  README, every guide, the experiments' results, the changelog and an API
  reference from the docstrings, built by Sphinx (MyST, Furo) with `nix
  build .#docs`, checked by `nix flake check` (no warning allowed), and
  published to GitHub Pages from `main`. The README's badges, the
  package's PyPI links and the repository's homepage point to it.
- The Nix flake page (docs/nix.md): every app, shell and package, the
  overlay and the pinning; the consistency check fails if it names an
  output the flake does not have.

- The Zenodo DOI (10.5281/zenodo.24649029, all versions) in CITATION.cff,
  the README's BibTeX entry and a badge, with a PyPI badge.

## [0.7.0] - 2026-11-29

The first public release. hermeval runs a question set against an LLM
inference engine, records everything the score depends on, checks it
against what the engine reports, and compares runs answer by answer. With
it, `hermeval suite core` gives lm-evaluation-harness 0.4.13's verdict on
every question of GSM8K, ARC-Challenge and MMLU, on the CPU reference
engine. The status is beta: the spec format and output files may still
change before 1.0. Versions 0.1 to 0.6 were developed in a private
repository, in about two weeks, which is why the tag list is long.

### Fixed

From the CPU parity run of `suite core` against lm-evaluation-harness
0.4.13 (`experiments/parity-core/RESULTS.md`: every question of GSM8K,
ARC-Challenge and MMLU agrees, and every run is *hermetic*):

- `hermeval parity --metric acc_norm` set the harness's acc_norm verdict
  against hermeval's plain acc verdict and pick, so on ARC it reported 77.8%
  of verdicts agreeing where all 1,172 agree. It now compares hermeval's
  acc_norm verdict (`correct_norm`) and pick (`predicted_norm`), takes the
  harness's acc_norm pick as the most log-probability per character, as the
  harness does, and refuses a run that has no acc_norm verdicts. Scores were
  not affected: runs recorded the right acc_norm verdicts, and the suite
  summary reported them.
- `engines/transformers/uv.lock` still named hermeval 0.4.1, so `uv sync
  --locked` refused it. `tools/release.py` now keeps hermeval's version in
  that lock, and the flake's consistency check fails when the lock's version
  or hermeval's dependencies there differ from `pyproject.toml`.

From review 18 (of the parity run, the fix and the repository before it
goes public):

- `hermeval parity` on acc_norm divides each choice by the length hermeval
  scored it with, now recorded per choice (`characters`), so a task whose
  continuation is the label no longer shows false disagreements; a choice
  record without a length is left out of the picks rather than counted as
  a disagreement; and samples with acc_norm but no acc are told only what
  they can do.
- A dataset pinned by `content_sha256` alone (as `suite core` pins it) is
  no longer listed as unpinned in the manifest.
- The parity recipe (`experiments/parity-core/run.sh`) writes the reference
  server's version into each lane's engine spec, so it runs at any later
  release; `compare.py` also checks that both tools sent the same prompt
  (hermeval's `prompt.text_sha256` against the harness's `prompt_hash`):
  all 16,533 are the same.

From review 19 (the whole repository on launch day, and hermeval installed
with pip):

- Installed with pip in a virtual environment inside another project's
  repository, hermeval recorded that project's commit as its own
  `hermeval_revision`. It now reads git only in its own checkout, and
  otherwise records none; resuming a run then also compares
  `hermeval_version`, so an upgrade between two halves of a run is caught.
- The `reference` extra asks for `torch>=2.6` and `transformers>=5`, so pip
  refuses a platform without them (Intel Macs) instead of installing a pair
  that fails on import.
- The environment item tells a pip install what it is: its own environment
  is not pinned, *verified* is the most it can reach, and the fix is to run
  hermeval from its Nix flake. hermeval run from the Nix store outside the flake's shell or
  app (`nix shell`, `nix profile install`, an overlay) is told that instead.

### Added

- The Suite tab shows the last run saved in its results folder when the
  session has not run the suite yet, rather than nothing.
- hermeval on PyPI: `pip install hermeval`. The release workflow publishes
  each tagged version by trusted publishing; the package page, classifiers
  and project links are filled in.
- `examples/quickstart.toml`, the quick start's spec, which the README's
  quick start downloads; the consistency check keeps it equal to the usage
  guide's example.
- An issue template for a result that differs from lm-evaluation-harness.

### Changed

- CI (Linux) runs on every push to `main`, which the README's badge shows,
  and every Monday, as well as on pull requests; the macOS check runs on
  pull requests that change `flake.nix` or `flake.lock` and on release
  tags, as well as by hand.

### Documentation

- The parity results (`experiments/parity-core/RESULTS.md`) in the README
  (what it does, what we found, the documentation table), the core suite
  guide, the parity guide, Background's findings, the engines table (the
  reference engine tested live on a CPU, multiple choice by probability
  included), the plain-language introduction and the roadmap (phase A2
  done; CI re-checking a subset still to come).
- Wording that assumed a private repository removed from the usage guide,
  the development guide and the CI workflows.
- The reviews are described as what they are, reviews by an AI model run
  in separate sessions ([About the reviews](docs/background.md#about-the-reviews)),
  and "independent" is gone; the section also says that hermeval was
  developed with the help of AI models of the same kind.
- "pip or Nix?" in the install guide, linked from the README and the
  levels: both run every check; *hermetic* needs the Nix flake.
- The release script also moves the tag examples in the install and
  offline guides.
- The install guide and the roadmap say that a pip install reaches
  *verified* at most, because only Nix pins hermeval's own environment, and
  that accepting a locked pip environment is a known limitation that may
  be lifted.
- A contact address for conduct reports and security problems,
  contact.hermeval@proton.me (CODE_OF_CONDUCT.md, SECURITY.md).
- MMLU's MIT notice in NOTICE; the data licences in docs/licences.md (MMLU,
  ARC-Challenge, Qwen2.5-0.5B, and the archived answers on the data
  prereleases, each now with a `LICENCES.txt`).
- The parity headline in the README and the introduction says its scope
  (one model, the CPU reference engine, the harness's `local-completions`
  path); RESULTS.md says what it does not cover, which commit ran, and what
  the manifests' hardware means.
- The roadmap: phase B is next; 1.0's conditions written out (a
  compatibility policy, JSON Schemas, GPU parity); PyPI and a DOI with the
  first public release.
- The status line reads "beta", and the release script keeps the word.
- The README opens with the problem (engines move scores, mostly through
  undeclared defaults), then what hermeval does about it.
- The quick start's spec asks twice (`repeats = 2`), so that a newcomer's
  first run can reach *hermetic* from the Nix shell; about 10 to 20
  minutes on a laptop's CPU.
- The Suite screenshot shows the parity run's results instead of a
  two-question smoke run.

## [0.6.17] - 2026-11-27

### Fixed

From the seventeenth review, a GPU re-check of 0.6.16 on vLLM 0.33.0
and SGLang 0.5.23 (the start-token fixes held on both, for generation and
for multiple choice):

- SGLang with its radix cache on and its deterministic mode off gave
  answers that changed between repeats, even one request at a time, and
  the checklist said nothing before the run. It now warns (blocks with
  `determinism.required`), and the run stays below *hermetic*, unless SGLang
  runs with `--enable-deterministic-inference` or `--disable-radix-cache`
  (BB1).
- `nix develop .#sglang` no longer includes llama.cpp and Ollama, whose CUDA
  builds were a long download that SGLang does not use (BB2).
- A `prompt.text_sha256` left in a spec with `render = "engine"` is now
  caught by the spec check, with the fix, instead of failing when the run
  starts.

### Documentation

- docs/engines.md: install vLLM from `nix develop`, one engine at a time
  (two `uv sync` runs can time out on uv's cache lock), and start SGLang
  with `--enable-deterministic-inference` (BB3).

## [0.6.16] - 2026-11-25

### Fixed

From the sixteenth review, of 0.6.15 on llama-server, Ollama and
proxies written for the review:

- Multiple choice by probability scored a context whose template writes the
  start token with two (vLLM, SGLang), and 0.6.15 no longer warned about it
  on vLLM. The context is now scored with one, as generation is sent (AA1).
- The start-token measurement read any extra prompt tokens as a start
  token. A server that adds more than one of its own to every prompt (it
  templates completions, as Ollama's `/v1` does) is now refused for
  `render = "hermeval"` instead of passing (AA2).
- The checklist names Ollama as "Ollama" (AA4).

## [0.6.15] - 2026-11-25

### Fixed

From the fifteenth review, of vLLM 0.33.0 and SGLang 0.5.23 on an
RTX 4090 (`suite core` reached *hermetic* on both and agreed with
lm-evaluation-harness item by item):

- On SGLang, `render = "hermeval"` with a template that writes the start
  token (Mistral's `<s>`) gave every prompt two, and the run was rated
  *hermetic*. Whether SGLang adds its own is now measured from its prompt
  token counts; when it does, the text is sent without the template's, and
  when it cannot be measured the run stays below *hermetic* (Z1). The same
  measurement covers any other server run as `engine.name = "hosted"`
  (TGI, LMDeploy, a provider), which had no start-token check at all.
- On vLLM, the same prompt is sent as tokens with a single start token, as
  on llama.cpp, so `render = "hermeval"` reaches *hermetic* with any
  template. A `tokens_sha256` pinned with the doubled token no longer
  matches (Z2).
- With `render = "plain"` on an engine that reports no tokens (SGLang),
  `check` offers and verifies `text_sha256`, as `suite core` does (Z3).
- The engine's lock file is also found beside the environment its process
  runs from (`engines/<engine>/.venv`), for a spec kept outside the
  hermeval checkout (Z4).
- A second Ctrl-C while hermeval reports the stop no longer prints a
  traceback (Z5).

## [0.6.14] - 2026-11-24

### Fixed

From the fourteenth review, of Ollama and llama.cpp end to end (Qwen
reaches *hermetic* on both; Gemma 3 with a system prompt did not):

- Ollama's start token is measured, not assumed: two short probes, with and
  without it, compare Ollama's prompt token counts. Ollama 0.32 adds none
  to text that begins with one, so a Gemma 3 run through
  `render = "hermeval"` is no longer held below *hermetic* (Y1).
- With `render = "hermeval"` on llama.cpp, a prompt whose template writes
  the start token is sent as tokens with a single start token, rather than
  as text llama.cpp would give a second one (Y3).
- With `render = "engine"` on llama.cpp, the text llama.cpp builds is
  compared with the model's own chat template (where `local.model_path`
  gives it). A difference, such as llama.cpp b9190 dropping Gemma 3's
  system message, is reported and keeps the run from *hermetic* (Y2).
- An engine that answers at its address but not at `/models` is reported as
  such, with "add /v1 to the address", not as unreachable (Y4).
- The Model tab shows the hash field that fits the format, says that a
  hash is not a path, and its model-path tip says where Ollama keeps the
  file (Y5).
- Ctrl-C on the command line says it is stopping after the answers in
  flight. The hidden-defaults advice and docs/engines.md are corrected to
  match (Y6).

## [0.6.13] - 2026-11-23

### Fixed

From a first run on Ollama with Gemma 3 through the UI:

- The *hidden defaults* advice for Ollama gives the commands that make a
  copy of the model with `repeat_penalty 1.0`, and says that
  `render = "hermeval"` doubles the start token on Ollama for templates that
  write one, and that llama.cpp on the same file can pin the prompt.
- A chat template that reads a message's content as a list of parts
  (Gemma 3's, with a system message) renders: hermeval retries with the
  messages in that form.
- A hash field that holds something else, such as a model's path pasted
  into `model.sha256`, is refused, with where the path belongs.
- The UI clears the prompt hashes when who applies the chat template
  changes; they described the prompts as rendered before.
- From the thirteenth review: a task already answered shows
  "starting", not the previous task's count, while its checks run (X1).

### Documentation

- docs/engines.md: what Ollama can and cannot verify, and serving its model
  file with llama.cpp for *verified* or *hermetic*.

## [0.6.12] - 2026-11-22

### Fixed

From the twelfth review, which ran ARC and MMLU from the Suite tab on
the reference engine (MMLU matching the harness) and found Stop and resume
working:

- **Run** no longer starts while the suite is running (and the other way
  round): one job at a time on the engine, across both tabs (W1).
- The Suite tab: the data folder's path is shown as it is, not in
  capitals; the data list is checked again after **Fetch missing**; a
  missing split points to **Fetch missing**; a task already answered shows
  its stored answers, not "0 of ?"; and a **Seconds per answer, at most**
  field (`--timeout`) (W2).

## [0.6.11] - 2026-11-22

### Added

- The UI's **Suite** tab: `hermeval suite core` against the engine and
  model of the saved spec. It checks the data folder against the suite's
  lock, fetches what is missing, runs the chosen benchmarks with progress
  (task, answers) and **Stop**, and shows one score per benchmark. See
  docs/ui.md.

### Fixed

- `suite core` takes where answers stop and how long they may be from each
  task, not from the engine spec, which may be a whole spec for another
  task (as the UI's is).

## [0.6.10] - 2026-11-22

### Fixed

From the tenth review, which found a suite run reaching *verified*
and U1–U3, U5 and U6 fixed:

- The reference server's echo keeps the generated token when it is the end
  token (an entry with no text, as vLLM gives it). lm-evaluation-harness's
  `local-completions` reads a choice's log-probability as the echoed
  tokens minus the last one; without it, the harness cut the choice's own
  last token, and 80 of 200 ARC choices got a wrong log-probability through
  that path (V1). hermeval's own scoring was not affected.
- A `--limit N` run on the locked rows of a file that differs further on is
  *verified*, not only comparable: core-1.0 ships each prompt's text hash,
  one per row (`suites/core-1.0/prompts.rows/`, `local.prompt_rows_path`),
  and the first N prompts are checked against them (V2).
- `suite core --only` takes a comma-separated list as well as repeated
  flags (V3).

## [0.6.9] - 2026-11-22

### Fixed

From the ninth review, which found `suite core` agreeing with
lm-evaluation-harness 0.4.13 item for item on ARC-Challenge (50 of 50) and
MMLU (285 of 285) on a CPU:

- `run` hashes a model directory as `check` and `hermeval weights` do, by
  its weights, configuration and tokenizer files, so a download folder with
  a `.cache/` or `.git/` can be pinned and run (U1). A pin over every file
  (before 0.4.0) still runs.
- ARC-Challenge is reported under acc_norm as well as acc, in the suite's
  summary and its Every Eval Ever records (U3).
- The reference server takes a list of prompts in one request (texts or
  token lists), and with `echo` gives the prompt's log-probabilities before
  any generated token, as lm-evaluation-harness's `local-completions`
  reads them (U4).
- A suite run can be *verified* and *hermetic*: each core task's prompt
  text is pinned over its whole split (`suites/core-1.0/prompts.toml`), and
  `[prompt] text_sha256` is now checked for `render = "plain"` too (U2).
- A `--limit N` run whose first N rows are the locked rows starts without
  `--allow-mismatch` (`same-rows`), and is comparable on them (U5).
- `--fetch` downloads only the splits the chosen benchmarks need; data
  messages name the lock `core`; GSM8K is decoded greedily whatever the
  engine spec's temperature; Every Eval Ever records give the rows' content
  hash (U6).
- A truncated or foreign `.safetensors` file no longer stops the weights'
  precision being read.

## [0.6.8] - 2026-11-22

### Added

- `hermeval suite core ENGINE --data DIR`: the core suite, core-1.0 —
  GSM8K (5-shot), ARC-Challenge and MMLU (0-shot, 57 subjects as one
  group) with lm-evaluation-harness 0.4.13's task files, unchanged. hermeval
  ships the task files and a lock file pinning each split (source files,
  rows, content hash, each row's hash, licence), not the data. It checks
  the data offline, names the command that fetches what is missing
  (`--fetch` fetches it), writes and runs one spec per task resumably, and
  gives one score per benchmark with its level and comparability, plus
  Every Eval Ever records. It checks one task of each benchmark before
  running anything, so an engine that cannot score by answer probability
  (llama.cpp, Ollama) stops it at the start. See docs/suite.md.
- `suite fetch core` and `suite verify core`: the core suite's lock.
- `[local] rows_path`: each pinned row's hash. A run on other rows says
  which rows differ, in `check` and `run` as in `suite verify`; a partial
  run whose questions are the pinned rows is comparable on them
  (`dataset.rows_verified` in the manifest).

### Fixed

- JSON Lines with Unicode line separators (U+2028 and others, left as they
  are in the text) were split mid-row when read from the Hub, uv's pyarrow
  output or a few-shot file. GSM8K's train split has them.
- From the eighth review: a damaged Parquet file's message gives
  the error once, without the temporary path or a chopped traceback (T1);
  an old run resumed on another file with the pinned rows stays comparable
  (T2); a prompt-pin difference under `--allow-mismatch` no longer claims
  the rows as its only possible cause (T3).

## [0.6.7] - 2026-11-22

### Fixed

From the seventh review:

- `run --allow-mismatch` no longer stops on a prompt pin that changed
  because the rows did (only `check` had been relaxed): the difference is
  recorded in `not_comparable_because`, and the manifest's
  `prompts.pin_differs`.
- The UI's **Download it** replaces the spec's name and licence whenever
  the dataset is another one than the spec's, and empties the licence when
  the card gives none.
- An `unreadable` dataset in `suite verify` says whether pyarrow could not
  be had (with one convert command, into the data folder) or the file is
  damaged (with the fetch command); a damaged Parquet file is no longer
  blamed on pyarrow.
- Resuming a run from before 0.6.5, which recorded no content hash,
  compares its file hash instead of calling it other data than the pin.
- Adjusted p: Benjamini-Hochberg over the comparable comparisons only; a
  comparison with a run on other data has none.
- "1 row", not "1 rows", in `suite verify`'s row differences.

## [0.6.6] - 2026-11-22

### Fixed

From the sixth review:

- A stopped run no longer continues onto other rows: a change in the
  dataset's content since it started is refused like another engine or
  GPU, and `--resume-anyway` then marks the whole run not comparable.
  Stored answers whose question changed are asked again, so a run's
  answers never belong to other questions.
- The dataset size check counts rows as read (a JSON list on one line, a
  CSV answer over several lines), not lines. `[dataset] items` is a
  setting, so `pin` and **Fill them in** no longer change it.
- `suite verify`: a file that cannot be read is `unreadable`, which fails
  verify (it was `mismatch`), with a hint that works (the full path, and
  `--out` into the data folder, or `suite fetch` for several files).
  Without pyarrow, Parquet is read through uv, from uv's cache when
  offline, instead of being refused.
- `hermeval --offline harness` runs lm-evaluation-harness with
  `HF_HUB_OFFLINE`, `HF_DATASETS_OFFLINE` and `TRANSFORMERS_OFFLINE` set,
  and records that in its manifest. `HF_HUB_OFFLINE=1` counts as offline.
- The UI's dataset preview says why a file cannot be read, and reads it in
  the declared format.
- The UI's **Download it** fills in the licence from the dataset's card,
  replaces the name when the repository changes, and refuses gated
  datasets with a message.
- A run on other data than its pin says *not comparable* in its summary
  line and the UI's run panel; the report has a *Comparable* column, and
  gives no p for a comparison with such a run.
- `docs/offline.md` gives the command that finds the closure's bash on
  macOS, and the carried store's size (about 400 MB compressed).

### Added

- Row hashes: `suite lock` keeps each row's hash beside the lock file
  (`<lock>.rows/<name>.sha256`), and a `mismatch` says which rows differ
  (rows not in the lock and locked rows missing, with positions, or the
  same rows in another order).
- `suite verify` compares the source files' sha256 first: the Hub's own
  files are `ok`, with no need to read them.
- `hermeval check --allow-mismatch`. With `--allow-mismatch`, a prompt pin
  that no longer matches because the rows changed is not a second item to
  fix.
- `--offline` may come anywhere on the command line.
- `suite fetch` copies the lock file (and its row hashes) into `--out`.

## [0.6.5] - 2026-11-22

### Added

Datasets that stay the user's, and offline use (the roadmap's first
foundations, after the review's comments on it):

- `[dataset] content_sha256`: the rows' content hash (canonical JSON per
  row, in order), beside the file's `sha256`. The same rows in another file,
  format or escaping are accepted, with a note: the GSM8K test set from
  OpenAI's GitHub and from the Hub hash differently as files and identically
  as content. `check` offers both pins.
- Other rows than the pin stop a run; `hermeval run --allow-mismatch` runs
  it anyway, marked `comparable = false` in the manifest, at the *declared*
  level, and *not comparable* in the report. Never only a warning.
- Datasets in JSON, Parquet (with pyarrow) and CSV, read from a local path,
  besides JSON Lines (`[dataset] format`, else the extension), and
  `hermeval convert-dataset`.
- Lock files: `hermeval suite lock` pins a Hugging Face dataset (repository,
  commit, source files with size and sha256, rows, content hash, licence and
  obligations); `suite fetch` downloads and checks them, converting Parquet
  to JSON Lines at once; `suite verify` checks a folder with no network, in
  the layout `suite fetch` writes, the Hub's, or a Hugging Face cache, and
  names the command that fetches what is missing.
- `hermeval --offline` (or `HERMEVAL_OFFLINE=1`): any network use other
  than the engine's is an error.
- `docs/offline.md`: pinning by content, lock files, and carrying an
  evaluation to an air-gapped machine.
- `fetch-dataset` prints the content hash too.
- The UI's Dataset tab takes any of the formats, shows the file's format
  and both hashes (**Hash the file** fills both), and its preview reads
  every format; the Run tab has **Allow other data than the pinned
  content**, which runs with `--allow-mismatch`. The spec reference lists
  the formats and what each holds.
- The Dataset tab asks **Where is your dataset?** and shows only that
  choice's fields: **A file I already have** (the path, relative or
  absolute, with where it points and whether the file is there, and the
  format), or **Download it from the Hugging Face Hub** (repository, commit,
  configuration, split; **Download it** fetches one split once and fills in
  the path, both hashes and `dataset.source`). A spec downloaded from the Hub
  opens in that mode with its fields filled in.
- `nix run` (the command line and the UI) has uv, at the flake's Python, so
  Parquet datasets can be fetched without pyarrow there too.

### Added

- `docs/roadmap.md`: the plan towards a pinned core suite with parity
  against lm-evaluation-harness, datasets that stay the user's (pinned by
  their content, fetched only on request), offline use, and 1.0.

## [0.6.4] - 2026-11-22

### Fixed

After a fifth review (of 0.6.3):

- Multiple choice by letter matched a choice's text anywhere in the
  answer, so with choices 1, 6, 16 and 61 "The answer is 16." was no
  answer, and so was "The pronoun is they." with he, she, they. A choice's
  text is now matched as a whole word or number, and one contained in
  another named choice's text gives way to it; two separate choices named
  ("Paris or Rome") stay ambiguous.
- The `dev` shell found hermeval's source only when entered at the
  repository's root; it now finds the checkout from any folder in it.
- The UI's hint and tooltip for **Apply the settings** name what it covers
  (the scoring method, repeats, caches, concurrency), not only
  repeatability.

## [0.6.3] - 2026-11-21

### Fixed

After a fourth review (of 0.6.2):

- Multiple choice by letter credited an answer that opens with the article
  "A" and names another choice in words ("A tricky question. The capital
  is Rome.") to A, since 0.6.2. The "A" fallback now comes after the
  choice's text, and a table of 36 phrasings (four and ten labels, both
  directions of the "A" problem) guards the rule.
- `hermeval pin` and **Fill them in** still wrote two experiment choices
  as observations: the scoring method and the concurrency. `[scoring]`,
  `[batching]` and `prompt.render` are now settings, like `[settings]` and
  `[determinism]` (`pin --settings`, **Apply the settings**).
- `export-eee` on a run imported without the harness's results file gave
  hermeval's version as lm_eval's; it is "unknown".
- pyarrow 23.0.1 for `hermeval[hub]` and the `uv` path of
  `fetch-dataset`, after a security advisory on 23.0.0 (a use-after-free in
  reading Arrow IPC files with pre-buffering; hermeval reads Parquet only).
  nixpkgs' Linux shells keep 23.0.0 until nixpkgs moves.
- The engine-changed check of `hermeval harness` leaves out only the model
  list's `created`, so a configuration key named like a clock is still
  compared; `pin` says when it did not write the file.

## [0.6.2] - 2026-11-21

### Changed

After a third review (of 0.6.1):

- `hermeval pin` and the UI's **Fill them in** write only what hermeval
  observed (hashes, versions, hardware, the context length the engine
  reports). Suggested settings change the experiment: `pin` lists them,
  `pin --settings` writes them, and the UI applies them with **Apply the
  settings**. The *hidden defaults* warning for a missing temperature no
  longer offers a value (0.6.1's `pin` wrote `temperature = 0.0`).
- A run continued with `--resume-anyway` on another hermeval revision or
  environment lists that among its differences and keeps at most the
  *verified* level.

### Fixed

- `hermeval harness` reported `engine_changed_during_run` on every
  llama.cpp run (and would on vLLM): `/v1/models` gives `created` as the
  current time. Clocks are left out of the comparison.
- Multiple choice by letter read "A best describes it." and other phrasings
  with "A" before a verb outside a fixed list as no answer: when no other
  label stands alone, the "A" is the label.
- `export-eee` wrote the string "None" for what hermeval does not know (an
  imported run's model and engine): such fields are left out, and an
  imported run takes its model and evaluation library (lm_eval) from the
  harness's configuration.
- `hermeval group` accepted the same questions under two task names: runs
  that share questions are refused unless `--allow-overlap`.
- `hermeval fetch-dataset` read every file under a folder named after the
  split, and only the first page of the Hub's file list: only data files
  count, and every page is read. `hermeval[hub]` pins pyarrow 23.0.0, as
  the uv path does.
- The whole-file prompt pin cache keys on what the engine reports and the
  build it runs, not only the declared version.
- A streamed answer cut off three times stops the run with the question
  and pass it was, and says a resume asks it again.
- The UI's *declared* card says what it needs instead of "nothing blocks
  the run" beside a "to fix" mark.

## [0.6.1] - 2026-11-21

### Fixed

After a second review (of 0.6.0):

- A streamed answer cut off before the engine finished (no finish reason,
  no `[DONE]`; on Ollama, no `done`) was stored and scored as a finished
  one, which could show as answers changing between repeats, and a resume
  never asked it again. It is now asked again (twice at most, counted as
  `retries` and warned about in the report); if it is cut off every time,
  the run stops without storing it and a resume asks it again. Answers
  0.6.0 stored cut off are read as unanswered and asked again.
- `hermeval pin` and the UI's **Fill them in** overwrote a prompt pin that
  no longer matched, which defeated the pin. They now leave pins of
  blocking checks alone; `hermeval pin --accept` overwrites them, after
  listing what changed.
- Multiple choice by letter read "A is correct." (four labels) as no
  answer since 0.6.0: "A" and "I" are read as words only before a word
  that makes them one ("A good guess", "I believe"), not before a verb.
- The test over every pass changed with the number of passes on the same
  data: it is McNemar's exact test when every pass gave each question the
  same verdict (so it equals the single pass's), a sign-flip permutation
  test otherwise (Wilcoxon's for a mean). The interval over passes is
  Wilson's in the first case. The report adds *Its adjusted p*.
- A harness task's `fewshot_config` other than `sampler` was ignored: its
  `doc_to_text`, `doc_to_target`, `doc_to_choice`, `target_delimiter` and
  `fewshot_delimiter` are honoured, and any other key is refused. The
  checklist warns when the few-shot file is the dataset itself or shares
  rows with the questions, and the task check no longer says "zero-shot"
  for a few-shot task.
- `hermeval harness` blocks when the harness's `--model_args base_url` or
  `model` is not the engine the spec checks, and records the engine before
  and after the run (`engine_changed_during_run`).
- `hermeval import-harness --metric acc_norm` labelled the run `accuracy`;
  it is `acc_norm` (and not compared with an `acc` run), the metric and
  filter are in the run's directory name, and `export-eee` keeps the
  metric's own id.
- `hermeval group` pooled any runs: it refuses the same run or task twice
  and runs that differ in model, weights, engine or settings, gives
  Wilson's interval for a share right, and reports the lowest level.
- `hermeval fetch-dataset` joined every configuration's files and matched
  `train` to `train_sft`: the split is matched exactly, `--config` is
  required when several configurations have the split, the printed source
  names the configuration and files. Parquet is read with pyarrow, which
  hermeval's shells now have on Linux (from nixpkgs' binary cache) and the
  new `hub` shell has on Apple Silicon (Arrow built from source once);
  elsewhere (Intel Macs, where nixpkgs marks Arrow broken), with pyarrow
  23.0.0's wheel through `uv`.
- `[hardware] cpu` matched part of the name ("Apple M2" matched "Apple M2
  Pro"); it now matches the whole name, apart from spacing, case and a
  trailing "CPU @ ...GHz".
- ROUGE-L and BLEU read Lao, Khmer and Myanmar per character, and keep
  Thai combining marks with the character before them.
- A spec without a temperature now gets a *hidden defaults* warning (the
  engine's own applies; vLLM's from `generation_config.json`).
- vLLM's neutral top-k is −1, which every vLLM release accepts.
- The UI's scoring menu no longer calls `last_number` the default, the
  Compare tab no longer mentions command-line options, and the guide's
  steps say which inputs are checked.

### Added

- `hermeval export-eee --model-id`: the model's Hugging Face repository id.
- Whole-file prompt pins are cached, so `check` does not render a large
  dataset file again each time.

## [0.6.0] - 2026-11-21

### Added

- A logo: a sealed glass ampoule with a check mark, in the README, the
  UI's header and its browser tab, and the newcomers' guide
  (`docs/images/logo*.svg`, and `social-preview.png` for the repository's
  social preview).
- The UI shows the *start token* and *chat template* checks on the Prompt
  tab.
- Every request sends the neutral value of every sampling setting the
  engine takes (top-k, top-p, min-p, penalties, and on llama.cpp Mirostat,
  DRY, XTC and top-n-sigma) unless the spec declares it, so an engine has
  no default left to apply: a model's `generation_config.json` in vLLM, a
  sampler turned on by default. The manifest records what was sent
  (`settings_sent`). A setting declared under another engine's name
  (`repetition_penalty` on llama.cpp) blocks, since the engine would
  ignore it. Hosted services get only what the spec declares.
- `[scoring] metric` (and `[task] metric`): what the score, its interval
  and the paired tests are computed on: `accuracy`, `acc_norm`, `mean`
  (token F1, ROUGE-L) or `corpus_bleu`. Graded methods now report their
  mean (BLEU: corpus BLEU, as sacrebleu and the harness do) by default,
  with the share at the threshold beside it; continuous metrics are
  compared with Wilcoxon's signed-rank test and a paired bootstrap, corpus
  BLEU with a paired bootstrap. Runs scored by different metrics are not
  compared.
- The report's *Its p*: the paired test over every pass, on each
  question's mean over its passes; the equivalence test uses every pass
  when either run has several. `--adjust none` reports p unadjusted.
- *Hermetic* asks for evidence: on a CPU, the processor must be named
  (`[hardware] cpu`, and `cpu_features`, its instruction sets, compared
  exactly; every manifest records them and the number of logical
  processors); GPU names match by their last words (`A40` is no longer an
  `RTX A400`); the engine's build is verified as a container image by
  digest (`engine.image`, seen with docker or podman), an environment
  whose installed packages match hermeval's lock file, or, in hermeval's
  shell, that shell's own Nix build of llama.cpp or Ollama; and
  hermeval's environment counts as pinned only when hermeval runs from
  the Nix store, not from the environment variable alone.
- *Reproduced* spans hardware: two runs of the same spec apart from its
  `[hardware]` reproduce each other, and identical answers on different
  GPU models are reported as *reproduced on other hardware*, the strongest
  kind.
- Prompt pins over the whole dataset file: the value the checklist offers
  covers every question in the file, so the same pin verifies a run on
  its first part (`dataset.items`), such as a smoke test. A pin over only
  the questions used is accepted too, and a mismatch now names the
  questions as a possible cause.
- `hermeval pin SPEC`: writes every value the checklist offers into the
  spec, changing only those lines and keeping comments (the UI's **Fill
  them in** on the command line).
- Few-shot examples for lm-evaluation-harness task files, drawn as the
  harness draws them (its default sampler with seed 1234, or `first_n`)
  from `local.fewshot_path`.
- Around lm-evaluation-harness ([docs/harness.md](docs/harness.md)):
  `hermeval harness ENGINE -- lm_eval ...` checks the engine first and
  writes `hermeval-manifest.json` beside the harness's output;
  `hermeval import-harness` turns its samples into a run the report reads;
  `hermeval group` scores a group of tasks weighted by size;
  `hermeval fetch-dataset` downloads a Hugging Face split at a commit;
  `hermeval export-eee` writes a run in the Every Eval Ever schema.
- The UI offers the transformers reference engine and shows only the Task
  fields the chosen method uses; a new spec scores GSM8K as its study
  does (`gsm8k`).

### Changed

- The docs describe both rounds of GPU runs: `docs/background.md`'s
  findings table and scope, the plain-language guide's findings (batch
  sizes and request order are no longer described as untested), the
  checklist's hidden defaults in the usage guide, and the reference
  engine among the engines.
- The 28 UI screenshots in the README and `docs/ui.md` (light and dark)
  retaken from 0.5.0, so they show the logo in the header.
- The first experiment's laptop manifests give file paths under the home
  folder as `~/`.
- A share right gets Wilson's interval instead of a percentile bootstrap,
  which collapsed to a point at 0% and 100% and under-covered with few
  questions.
- The variance split between runs subtracts the part that within-run
  variation alone produces (and uses sample variances); earlier versions
  overstated the share between runs when runs had few passes. The
  uncorrected value is kept (`variance_between_runs_uncorrected`).
- The detectable difference is labelled as computed from the comparison's
  own discordance, after the runs.
- Corrected claims, after a review: the first GPU write-up and the
  README mark the vLLM results that had the hidden repetition penalty (the
  "batch-invariant vLLM 4.8 points lower" result is very probably the
  penalty); every "equivalent" says it means within ±5 points and why that
  margin was chosen; the docs no longer say the engine "cannot use its own"
  sampling settings; reference [3]'s 39% is cited from §4.2; reference [1]
  is cited at its version 4; the lm-evaluation-harness comparison in E7
  names the harness's server mode; `docs/parity.md` records E9's result;
  multiple choice by probability is documented on the reference engine
  (which runs on a CPU); the README's quick start points to a shell with
  the UI.
- The guide's opening says which inputs are checked and which declared,
  instead of claiming every input is checked.
- The UI's Compare tab reads the results again on **Refresh the list** (a
  run that finished is no longer shown as unfinished), opens on the newest
  finished run, and shows no answers side by side for a comparison it
  refuses; tooltips close when a tab changes or after a click; report
  captions are a short title with the explanation beneath; the model
  format menu no longer offers MLX, which no engine supports.

### Fixed

- ROUGE-L gave a perfect score to any answer in a script outside a-z
  (Chinese, Hindi, Arabic, Cyrillic), because neither side had words; it
  now reads words in any script (each character in scripts written
  without spaces, with Indic vowel signs kept in their words) and scores a
  side with no words 0, as rouge-score does. BLEU tokenizes the same way.
- Multiple choice by letter with ten labels (A-J) read "I believe it is B"
  as two labels; "I" and "A" followed by a lower-case word are now read as
  words.
- The Ctrl-C test with four requests in flight allows one request per slot
  sent while the signal is handled; on a busy CI machine two were, which
  failed the 0.5.0 release run once.

## [0.5.0] - 2026-11-20

### Added

- `check` warns (*hidden defaults*) when vLLM applies sampling defaults
  from the model's `generation_config.json`: unless vLLM is started with
  `--generation-config vllm`, it applies them to every request that does
  not give them, and Qwen2.5's repetition penalty cost up to 4.2 points in
  the review's GPU runs. The option is read from vLLM's command line
  (recorded as `engine_process.generation_config`), or from `engine.flags`
  when that cannot be read; the file from `local.model_path`. At
  temperature 0 only a repetition penalty is reported.
- `check` warns (*start token*) when prompts start with the same token
  twice: a chat template that writes a start token, sent as finished text
  to an engine that adds its own (llama.cpp and Ollama with Mistral's and
  DeepSeek's templates in the review's GPU runs). Seen in the tokens on
  llama.cpp and vLLM; inferred from the template on Ollama. The manifest's
  `prompts.repeated_start_tokens` counts such prompts. Both items keep a
  run below *hermetic*.
- `repetition_penalty`, vLLM's and SGLang's name for the penalty, is a
  known setting.
- The report's note on runs from different hardware, `check`'s hardware
  fix and the guide say how far answers moved between GPUs in the review's
  runs; `docs/outputs.md` has a section on it, including vLLM in bf16
  differing between two machines with the same GPU.

- The review's GPU specs pin the prompts' tokens for the engines that
  tokenize, as `hermeval check` reported them on the RTX 4090, and the
  reference engine's version 0.4.1.
- The review's E7 GPU case and E9 as specs (`specs/e7-errors`,
  `specs/e9-parity`) with `run-e7-e9.sh`, which runs hermeval and
  lm-evaluation-harness 0.4.13 against the same vLLM server, and the
  harness's MMLU elementary mathematics task files with its licence.
- Six greedy vLLM specs for the review (`--generation-config vllm`):
  vLLM had applied the repetition penalty in Qwen2.5's
  `generation_config.json` to every earlier run, which the other engines
  did not. E9's prompt tokens are pinned from the RTX 4090.
- The review's E8 specs (prompt format against engine) and
  `run-e7-e8.sh`, which checks honest specs against misconfigured engines
  and runs lm-evaluation-harness against each (E7's remaining cases).
- The review's GPU results (`experiments/review-gpu/RESULTS.md`): every
  run's manifest and summary, the comparison reports and
  `make-reports.sh`; the answers and engine logs are attached to a
  release. `run-e7-e8.sh` sends Ollama text prompts, as the run did.
- `experiments/review-gpu/run.sh`, which starts each spec's engine, checks
  and runs it, and the Ollama Modelfiles for Mistral and DeepSeek.
- A security policy (`SECURITY.md`), code owners, issue and pull request
  templates, Dependabot for the workflows' actions, CodeQL scanning (when
  the repository is public), and a gitleaks configuration.
- `tests/nix/cli.sh` checks, through the installed command, the level
  `check` prints, that `report` refuses an unfinished run, that extracted
  answers of different kinds are not compared, and `report --margin`.
- `engines/transformers/`: the reference engine's locked environment
  (hermeval with PyTorch 2.14.0 and transformers 5.20.2, the versions
  vLLM's lock uses), so its *engine build* can be identified.
- `experiments/review-gpu/pin-hashes.py`: computes on the machine the
  hashes the GPU plan's specs leave to fill in (GGUF weights, model
  directories, prompt text) into `pins.json`, which `make-specs.py` reads.

### Changed

- An option in `engine.flags` that the engine contradicts now stops the
  run (it was a warning that kept the run below *hermetic*): either the
  spec is wrong or the engine is not running as it says. The same for a
  deterministic mode vLLM's environment shows off, and for vLLM's
  `--generation-config` when its command line says otherwise.
- The run shells list GNU coreutils, which the experiments' scripts use
  (`realpath -s`), rather than relying on it being on the path.
- CI uses fewer of the private repository's minutes: it runs on pull
  requests that are not drafts, not again on the merge to `main`; macOS runs
  by hand (for flake changes and before a release); Dependabot opens one
  pull request a month for the workflows' actions.
- Every spec in the review's GPU plan asks each question at least twice,
  so every run can reach the hermetic level; `make-specs.py` refuses fewer.
  Fourteen specs that asked once now ask twice, and a new spec, `p5`, runs
  Ollama on the RTX 4090 as the partner of the A40's Ollama run.
- The GPU plan adds controls: `m5` and `d5` run llama.cpp on Mistral and
  DeepSeek with one start token instead of two, and `7b-x-vllm-*` run vLLM
  at 7B on the A40 beside the 7B fp32 reference. The README lists every
  change made after the runs began, and why.
- The GPU plan's second architecture is an A40 (Ampere, 48 GB) instead of
  an A100: the same architecture, in stock, a quarter of the price, and
  enough memory for the 7B model in fp32. Its specs pin `gpu = "A40"`.

### Fixed

- `hermeval parity` counted unmatched hermeval items wrongly (−1) when
  the dataset holds the same item twice, as MMLU elementary mathematics
  does; each harness document now takes the next answer to an identical
  item.
- `run-e7-e9.sh`'s install line names lm-evaluation-harness's `hf` extra,
  which its task files need.
- *engine build* no longer reports vLLM, SGLang or the reference engine
  as running "from the Nix store" when their uv environment's Python links
  to a Python from the store (as on a GPU machine in hermeval's shell):
  that pinned only the interpreter. The environment the process was
  started from (argv[0]) is compared with the lock file's; a Python engine
  counts as from the Nix store only when started from it.
- `check` no longer stops with a traceback when llama.cpp's `/props` has
  null where a model's settings go (llama-server started without a model).
- The Ctrl-C tests reset SIGINT to its default in the process they start,
  so they pass when the tests themselves run with SIGINT ignored (as under
  `nohup` or as a background job), which made them fail in a Nix build on a
  rented GPU machine.

## [0.4.1] - 2026-11-18

### Changed

- UI: the Checklist tab is arranged by level. Four cards, Declared,
  Verified, Hermetic and Reproduced, show where the run stands (green
  reached, yellow next, red blocked, grey later); below them each level
  lists what it needs, with items that need attention in full and items
  already in order as small chips.
- The README is shorter: what hermeval does, installing, a quick start,
  the levels, what we found and an index of the documentation. Its other
  sections moved, unchanged, into new pages: `docs/install.md`,
  `docs/usage.md` (features in detail, the quick start in full, the command
  line, the spec file, outputs), `docs/engines.md`, `docs/background.md`
  (the studies, our findings, what is verified, the recommendations,
  related tools, references) and `docs/development.md`.
- The committed GPU reports (`experiments/feasibility/reports/`) are made
  again with hermeval 0.4.0, from the same answers: the new columns, the
  same numbers.

## [0.4.0] - 2026-11-18

Report columns and JSON fields change in this version, hence 0.4.0.
Results written by earlier versions still read.

### Added

- `prompt.date`: the date a chat template sees when it prints one into
  the prompt (Llama 3's does). Without it the date was the day of the
  run, so the prompt, and a pinned `text_sha256`, changed every day; the
  checklist now says so and offers today's date to pin, and the manifest
  records the date used.
- A reproduction of six 1.5B GPU runs on a second RTX 4090 from the 0.3.0
  tag, in `experiments/feasibility/GPU-RESULTS.md`: five setups gave
  byte-identical answers, and batching without a deterministic mode the
  same disagreement rate. Manifests and summaries in
  `results/rtx4090-repro/`; answers and logs attached to the v0.3.0
  release.
- UI screenshots in the README and `docs/ui.md` retaken from 0.3.3, with the
  Start here and Task tabs.
- `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`.
- README: a table of what is verified against the engine, what is only
  declared or recorded, and what is not covered; a comparison with what
  lm-evaluation-harness, Inspect, HELM, lighteval and OpenCompass record.
- Report: the score over every pass, with a bootstrap interval that
  resamples questions with their passes; the difference over every pass
  likewise.
- Report: *Detectable difference*, the smallest difference a paired test on
  the questions would find with 80% power; `hermeval report --margin POINTS`
  tests equivalence within a margin (two one-sided tests, 90% interval).
- Report: repeat agreement per pair of repeats beside the existing *changed
  in any repeat* (which grows with the number of repeats), with the number
  of repeats; *verdicts differ* across all runs per pair of runs likewise.
- Report: each run's own verdict changes between repeats beside its
  differences from the baseline; raw agreement beside kappa; 95% intervals
  for where answers part and for the log-probability error; the family the
  Benjamini-Hochberg correction is over (`p_adjustment` in JSON).
- Report: throughput, answer tokens per second of wall-clock time, which
  counts answers produced in parallel. Each answer now records when it
  arrived (`finished_at`).
- Levels: a run is *declared*, *verified*, *hermetic* or *reproduced*.
  `hermeval check` ends with the level and what the next one needs; the
  manifest records `level`, the summary the level the finished run keeps,
  and `hermeval report` awards *reproduced* to hermetic runs of one spec on
  different machines with byte-identical answers. The UI's status box and
  `hermeval guide` explain them.
- `[hardware]`: an optional pin of the GPU, their number, the driver and
  the processor; a different machine stops the run. The report notes runs
  whose hardware differs from the baseline's.
- Checks that verify what used to be declared: SGLang's deterministic mode
  from `/server_info`; vLLM's batch-invariant mode from the engine
  process's environment (Linux, same machine); the engine's build from the
  process on the endpoint's port (the Nix store, or hermeval's lock file);
  the weights' precision from the model file; SGLang's compute precision
  and attention kernels. Each item the checklist accepts says whether it
  was verified or declared (`basis`).
- Manifests record a random identifier of the installation (kept in
  hermeval's cache; nothing about the machine goes into it), the machine's
  memory and the model's storage, the engine's process, and the weights'
  precision.
- The engine-process checks (finding the engine with `lsof`, reading
  `VLLM_BATCH_INVARIANT` from `/proc`) are tested against fakes only so
  far; their first run on real engines is part of the next GPU session.
- `[determinism] order`: the questions in the file's order (the default)
  or shuffled with `order_seed`, the same in every pass; the manifest
  records the order's hash and the requests in flight (`order`).
- Few-shot examples for tasks defined in `[scoring]`: `prompt.fewshot`
  examples from `local.fewshot_path`, pinned by `prompt.fewshot_sha256`,
  as chat turns or written out in plain text; the checklist warns when an
  example is also a question asked.
- `hermeval parity RUN SAMPLES`: a run against lm-evaluation-harness's
  `--log_samples` output for the same task, question by question (items
  matched by their hash), and `docs/parity.md`, the procedure.
- Report: *Variance between runs*, the share of the verdicts' variation
  that differs between runs rather than within each run's repeats.
- vLLM runs record the prefix cache's counters at the end as well as at
  the start (`prefix_cache_at_end` in `summary.json`).
- A reference engine: `hermeval reference-server MODEL` serves a model
  directory with Hugging Face transformers, one request at a time,
  greedily, in fp32 by default, on vLLM's routes, and says its precision
  and device at `/reference/info`, which the checklist verifies. Specs use
  `engine.name = "transformers"`; `pip install "hermeval[reference]"` adds
  PyTorch and transformers. Tested against a fake model so far.
- `experiments/review-gpu/`: the plan for the GPU runs a review of the
  first ones asked for (precision, the reference engine, Mistral-7B-Instruct-v0.3 and a
  reasoning model, batch invariance, request order, a second GPU
  architecture, misconfigurations caught, parity with
  lm-evaluation-harness), with hypotheses and decision rules written
  before the runs, costs from Runpod's prices, and 41 specs. Not run yet.

### Changed

- The reference engine uses PyTorch's deterministic algorithms without
  exceptions (an operation that has none stops it with an error) and sets
  `CUBLAS_WORKSPACE_CONFIG`; the README says it is designed to repeat and
  has not yet run on a GPU, instead of "always", and that its lock file
  is made at the first GPU session.
- GPU-RESULTS says its runs were hermetic in 0.3's sense (dataset and
  weights verified), shown as *inputs verified (0.3)*, and would be
  *declared* by 0.4.0's levels since no prompt was pinned; its reports
  were made with 0.3 and are to be remade with 0.4.0.
- The Quick start's time: about 5 to 10 minutes on a laptop CPU.
- `docs/licences.md` no longer lists HellaSwag as MIT: neither its card
  nor its repository states a licence. The GPU plan lists the SHA-256
  Mistral publishes for each weights file, to check before conversion,
  and notes that DeepSeek-R1-Distill-Qwen-7B is fine-tuned from
  Qwen2.5-Math-7B (Apache-2.0).
- Only models and data that are not gated and are licensed for commercial
  use, in the experiments and examples (CONTRIBUTING, `docs/licences.md`):
  the GPU plan uses Mistral-7B-Instruct-v0.3 (Apache-2.0) instead of Llama
  3.1 8B, which is gated behind Meta's licence, and MMLU (MIT) instead of
  ARC (CC-BY-SA) for the parity run and the parity guide's example.
- The option that continues a stopped run on a different setup is now
  described as such everywhere: in the UI, **Continue a run started on
  another setup** (it was "another hermeval build"), and in
  `--resume-anyway`'s help, since a resume is refused for a changed engine
  configuration, weights or GPUs too, not only another build.
- The Quick start and the UI's starting spec: 20 questions, one pass,
  no token probabilities and the "step by step" prompt (the README's
  example also uses the `gsm8k` scorer), with the time it takes on a
  laptop, and a path from a clone while the repository is private.
- The checklist warns about several requests in flight on llama.cpp,
  Ollama and hosted services too (GPU run 04 changed 5% of answers that
  way), not only on vLLM and SGLang.
- *Tokens per second* is *Tokens per second, per answer*; `summary.json`
  adds `wall_seconds`, the time the run took, beside `seconds_total`, the
  sum of the answers' latencies.
- The GPU write-up's inaccuracies, from a review of the repository: the
  vLLM prefix cache changed 54.6% of answer texts (14.2% is the extracted
  answers); the log-probability error is a root mean square; the
  deterministic modes cost 8 to 11% per answer at 7B; Ollama's reload
  cost 20.9 against 4.4 seconds per answer (17.2 and 3.0 were first
  tokens); batch-invariant vLLM against llama.cpp (p = 0.025 before
  correction) is reported, with the family each adjusted p is over. The
  two deliberate mismatches' outputs, from the pod's log, are in
  `experiments/feasibility/mismatches/`.
- The GGUF weights hash counts each tensor's exact bytes, from its type
  and shape, so padding between tensors and bytes after the last one do
  not change it. The previous hash (`weights_sha256_padded`) and the
  legacy one still verify.
- A model directory's hash covers its weights, configuration and
  tokenizer files only, not caches, READMEs or `.git`; the previous
  all-files hash (`sha256_all_files`) still verifies.
- The precision item names a GGUF file by its file type (Q4_K_M, not the
  commonest tensor type), with each tensor type's share of the bytes.
- For a dataset named GSM8K whose spec names no scoring method, the
  checklist suggests `gsm8k`. The default stays `last_number`, so a spec
  written before keeps its meaning under the same hash.
- The *speed* warning no longer quotes RTX 4090 figures as if they held
  everywhere.
- `hermeval` with no command prints the help and exits with status 0.
- The documentation's claims, corrected after a review against the papers
  hermeval builds on: one meaning of *hermetic* in the README,
  `docs/explained.md` and `docs/outputs.md`; the weights check described as
  hashing the file the engine reports; findings from the papers attributed
  to the right paper and section, with their scope (the 16.6-point gap
  mostly from Ollama's defaults; the 39% as a ratio of variances in small
  models; the 9% in bf16); our GPU findings with their scope (one GPU type,
  one model family, bf16 against fp16 on the faster engines), the
  repetition penalty's 3 points as not significant on 500 questions, score
  differences as not distinguishable rather than equal, and the
  deterministic modes as giving identical repeats, with speed and batch
  invariance not measured.
- Report: *Larger than the baseline interval's width* (and
  `exceeds_interval_width`) is replaced by *Interval excludes 0*: the old
  column compared a paired difference with the full width of an unpaired
  interval, a test too strict to mean anything. The comparison is split
  into a table about the score and one about answers and verdicts.
- Report: pass@k is left out for runs whose passes give identical verdicts,
  and labelled as measuring nondeterminism at temperature 0.
- Manifests record paths relative to the spec's folder, or with `~` for
  the home folder, instead of absolute paths that name it (the weights
  file the engine reports, the chat template's source, the engine's lock
  file and executable).
- *Hermetic* now means the hermetic level, which needs the prompt pinned,
  the hardware pinned, the engine's build identified and repeats that
  agree. What it meant before (the dataset and weights verified) is close
  to the new *verified*. Manifests from earlier versions keep their value
  and the report labels it "(0.3)". The checklist's last line is now
  `level: ...` instead of `hermetic: yes/no`.

### Fixed

- *Reproduced* was described as "on another machine" whenever the
  installation ids differed, which another cache folder on the same
  machine also gives. The report now says *on another machine* only when
  the manifests record different hardware (GPU model or driver, processor,
  memory) and *on another installation (same hardware type)* otherwise,
  with both runs' hardware beside it.
- On macOS, the *engine build* check read the engine's executable with
  `ps`, which gives only its name, so an engine from the Nix store looked
  unpinned and *hermetic* could not be reached. It now reads the full path
  from `lsof`.
- The weights check also compares llama.cpp's reported size with the
  file's tensor bytes, which tells two quantisations of one model apart.
- `check` promised *hermetic* to a spec with one repeat, which can only
  finish *verified*. *Hermetic* now needs 2 repeats or more, as a
  checklist item (*repeats*) with its fix.
- Throughput and `wall_seconds` counted the pause between a stop and a
  continuation; they now count only the time some request was in flight.
- The refusal to continue a run still named the override for hermeval
  builds only; it now says *Continue a run started on another setup*.
- The *token detail* item no longer tells every spec to record token
  probabilities, which the Quick start advises against on a CPU; it says
  how to, as information.
- llama.cpp started with one slot (`-np 1`) queues requests rather than
  batching them, so several in flight no longer give a repeatability
  warning there.
- Ctrl-C did not stop a run: every question of a pass had been queued, so
  the engine kept answering for the rest of the pass (minutes to hours),
  those answers were thrown away, and a traceback followed. Questions are
  now sent at most `batching.concurrency` at a time; Ctrl-C sends nothing
  more, keeps the answers in flight, and says in one line how many answers
  were kept and how to continue (exit status 130).
- Continuing a stopped run checked only hermeval's build. It now also
  compares the engine's version and configuration, the weights served,
  the GPUs and driver, and CUDA with the run's manifest, and refuses on
  any difference unless `--resume-anyway`, which records the differences.
- UI: the Compare tab said "No runs found" while its menus already listed
  runs; it now asks for a baseline.
- The report measured an unfinished run as if it were complete (a run
  stopped at 14 of 20 questions showed "Items 14"). It now takes the
  questions and passes the spec asks for from the manifest: a run with no
  complete pass is refused, with how far it got, and a run with missing
  passes is marked unfinished in a warning and in the JSON (`finished`,
  `expected_passes`).
- *Answers differ* compared values of different kinds (a verdict against
  a number, a letter against an index), giving 95% where every text was
  the same. It is now *Extracted answers differ*, computed only between
  runs that score the same way and record the value ("–" otherwise, with
  the reason), beside a new *Texts differ*. The report warns when runs
  read different dataset files or score answers differently.
- The weights check could verify the wrong model: when the engine reported
  a relative path (`-m model.gguf`, as the Quick start had it), hermeval
  hashed a file of that name in its own folder, and with a remote engine a
  local file at the same path. Now a relative path or a remote engine
  leaves the weights unverified, with the fix, and what llama.cpp and
  Ollama say of the model they serve (parameters, vocabulary, width,
  trained context) must agree with the file hashed, or the run is
  refused. The Quick start starts llama.cpp with an absolute path.
- UI: the Compare tab's introduction showed `hermeval report` with its
  backticks; text in backticks in a tab's introduction or hint is now shown
  as code.
- A test of stopping a run depended on timing and could fail on a fast
  machine.

## [0.3.3] - 2026-11-17

### Fixed

- UI: the (i) beside the Hermetic verdict sat on a line of its own; the
  Start here tab's paragraphs had no space between them.

## [0.3.2] - 2026-11-17

### Added

- Start here, for new users: `hermeval guide` (the steps from engine to
  comparison, what *hermetic* means and does not mean, why a run repeats
  its questions, how to read a comparison), the same text as a **Start
  here** tab that a new spec opens on in the UI, an (i) beside the UI's
  Hermetic verdict, and a short "how to read this" under `hermeval
  report`'s Markdown and at the top of the Compare tab. `hermeval` with no
  command prints the help, which points to the guide.

### Fixed

- The manifest's `repository.dirty` counted untracked files, so a run's
  own results (written inside the repository) marked every later run's
  checkout as dirty although no tracked file had changed; the GPU runs
  of 0.2.0 and the reproduction from 0.3.0 record `dirty: true` for this
  reason only. It now counts changes to tracked files only, as does the
  `-dirty` suffix of `hermeval_revision` when hermeval runs from a
  checkout.

## [0.3.1] - 2026-11-17

### Fixed

- UI: a run that had just started could show "-0 s" as its time, and
  "0 of 0 answers" while the prompts were still being prepared; it now
  says it is starting.
- UI: the Dataset tab said an answer is right when its last number equals
  the number after `####`, which holds only for the number methods; how an
  answer is scored is set on the Task tab.

### Changed

- UI: for multiple choice, the dataset preview shows each item's choices.

## [0.3.0] - 2026-11-17

### Added

- Tasks: `[scoring] method` takes `exact_match` (with `normalise` and
  `ignore`), `regex` (`pattern`, `match`), `token_f1`,
  `rouge_l` and `bleu` (graded from 0 to 1, right from `threshold`; the
  report gives the mean), `multiple_choice` (the model writes a letter;
  choices from `choices_field` or `choice_fields`, put into the prompt with
  `{choices}`), and `choice_logprob`: multiple choice by the log-probability
  of each choice, as lm-evaluation-harness scores MMLU, ARC and HellaSwag,
  with acc and acc_norm. It runs on vLLM (completions with `echo`) and
  SGLang (`/generate` with `return_logprob`), is refused with the reason on
  llama.cpp, Ollama and hosted services, and stores each choice's tokens
  and log-probabilities; the report compares runs choice by choice. Tested
  live on vLLM 0.33.0 and SGLang 0.5.23 (`experiments/mc-live/`).
- lm-evaluation-harness task files as the task: `[task]` with
  `local.task_path`, pinned by `task.sha256` (with any file it includes),
  name and version checked against the file. Supported: multiple choice by
  probability (acc, acc_norm) and generate-until with exact match and its
  options, regex filters and generation settings (compared with
  `[settings]`). Refused with the reason: `!function`, few-shot examples
  (unless `task.num_fewshot = 0`), other metrics, filters, output types and
  keys. The harness is not a dependency; PyYAML (MIT) reads the files.
- `[dataset] licence`, recorded with the run; the checklist warns when it
  is missing or does not allow commercial use (*dataset licence*).
- `prompt.render = "plain"`: the prompt is sent as text with no chat
  template, as the harness does for a base model.
- The UI has a Task tab for all of this, and the Dataset tab a licence
  field.

### Changed

- The report leaves out the token-level table when no run generated text
  (multiple choice by probability), instead of a row of dashes.

## [0.2.0] - 2026-11-17

### Added

- The checklist compares `engine.flags` with how the engine says it was
  started: llama.cpp's `/props` (context per slot, number of slots), vLLM's
  `/v1/models` and `/metrics` (context, KV cache settings including prefix
  caching), and every option SGLang's `/server_info` reports. A
  contradiction is a warning (*engine flags*). `settings.context_length` is
  checked against the engine's context: less room than declared stops the
  run, more is a warning (*context length*). The manifest records what the
  engine reported under `engine_configuration`, with vLLM's prefix-cache
  counters and SGLang's launch command.
- vLLM's prefix cache, on by default, is a repeatability warning like
  llama.cpp's `cache_prompt` (blocked with `determinism.required`): read
  from vLLM's `/metrics`, or, when that cannot be read, assumed on unless
  `engine.flags` has `--no-enable-prefix-caching`.
- A *speed* warning when `settings.logprobs` is on with llama.cpp or Ollama:
  llama.cpp build 9190 generated 8.5 instead of 164 tokens per second with
  it on an RTX 4090.
- `hermeval weights` accepts a model directory and prints its hash, the one
  `hermeval check` compares with `model.sha256` for vLLM and SGLang.
- `hermeval run --resume-anyway`, and in the UI **Continue a run another
  hermeval build started**: see Changed.

- `nix develop .#sglang` (Linux): the `gpu` shell plus NVIDIA's CUDA 13.0
  compiler, for the kernels SGLang compiles when it starts.

- GPU results: 30 runs on an RTX 4090 with Qwen2.5 1.5B and 7B, 500 GSM8K
  questions, llama.cpp, Ollama, vLLM and SGLang, written up in
  `experiments/feasibility/GPU-RESULTS.md` with a report per comparison
  (`experiments/feasibility/reports/`, made by `make-gpu-reports.sh`). Each
  run's manifest and summary are committed; the answers and the engines'
  logs are attached to the release. The README's Background and
  `docs/explained.md` summarise the findings. The runs made before the
  engine-configuration and resume changes below lack the manifest's
  `engine_configuration` field and record the older weights hash.
- `tests/nix/cli.sh` checks every stored result, including those committed
  without their answers.

- README: a "Related tools" section (lm-evaluation-harness, HELM, Inspect,
  lighteval, OpenCompass) and what hermeval adds to them.

- `nix develop .#gpu` (Linux): llama.cpp and Ollama built with CUDA, from
  the NixOS CUDA cache, which `tools/install-nix.sh` now trusts.
- The GPU experiment's specs have hermeval apply the chat template, record
  token probabilities and stream answers.

### Changed

- The GGUF weights hash (`weights_sha256`) leaves out the `split.no`,
  `split.count` and `split.tensors.count` keys, so a merged split GGUF file
  and Ollama's copy of it (which drops them) have the same hash. The hash
  hermeval 0.1.2 computed is kept as `weights_sha256_legacy`: a declared
  `weights_sha256` verifies when it matches either, so specs pinned before
  still verify, and the manifest records which matched (`model.matched`).
  For a file without split keys the two are the same.
- A stopped run continues only with the hermeval revision and environment
  recorded in its manifest; otherwise `hermeval run` refuses, naming both.
  `--resume-anyway` continues regardless and records it in the manifest
  (`resumed_anyway`).

### Fixed

- `hermeval run` rendered every prompt twice, once for the checklist and
  once for the run; it now reuses the checklist's prompts when the spec and
  dataset are unchanged, and still refuses whatever `hermeval check` blocks.
- SGLang's weights were never verified: real SGLang gives only the served
  name as `root` in `/v1/models`. hermeval now reads the directory SGLang
  loaded from its `/get_model_info`.

## [0.1.2] - 2026-11-15

### Added

- The spec is validated: unknown tables and keys are refused with the
  nearest known name suggested ("Did you mean temperature?"), values of the
  wrong type or out of range are refused, and `engine.name` must be one of
  the engines hermeval supports. A setting hermeval does not know is sent
  to the engine as before, with a warning.
- A full spec reference in docs/outputs.md: every key, its type and
  meaning, the dataset format, and what "hermetic" means.
- `determinism.required = true` now stops a run whose settings would make
  answers unrepeatable, instead of only warning.
- `hermeval check` warns when `dataset.items` is larger than the dataset.
- `hermeval run` prints the score and interval when it finishes, and says
  when every answer was already stored.
- Each manifest records what the checklist left open (`checklist`).
- The README's quick start says where to get a small model and GSM8K.

### Changed

- `hermeval run` goes through the whole checklist first and refuses to
  start while anything is blocked, as `hermeval check` does. Before, a wrong
  engine version or model name blocked `check` but not `run`.
- `dataset.items = 0` is refused (leave it out to use every question); the
  UI starts new specs with the first 20 questions.
- The hermetic verdict lists what is still open beside it and says when the
  answers may not repeat.
- `nix run` (both apps) counts as hermeval's pinned environment, like
  `nix develop`.

### Fixed

- The UI showed "Internal Server Error" for a spec that is not valid TOML;
  it now refuses it at start in one line, and a page reload says what is
  wrong.
- The UI saved "-c 4096 -np 1" as how the engine was started without being
  told; it is now only an example in the field.
- Saving from the UI dropped a hand-written file's comments silently; the
  file is now copied to `.bak` first, with a notice. Specs with nested
  tables can be saved.
- `hermeval report` on a folder of runs, and commands given a missing file,
  printed raw `Errno` messages; they now say what to do.
- The installation docs and error messages gave `pip install
  'hermeval[ui]'`, which cannot work while hermeval is not on PyPI.
- A prompt hash mismatch now says how to update the hash if the change is
  intended; the README's example spec no longer has placeholder hashes that
  block the checklist.
- Small corrections: the scores table shows %, "1 prompt renders", the Run
  tab no longer says "so far" after a run, long questions in the side-by-side
  view end with "...", and docs/outputs.md (when the across-runs measures
  appear, which engines accept token probabilities, the pass@k row).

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

[Unreleased]: https://github.com/bharatsikka/hermeval/compare/v0.8.2...HEAD
[0.8.2]: https://github.com/bharatsikka/hermeval/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/bharatsikka/hermeval/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/bharatsikka/hermeval/compare/v0.7.1...v0.8.0
[0.7.1]: https://github.com/bharatsikka/hermeval/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/bharatsikka/hermeval/compare/v0.6.17...v0.7.0
[0.6.17]: https://github.com/bharatsikka/hermeval/compare/v0.6.16...v0.6.17
[0.6.16]: https://github.com/bharatsikka/hermeval/compare/v0.6.15...v0.6.16
[0.6.15]: https://github.com/bharatsikka/hermeval/compare/v0.6.14...v0.6.15
[0.6.14]: https://github.com/bharatsikka/hermeval/compare/v0.6.13...v0.6.14
[0.6.13]: https://github.com/bharatsikka/hermeval/compare/v0.6.12...v0.6.13
[0.6.12]: https://github.com/bharatsikka/hermeval/compare/v0.6.11...v0.6.12
[0.6.11]: https://github.com/bharatsikka/hermeval/compare/v0.6.10...v0.6.11
[0.6.10]: https://github.com/bharatsikka/hermeval/compare/v0.6.9...v0.6.10
[0.6.9]: https://github.com/bharatsikka/hermeval/compare/v0.6.8...v0.6.9
[0.6.8]: https://github.com/bharatsikka/hermeval/compare/v0.6.7...v0.6.8
[0.6.7]: https://github.com/bharatsikka/hermeval/compare/v0.6.6...v0.6.7
[0.6.6]: https://github.com/bharatsikka/hermeval/compare/v0.6.5...v0.6.6
[0.6.5]: https://github.com/bharatsikka/hermeval/compare/v0.6.4...v0.6.5
[0.6.4]: https://github.com/bharatsikka/hermeval/compare/v0.6.3...v0.6.4
[0.6.3]: https://github.com/bharatsikka/hermeval/compare/v0.6.2...v0.6.3
[0.6.2]: https://github.com/bharatsikka/hermeval/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/bharatsikka/hermeval/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/bharatsikka/hermeval/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/bharatsikka/hermeval/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/bharatsikka/hermeval/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/bharatsikka/hermeval/compare/v0.3.3...v0.4.0
[0.3.3]: https://github.com/bharatsikka/hermeval/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/bharatsikka/hermeval/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/bharatsikka/hermeval/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/bharatsikka/hermeval/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/bharatsikka/hermeval/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/bharatsikka/hermeval/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/bharatsikka/hermeval/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/bharatsikka/hermeval/releases/tag/v0.1.0
