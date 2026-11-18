# hermeval

[![CI](https://github.com/bharatsikka/hermeval/actions/workflows/ci.yml/badge.svg)](https://github.com/bharatsikka/hermeval/actions/workflows/ci.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pkg/python/pyproject.toml)
[![Nix flake](https://img.shields.io/badge/nix-flake-5277C3.svg?logo=nixos&logoColor=white)](flake.nix)

**Hermetic LLM evaluation.** hermeval runs a question set against an LLM
inference engine and records what the result depends on: the weights, the
engine and its version, the dataset, the sampling settings, the prompt as
the model receives it, the hardware and the software environment are
declared in a spec or recorded from the machine, and stored with every
answer. Where the engine can report it (the weights file it loaded, the
rendered prompt, its default settings, how it was started), hermeval checks
the declaration against the engine before the first question and refuses to
run on a mismatch. Runs can then be compared answer by answer and token by
token. [What is verified](#what-is-verified-and-what-is-only-declared)
lists which inputs are checked, which are only declared, and which are not
covered.

Published studies show that the choice of inference engine can move
benchmark scores by up to 16.6 points, most of it from engine defaults no
one had declared [1]. hermeval applies the build-system notion of
hermeticity to LLM evaluation: it implements most of the reporting
recommended by Pape et al. (2026) [1] and related work, and verifies the
parts that engines expose against what the engine reports, rather than
relying on what the user declares.

> **New to LLM evaluation?** [hermeval, explained simply](docs/explained.md)
> introduces evaluations, why scores move between setups, and what hermeval
> does about it, without assuming technical background.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-7-checklist-review-dark.png">
  <img alt="The hermeval UI: a checklist of what the run depends on, with the fix for each problem" src="docs/images/ui-7-checklist-review.png">
</picture>

## Features

- **Declarative specs.** One TOML file describes an evaluation; its hash
  identifies the declared inputs. Write it by hand or in the browser UI,
  which can also run it (with stop and resume) and compare runs answer by
  answer.
- **Verification, not trust.** The weights file the engine reports it
  *loaded* is hashed (an order-independent hash for GGUF, so the same GGUF
  weights match across llama.cpp and Ollama), and checked with the dataset
  and prompt hashes before any question is sent.
- **Preflight checklist.** `hermeval check` reports every problem with its
  fix: an engine not running, a hash mismatch, a hidden engine default
  (such as Ollama's repetition penalty), settings that make answers
  unrepeatable (including vLLM's prefix cache), and declared engine options
  that contradict what the engine reports about how it was started.
- **Prompt control.** The rendered prompt is hashed as tokens, or with
  `render = "hermeval"` the model's own chat template is applied by hermeval
  and finished text is sent, so no engine can wrap it differently.
- **Task types.** Answers scored by a number, exact match (with
  normalisation), a regular expression, token F1, ROUGE-L or BLEU; multiple
  choice where the model writes a letter; and multiple choice by answer
  probability (acc and acc_norm, as lm-evaluation-harness scores MMLU, ARC
  and HellaSwag) on vLLM and SGLang, refused with the reason on engines
  that cannot report prompt probabilities. lm-evaluation-harness task files
  can define the task, pinned by hash, for the subset of their features
  hermeval supports. Each dataset's licence is recorded, with a warning
  when it does not allow commercial use.
- **Repeatability.** Repeats and seeds, prompt-cache and cold-start
  controls, batching as an explicit input, and the engines' deterministic
  modes.
- **Analysis.** Bootstrap confidence intervals (over every pass,
  resampling questions with their passes), paired tests (McNemar,
  Benjamini-Hochberg), the smallest difference a test could detect,
  equivalence tests within a margin, agreement and Cohen's kappa, each
  run's own noise beside its differences, pass@k, disagreement rate,
  token-level divergence, log-probability drift, length error, and the
  measures across runs of [2]; Markdown, JSON or CSV.
- **Timing.** Seconds per answer, time to first token and between tokens
  (streaming), throughput over wall-clock time.
- **Pinned environments.** A Nix flake fixes Python, llama.cpp, Ollama and
  uv; vLLM and SGLang install from hash-locked uv files. Every manifest
  records the environment's commit.
- **Engines.** llama.cpp, Ollama, vLLM, SGLang and OpenAI-compatible hosted
  services.

## Installation

hermeval is a Nix flake and a Python package.

### Nix

| Command | Gives you |
|---|---|
| `nix run github:bharatsikka/hermeval#ui` | the browser UI, straight away, on `run.toml` in the current folder (`#ui -- my.toml` for another spec) |
| `nix run github:bharatsikka/hermeval -- <command>` | `hermeval`, run once without installing (`-- --help` lists the commands) |
| `nix develop github:bharatsikka/hermeval` | a shell with `hermeval`, llama.cpp, Ollama and uv |
| `nix develop github:bharatsikka/hermeval#ui` | the same shell, with the browser UI |
| `nix shell github:bharatsikka/hermeval` | `hermeval` in your shell, for an engine you already have |
| `nix profile install github:bharatsikka/hermeval` | `hermeval` installed in your profile |

Add `/<commit>` or `/<tag>` after the repository name for an exact version
(for example `github:bharatsikka/hermeval/v0.4.0`). Nix remembers where a
branch pointed for an hour; add `--refresh` to get the latest commit sooner.
Everything comes from the NixOS binary cache except hermeval itself, which
builds in about a minute the first time (and, for the UI, Shiny with two of
its dependencies).

As an input of your own flake, the overlay adds `pkgs.hermeval`:

```nix
{
  inputs.hermeval.url = "github:bharatsikka/hermeval";
  inputs.nixpkgs.follows = "hermeval/nixpkgs";   # the nixpkgs hermeval is tested with

  outputs = { self, nixpkgs, hermeval }:
    let
      pkgs = import nixpkgs {
        system = "x86_64-linux";
        overlays = [ hermeval.overlays.default ];
      };
    in {
      devShells.x86_64-linux.default = pkgs.mkShell { packages = [ pkgs.hermeval ]; };
    };
}
```

Supported systems: `x86_64-linux`, `aarch64-linux`, `x86_64-darwin`,
`aarch64-darwin`.

### pip

Python 3.12 or later; bring your own engine.

```sh
pip install "git+https://github.com/bharatsikka/hermeval#subdirectory=pkg/python"
```

With the UI:

```sh
pip install "hermeval[ui] @ git+https://github.com/bharatsikka/hermeval#subdirectory=pkg/python"
```

hermeval is not on PyPI yet, so `pip install hermeval` does not work.

## Quick start

Open a hermeval shell: `nix develop github:bharatsikka/hermeval`, or, from
a clone of the repository (needed while it is private), `nix develop` in
it. Then get a small model and a question set. Qwen2.5-0.5B-Instruct
(about 490 MB, Apache-2.0) runs on a laptop's CPU, at a few tokens a
second; GSM8K's test set (1,319 school maths questions, MIT licence) is
already in the format hermeval reads:

```sh
curl -L -o model.gguf https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
curl -L -o questions.jsonl https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl
```

Start an engine with the model, here llama.cpp:

```sh
llama-server -m "$PWD/model.gguf" --port 8080 -c 4096 -np 1 --alias my-model
```

Write the spec in the browser (it creates `run.toml`, starts with the first
20 questions, and fills in the hashes it observes), or by hand by copying
the [example below](#configuration):

```sh
hermeval ui
```

(or, without a shell, `nix run github:bharatsikka/hermeval#ui`; from a
clone, `nix run .#ui`).

Check it, run it, and compare runs. The example spec asks 20 questions
once, without token probabilities; on a laptop's CPU each answer takes
under a minute, so the run takes about 5 to 10 minutes on a laptop CPU (6
minutes on a 2019 Intel Mac), and less on Apple silicon or a GPU:

```sh
hermeval check run.toml
hermeval run run.toml --out results
hermeval report results/<baseline> results/<other>
```

New to hermeval? `hermeval guide` (or the UI's **Start here** tab) explains
the steps, what *hermetic* means and how to read a comparison, in a few
minutes.

`hermeval check` prints a checklist and exits with status 1 when something
blocks the run; `hermeval run` goes through the same checklist first and
will not start until nothing is blocked. Each warning comes with the line
to add, and in the UI **Fill them in** adds them all:

```text
ok       dataset: the file matches the declared hash
ok       engine: llama.cpp answers at http://127.0.0.1:8080/v1
ok       engine version: the engine reports b9190-b64739e, as declared
ok       weights: the engine loaded the declared weights
warning  prompt: 20 prompts render to 1867 tokens; not pinned
         -> Add to [prompt]: tokens_sha256 = "9d2c621a..."
ok       repeatability: the settings ask for repeatable answers
ok       engine build: the engine runs from the Nix store (/nix/store/...)
warning  hardware: not pinned (this machine: no NVIDIA GPU; ...)
         -> Add to [hardware]: gpu_count = 0, cpu = "..."

level: declared (for verified: prompt)
```

The last line is the run's **level**, and what it needs for the next one:

| Level | Means |
|---|---|
| declared | the spec is complete and nothing blocks the run |
| verified | the dataset, the weights the engine reports it loaded, and the rendered prompt are pinned by hash and match |
| hermetic | also the hardware is pinned, the engine's build identified, hermeval's environment pinned, the settings ask for repeatable answers, a deterministic mode needed for batching is seen running, and the run's repeats (2 or more) gave identical answers |
| reproduced | `hermeval report` found the same spec, run hermetically by another installation of hermeval, with byte-identical answers; "on another machine" when the recorded hardware differs, "on another installation (same hardware type)" when it does not |

An item the checklist accepts on the spec's word, because the engine does
not report it, is marked *declared, not verified*. No level says the score
is right ([more](docs/outputs.md#hermetic)).

## Command-line interface

| Command | Does | Options |
|---|---|---|
| `hermeval guide` | start here: the steps, what *hermetic* means and does not mean, why a run repeats its questions, and how to read a comparison | |
| `hermeval check SPEC` | checks everything the run depends on, without sending a question | `--json` |
| `hermeval run SPEC` | runs the spec after the same checks as `check`; resumes if interrupted, on the same setup (hermeval revision, environment, engine configuration, weights, GPUs); prints the score and the results directory | `--out DIR` (default `results`), `--timeout SECONDS` per answer, `--resume-anyway` (continue a run another setup started; each difference recorded in its manifest) |
| `hermeval report RUN...` | compares result directories; the first is the baseline | `--format markdown\|json\|csv` |
| `hermeval ui [SPEC]` | edits, checks and runs a spec (default `run.toml`), and compares runs, in the browser | `--port` (default 8765), `--no-browser` |
| `hermeval weights PATH` | prints a model file's hash, and for GGUF its order-independent weights hash; for a model directory (vLLM, SGLang), the directory's hash | |
| `hermeval reference-server MODEL` | serves a model directory with Hugging Face transformers, one request at a time, as the reference engine (`engine.name = "transformers"`) | `--dtype` (default `float32`), `--device`, `--port` (default 8100), `--served-name` |
| `hermeval parity RUN SAMPLES` | compares a run with lm-evaluation-harness's `--log_samples` output for the same task, question by question ([how](docs/parity.md)) | `--metric`, `--json` |
| `hermeval hash SPEC` | prints the spec's hash and what it leaves unpinned | |
| `hermeval --version` | prints the version | |

`hermeval --help` lists the commands with examples (and `hermeval` alone
shows the same, pointing new users to `hermeval guide`), and `hermeval COMMAND
--help` gives one command's options; with Nix and nothing installed,
`nix run github:bharatsikka/hermeval -- --help`. The UI is not in the default
package, to keep it small: start it with `nix run
github:bharatsikka/hermeval#ui`, which takes the same arguments as
`hermeval ui` after `--`.

The same functions are available from Python: `hermeval.run`,
`hermeval.load_spec`, `hermeval.preflight.preflight`,
`hermeval.report.analyse`.

## Configuration

A spec is a TOML file. Tables marked *required* must be present. This one
matches the quick start; copy it as `run.toml`, and `hermeval check` tells
you each hash to fill in. Empty hashes mean "not pinned yet".

```toml
[run]                          # a label; not part of the spec's hash
name = "qwen-llamacpp-q4"

[local]                        # required: paths on this machine; not part of the hash
endpoint = "http://127.0.0.1:8080/v1"
dataset_path = "questions.jsonl"
model_path = "model.gguf"      # optional: lets hermeval read the chat template

[engine]                       # required
name = "llama.cpp"             # llama.cpp, ollama, vllm, sglang or hosted
version = "9190"               # checked against what the engine reports
flags = "-c 4096 -np 1"        # how it was started

[model]                        # required
name = "my-model"              # requested under this name (served_name if it differs)
format = "gguf"
quantisation = "Q4_K_M"
weights_sha256 = ""            # from `hermeval check` or `hermeval weights model.gguf`

[dataset]                      # required: JSON Lines, one question per line
name = "gsm8k"
items = 20                     # optional: the first N; leave out for all
sha256 = ""                    # from `hermeval check`
licence = "MIT"                # the dataset's own licence, from its card

[prompt]                       # required
system = "Solve the problem step by step. End with the final number alone on the last line."
template = "{question}"
render = "engine"              # or "hermeval" (chat template applied here), or "plain"
# tokens_sha256 = ""           # optional: pins the rendered tokens

[settings]                     # required: sent with every request
temperature = 0.0
seed = 0
max_tokens = 512
cache_prompt = false           # llama.cpp: no reuse of work between requests
# logprobs = true              # token probabilities, for token-level comparison
# top_logprobs = 5             # (much slower on llama.cpp; turn on for a few questions)
stream = true                  # optional: time to first token and between tokens

[scoring]                      # optional; see "Other kinds of task" below
method = "gsm8k"               # or last_number, exact_match, regex, token_f1,
                               # rouge_l, bleu, multiple_choice, choice_logprob

[determinism]                  # optional
repeats = 1                    # 2 or more to see whether the answers repeat
# seeds = [0, 1, 2]            # one pass per seed; at temperature 0 they add only time
cold_start = false             # Ollama: unload the model before each request

[batching]                     # optional
concurrency = 1                # requests in flight at once

[hardware]                     # optional: needed for the hermetic level
gpu_count = 0                  # or gpu = "RTX 4090" and gpu_count = 1
```

**Other kinds of task.** Multiple choice where the model writes a letter,
with the choices put into the prompt:

```toml
[prompt]
template = "{question}\n{choices}\nAnswer with the letter."

[scoring]
method = "multiple_choice"
choices_field = "choices"      # the field holding the list of choices
```

Multiple choice by probability (vLLM and SGLang), or an
lm-evaluation-harness task file as the task:

```toml
[local]
task_path = "mmlu_elementary_mathematics.yaml"  # from lm_eval/tasks/mmlu/; the dataset is still local

[prompt]
render = "plain"               # the prompt as text, without a chat template

[task]
source = "lm-evaluation-harness"
name = "mmlu_elementary_mathematics"
sha256 = ""                    # from `hermeval check`
```

[Tasks](docs/outputs.md#tasks) describes every method and what is
supported from a harness task file.

Unknown tables and keys are refused, with the nearest known name
suggested. [The spec reference](docs/outputs.md#the-spec) lists every key,
its type and meaning, and the [dataset format](docs/outputs.md#the-dataset);
an annotated example is
[experiments/feasibility/specs/example.toml](experiments/feasibility/specs/example.toml).

## Supported engines

| | llama.cpp | Ollama | vLLM | SGLang | Reference (`transformers`) | Hosted |
|---|---|---|---|---|---|---|
| Installed by | Nix | Nix | uv lock file | uv lock file | `pip install "hermeval[reference]"` | the provider |
| Weights verified | file it loaded | blob it serves | model directory | model directory | model directory | no |
| Rendered tokens reported | yes | no | yes | no | yes | no |
| Finished text (`render = "hermeval"`) | `/v1/completions` | native API, raw mode | `/v1/completions` | `/v1/completions` | `/v1/completions` | `/v1/completions` |
| Multiple choice by probability | no: probabilities of generated tokens only | no: likewise | yes (`echo`), tested live | yes (`/generate`), tested live | yes (`echo`) | no |
| Repeatable answers | `cache_prompt = false` | `cold_start = true` | `--no-enable-prefix-caching`; `VLLM_BATCH_INVARIANT=1` when batching | `--enable-deterministic-inference` | designed to: one request at a time, greedy, nothing reused, PyTorch's deterministic algorithms; not yet run on a GPU | not from outside |
| Startup options checked against `engine.flags` | context, slots (`/props`) | no | context, KV cache incl. prefix caching (`/v1/models`, `/metrics`) | every option it reports (`/server_info`) | precision and device (`/reference/info`) | no |
| Tested live | CPU and GPU (build 9190) | CPU and GPU (0.32.3) | GPU (0.33.0) | GPU (0.5.23) | not yet: against a fake model only | not yet: against a fake service only |

The reference engine is hermeval's own: `hermeval reference-server MODEL`
serves a model directory with Hugging Face transformers, one request at a
time, greedily, in fp32 by default (`--dtype`), the plainest way to run a
model and the reference the published studies compare engines with [1, 3].
Specs use `engine.name = "transformers"`. It is slow, and an fp32 7B model
needs about 30 GB of GPU memory. It is designed to repeat its answers (one
request at a time, PyTorch's deterministic algorithms, which stop it with an
error where an operation has no deterministic version), but it has run only
against a fake model: its first run on a GPU, and the lock file that pins
its PyTorch and transformers (`engines/transformers/uv.lock`), are part of
the [next GPU session](experiments/review-gpu/README.md).

"Live" means real runs on the engine: a Mac CPU for the first experiment,
and an NVIDIA RTX 4090 for the [GPU results](experiments/feasibility/GPU-RESULTS.md).
The unit tests also run every engine's code paths against a fake
OpenAI-compatible server, so they need no engine or GPU.

On a Linux machine with an NVIDIA GPU, `nix develop .#gpu` gives llama.cpp
and Ollama built with CUDA (from the NixOS CUDA cache; trust it with
`tools/install-nix.sh` or the [NixOS wiki](https://wiki.nixos.org/wiki/CUDA)).
vLLM and SGLang need such a machine too: from a clone, in that shell,
`cd engines/vllm && uv sync --locked` (vLLM 0.33.0; SGLang 0.5.23 likewise,
run inside `nix develop .#sglang`, which adds NVIDIA's compiler for the
kernels SGLang compiles when it starts). Hosted services take `engine.provider` and `local.api_key_env`
(the name of the environment variable holding the key, which is never
written to disk); their runs never reach *verified*, since the weights
behind a hosted model cannot be seen.

## Outputs

`hermeval run` writes one directory per run, named after the run and its
spec hash:

| File | Contents |
|---|---|
| `manifest.json` | the spec and its hash; the level; observed hashes; what the engine reports about itself (version, default settings, chat template, how it was started) and what its process shows; hardware, memory and storage; environment commit |
| `responses.jsonl` | one line per answer: the request, the full reply with token probabilities, the extracted value and verdict, token counts, timing, who answered |
| `summary.json` | scores, pass@k, lengths, timing, written when the run completes |

All three are plain JSON. [What a run records](docs/outputs.md) documents
every field and every measure in the report.

## Background

| Finding | Source |
|---|---|
| With weights, decoding settings and hardware fixed, the choice among five engines moved scores by up to 16.6 points (DeepSeek-R1-Distill-Qwen-7B on GSM8K). Almost all of it was Ollama's defaults: the other engines were within 0.2 points of each other, except LMDeploy, which added its own start token | [1] Table 1, §6.1 |
| Setting Ollama's repetition penalty to 1.0 recovered 11.7 points on that model (1.7 on Llama 3.1 8B); removing the start token Ollama adds even in raw mode recovered 7–8 points | [1] §6.1 |
| In bf16 under greedy decoding, batch size and the number and type of GPUs changed DeepSeek-R1-Distill-Qwen-7B's accuracy by up to 9%; fp16 varied less, fp32 least | [2] |
| In a study of three ~1B models on one GPU, the variance between engines under deterministic decoding was roughly 39% of the variance seen with each engine's own defaults; the authors call this an approximation, not a causal decomposition | [3] §3.6 |
| Among 2,257 papers that ran models and released no code, 820 (36%) named the inference engine | [1] §7 |
| With 32 questions in flight, vLLM and SGLang changed 78–91% of answers and 6–20% of verdicts between repeats of the same run; their deterministic modes made ten repeats byte-identical (run-to-run determinism; we did not test whether they give the same answers at other batch sizes) | ours, GPU |
| With one question at a time, only reused work (llama.cpp's prompt cache, vLLM's prefix cache at 1.5B, an Ollama model kept loaded) made answers change between repeats; turning it off made every answer repeat | ours, GPU |
| Ollama's default repetition penalty changed a third of its answers and a fifth of its verdicts against llama.cpp on the same weights (score −3.0 points, not significant on 500 questions; [1] found 11.7 on a reasoning model); set to 1.0 and reloaded per question, Ollama gave llama.cpp's answers byte for byte | ours, GPU |
| Across engines and precisions, no score difference was distinguishable on 500 questions after correction for several comparisons (paired 95% intervals up to −6.6 to +1.4 points; a difference needed about 4 points to be significant here, and about 6 to be found reliably), while 2–21% of verdicts differed. Before correction, batch-invariant vLLM was 4.8 points below llama.cpp at 1.5B (interval −8.8 to −0.8, p = 0.025; 0.150 adjusted). The vLLM and SGLang runs used bf16 weights and the llama.cpp runs fp16, so engine and precision are not separated | ours, GPU |
| The same chat template, applied by hermeval, gave the same 46,328 prompt tokens on all four engines | ours, GPU |
| Run again on a second RTX 4090 (another data center, driver and CPU) from the 0.3.0 tag, five of six setups gave byte-identical answers (13,500 answers); batching without a deterministic mode reproduced its disagreement rate (91%), not its answers | ours, GPU |

Our findings come from 30 runs on one RTX 4090 and six repeated on a
second: Qwen2.5 1.5B and 7B (a model family whose template has no start
token), 500 GSM8K questions scored zero-shot by the last number, answers
of about 275 tokens, with llama.cpp, Ollama, vLLM and SGLang. They show the
tool working on real engines; they are not general findings. A second GPU
architecture, a second model family, a reasoning model, the same precision
on every engine and a second benchmark are needed before they generalise.
See the [GPU results](experiments/feasibility/GPU-RESULTS.md) and the
earlier [CPU feasibility runs](experiments/feasibility/README.md).

### What is verified and what is only declared

*Verified* means hermeval compares the spec with what the engine or the
file reports, and stops or warns on a difference. *Declared* means the
spec states it and the manifest records it, but nothing checks it.
*Recorded* means hermeval observes it and stores it, without a spec value
to compare with. *Not covered* means neither.

| Input | Status | How |
|---|---|---|
| Dataset | verified | the file's hash |
| Weights, llama.cpp and Ollama | verified | the file (llama.cpp `/props`) or blob (Ollama `/api/show`) the engine reports, hashed on this machine when the path is absolute and the engine is local; an order-independent GGUF hash, so llama.cpp and Ollama match on the same weights; what the engine says of its model (parameters, vocabulary, width, trained context) must agree with the file, or the run is refused |
| Weights, vLLM and SGLang | verified | the directory the engine reports (`/v1/models`, `/get_model_info`), hashed on this machine when the path is absolute and the engine is local |
| Weights, hosted services | not covered | the service does not expose them |
| What the engine does to the weights when loading (dtype conversion, quantisation on load, adapters, context overrides) | declared | `engine.flags`; SGLang's options are compared when it reports them |
| Engine on another machine | not covered | its files cannot be read from here, so its weights are not verified (a warning) |
| Chat template | verified | read from the model file and hashed; `prompt.chat_template_sha256` |
| Rendered prompt | verified | as tokens where the engine reports them (llama.cpp, vLLM); as finished text with `render = "hermeval"` on every engine; prompt token counts compared between runs |
| Engine version | verified | against the version the engine reports about itself |
| Engine build | verified when the engine runs on this machine | the executable of the process on the endpoint's port: a Nix store path (llama.cpp, Ollama), or the environment installed from hermeval's uv lock file (vLLM, SGLang) |
| Sampling settings | sent | sent with every request, so the engine cannot use its own |
| Engine defaults | recorded | what the engine would apply; Ollama's repetition penalty is checked |
| Context length, slots, prefix cache | verified where reported | llama.cpp `/props`, vLLM `/v1/models` and `/metrics`, SGLang `/server_info` |
| SGLang's deterministic mode | verified | `enable_deterministic_inference` in its `/server_info` |
| vLLM's batch-invariant mode | verified on Linux, else declared | `VLLM_BATCH_INVARIANT` in the engine process's environment when hermeval can read it (same machine and user); otherwise `engine.flags` |
| Weights' precision | verified | read from the model file (`local.model_path`): GGUF tensor types, safetensors dtypes |
| Compute precision | verified for SGLang, else declared | SGLang's `dtype`; vLLM's `--dtype` in `engine.flags`; llama.cpp and Ollama compute in the weights' types |
| Attention kernels, CUDA graphs | verified where reported, else not covered | SGLang's `/server_info`; `VLLM_ATTENTION_BACKEND` in vLLM's process environment |
| Hardware: GPU, driver, processor | verified with `[hardware]`, else recorded | `[hardware]` against `nvidia-smi` and the processor's name; a different machine stops the run |
| Memory, the model's storage | recorded | they change timing (with Ollama reloaded before each question, an answer took 20.9 s on one machine and 4.4 s on another), not answers |
| Order of the questions, questions in flight | declared and recorded | `determinism.order` (file order, or shuffled with a seed) and `batching.concurrency`; the manifest records the order's hash |
| hermeval and its environment | recorded | version, commit, Nix environment, repository state |

### How hermeval maps to the recommendations

| Recommendation | Source | In hermeval |
|---|---|---|
| Report engine and version, model artefact and precision, hardware, decoding, template handling, optimisation settings, environment | [1] §8.1; [3] | The spec declares them; the manifest records what was observed; [the table above](#what-is-verified-and-what-is-only-declared) says which are checked |
| Release pinned environments | [1] §8.1 | A Nix shell at one nixpkgs commit; hash-locked installs for vLLM and SGLang; the commit in every manifest |
| Say how templates are handled ([1] applies the chat template outside the engine in its experiments, §4.2) | [1] | `render = "hermeval"` applies the model's own template and sends finished text; the rendered prompt is hashed (text and tokens) and can be pinned |
| Report the model artefact | [1] §8.1 | The weights file the engine reports is hashed; for GGUF, in a way that holds across llama.cpp's and Ollama's file layouts. bf16 safetensors and fp16 GGUF of the same model have different hashes |
| Report per-sample scores, for paired tests | [1] §8.1 | Every raw response is stored; the report gives paired comparisons |
| Report variance within an engine separately from differences between engines | [1] §8.1 | Repeats per spec; answers changed across repeats are reported |
| Report optimisation settings (caching, batching) | [1] §8.1 | `cache_prompt`, `cold_start` and `batching.concurrency` are spec inputs; vLLM's prefix cache is read from the engine and warned about |
| Disclose the full generation configuration; align hidden defaults | [1] §6.1, [3] | The engine's own defaults are recorded; unexplained prompt tokens are reported; a check warns about Ollama's repetition penalty |
| Use deterministic decoding for comparisons between engines | [3] | The checklist warns when temperature is above 0 |
| Quantify backend sensitivity against a reference engine | [1] §8.1 | `hermeval reference-server`: Hugging Face transformers, one request at a time, fp32 by default, as engine `transformers` (not yet run on a GPU) |
| Engine developers: provide deterministic modes | [1] §8.1 | hermeval uses vLLM's and SGLang's and checks whether repeats are identical |
| Hosted services: provider, exact model, date, API parameters, system fingerprints; routers: routing, provider per request, fallbacks | [1] §8.1 | Recorded for `hosted` runs; the report flags a fingerprint that changed |
| With sampling, report mean accuracy, answer length and error bars over several runs; for a single greedy run, use fp32 | [2] | Several seeds and repeats per spec; spread of score and of length. Precision is declared, not controlled |

The report's measures come from the same studies: disagreement rate,
divergence score, log-probability error, top-5 overlap and answer length
from [1]; the spread measures across runs from [2]; paired tests with
Benjamini-Hochberg correction, Cohen's kappa and the 5% "severe" share
from [3]; agreement across repeats is what [9] calls TARr and TARa. [1]
also measures time to first token, inter-token latency and throughput
(its Appendix B), which hermeval records for streamed runs.

## Related tools

hermeval is narrow on purpose: it checks and records the setup an
evaluation runs on, and compares setups. Broad evaluation frameworks run
many benchmarks and already record much of their own setup:

| | Seeds | Per-sample outputs | Response cache | Version and model recorded | Chat template | Asks the engine what it loaded |
|---|---|---|---|---|---|---|
| [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) | `--seed` (Python, NumPy, torch, few-shot) | `--log_samples` | `--use_cache`, `--cache_requests` | harness commit, model revision and sha, task hashes, per-sample prompt hashes | `--apply_chat_template`, its hash recorded | no |
| [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) | in the generate config | full sample transcripts | per generate call | task, model, generate config, package versions | applied by the model provider | no |
| [HELM](https://github.com/stanford-crfm/helm)\* | fixed for in-context examples | per instance | request cache | run specs | per model deployment | no |
| [lighteval](https://github.com/huggingface/lighteval)\* | yes | per-sample details | – | model configuration and revision | yes | no |
| [OpenCompass](https://github.com/open-compass/opencompass)\* | yes | prediction files | – | configuration files | per model configuration | no |

\* From the projects' documentation, not checked field by field.

What hermeval adds is the last column, and what follows from it: the
weights file the engine reports is hashed and the run refused on a
mismatch, the engine's defaults and startup options are read and compared,
one chat template is applied for every engine and the rendered prompts
compared, and runs are compared answer by answer and token by token. As
far as we found, no other tool asks a running engine what it loaded, or
pins the engines themselves (llama.cpp and Ollama with Nix, vLLM and
SGLang with hash-locked installs). Related work on reproducible evaluation
includes the harness's own account [10] and a shared schema for
evaluation results [11].

hermeval runs the common kinds of task those frameworks run: generated
answers scored by a number, exact match, a regular expression, token F1,
ROUGE-L or BLEU, and multiple choice by letter or by answer probability
(acc and acc_norm). It can take an lm-evaluation-harness task file as the
task, for the common subset of its features (multiple choice by
probability; generate-until with exact match and regex filters), and
refuses the rest with the reason: tasks that run the harness's Python,
few-shot prompts, and other metrics. Few-shot examples from a pinned file
work for tasks defined in `[scoring]`, and `hermeval parity` compares a
run with the harness's own, question by question. For the full catalogue, the harness
itself remains the tool; hermeval brings its checks to the tasks you care
most about. It does not run generated code, use a model as judge, or run
agentic tasks. The studies it builds on [1, 2, 3] describe their own
experiments rather than a general tool.

## Documentation

| Guide | Contents |
|---|---|
| [hermeval, explained simply](docs/explained.md) | an introduction for LLM users without technical background |
| [The UI guide](docs/ui.md) | the browser UI, screen by screen |
| [The spec and what a run records](docs/outputs.md) | every spec key, output field and report measure, with its source |
| [Parity with lm-evaluation-harness](docs/parity.md) | running the same task through both tools and comparing them question by question |
| [Licences](docs/licences.md) | the licences of all dependencies, tools, data and models |
| [Changelog](CHANGELOG.md) and [releasing](docs/releasing.md) | what changed in each version, and how a release is made |
| [Contributing](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md) | how to report a problem or propose a change |
| [The GPU results](experiments/feasibility/GPU-RESULTS.md) | 30 runs on an RTX 4090: four engines, two model sizes, batching, caches, hidden defaults |
| [The first experiment](experiments/feasibility/README.md) | the CPU runs it began with, and the GPU plan |
| [The next GPU experiments](experiments/review-gpu/README.md) | the runs a review asked for (precision, a reference engine, other models, batch invariance, order, a second architecture), with hypotheses and costs; not run yet |

## Development

```sh
git clone https://github.com/bharatsikka/hermeval
cd hermeval
nix develop .#dev      # Python with the package from source, pytest, ruff
nix flake check -L     # what CI runs
```

`nix flake check` runs everything, in the Nix sandbox:

| Check | What it proves |
|---|---|
| `package`, `with-ui`, `overlay` | the package builds and its tests pass (with and without the UI, and as another flake gets it) |
| `cli` | the installed command works as a user would use it: every subcommand and its help, its errors (one line, no traceback), and every result stored in the repository still reads in every report format |
| `ui-app` | `nix run .#ui` starts the UI's command |
| `shell-default`, `shell-ui`, `shell-dev` | every `nix develop` shell builds |
| `consistency` | one version everywhere, no broken link in the docs, a valid example spec, engine lock files for the pinned Python |
| `ruff`, `licence`, `citation` | lint and formatting; a licence header on every source file; a valid `CITATION.cff` |

The Python tests (over 300) cover the edge cases too: broken or truncated
files, datasets missing fields, typos in a spec, engines that drop the connection or answer
with something that is not JSON, stopping and resuming, and result files
written by older versions. CI runs the whole check on Linux for every pull
request, and on macOS when `flake.nix` or `flake.lock` changes.

Changes reach `main` through pull requests. Enable the hook that refuses
direct pushes once per checkout: `git config core.hooksPath .githooks`.

| Path | Contents |
|---|---|
| `pkg/python/` | the `hermeval` Python package and its tests |
| `engines/` | uv lock files for vLLM and SGLang |
| `docs/` | the guides |
| `experiments/` | specs, results and notes of experiments made with hermeval |
| `tools/install-nix.sh` | installs Nix on a container machine (rented GPUs) |
| `flake.nix` | packages, shells, overlay and checks |

Status: early (0.4.0). Tested live on llama.cpp and Ollama (CPU and GPU) and
on vLLM and SGLang (an NVIDIA RTX 4090; see the
[GPU results](experiments/feasibility/GPU-RESULTS.md)), including multiple
choice by probability on vLLM and SGLang
([experiments/mc-live](experiments/mc-live/README.md)). Hosted services are
tested only against a fake service so far.

## Citing

If you use hermeval in your work, please cite it. GitHub's "Cite this
repository" button reads [CITATION.cff](CITATION.cff); in BibTeX:

```bibtex
@software{sikka_hermeval_2026,
  author  = {Sikka, Bharat},
  title   = {hermeval: hermetic {LLM} evaluation},
  year    = {2026},
  version = {0.4.0},
  url     = {https://github.com/bharatsikka/hermeval},
  license = {Apache-2.0}
}
```

Please also cite the studies whose measures hermeval implements, [1] to [3]
below; they are listed in `CITATION.cff` as well.

## References

1. D. Pape, J. Evertz, L. Schönherr. "The Silent Hyperparameter: Quantifying
   the Impact of Inference Backends on LLM Reproducibility." arXiv:2605.19537,
   2026.
2. J. Yuan, H. Li, X. Ding, W. Xie, Y.-J. Li, W. Zhao, K. Wan, J. Shi, X. Hu,
   Z. Liu. "Understanding and Mitigating Numerical Sources of
   Nondeterminism in LLM Inference." arXiv:2506.09501, 2025.
3. S. Masoudian, P. Shafaei, M. Swain, M. Schedl. "What We Observe as LLM
   Behavior Can Be a Side-effect of Inference Backend." arXiv:2608.04714,
   2026.
4. L. Cooper, S. Jeong, H. Jeon, J. Young, H. Kim. "Accelerating the
   Mitigation of LLM Inference Nondeterminism Across GPU Architectures."
   arXiv:2609.25624, 2026.
5. R. Gond, A. K. Kamath, R. Ramjee, A. Panwar. "LLM-42: Enabling
   Determinism in LLM Inference with Verified Speculation."
   arXiv:2601.17768, 2026.
6. H. He and Thinking Machines Lab. "Defeating Nondeterminism in LLM
   Inference." Connectionism (Thinking Machines Lab blog), September 2025.
7. vLLM documentation, "Batch invariance"
   (https://docs.vllm.ai/en/stable/features/batch_invariance/).
8. "Towards Deterministic Inference in SGLang and Reproducible RL Training."
   LMSYS blog, 2025
   (https://www.lmsys.org/blog/2025-09-22-sglang-deterministic).
9. B. Atil et al. "Non-Determinism of 'Deterministic' LLM Settings."
   arXiv:2408.04667, 2024.
10. S. Biderman et al. "Lessons from the Trenches on Reproducible Evaluation
    of Language Models." arXiv:2405.14782, 2024.
11. J. Batzner et al. "Every Eval Ever: A Unifying Schema and Community
    Repository for AI Evaluation Results." arXiv:2606.14516, 2026.

hermeval uses the deterministic modes of [7] and [8] and checks whether
repeats come out identical; it does not implement deterministic kernels
[4, 5, 6].

## Licence

Copyright 2026 Bharat Sikka. Licensed under the [Apache License 2.0](LICENSE);
see also [NOTICE](NOTICE). The licences of everything hermeval uses are in
[docs/licences.md](docs/licences.md).
