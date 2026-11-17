# hermeval

[![CI](https://github.com/bharatsikka/hermeval/actions/workflows/ci.yml/badge.svg)](https://github.com/bharatsikka/hermeval/actions/workflows/ci.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pkg/python/pyproject.toml)
[![Nix flake](https://img.shields.io/badge/nix-flake-5277C3.svg?logo=nixos&logoColor=white)](flake.nix)

**Hermetic LLM evaluation.** hermeval runs a question set against an LLM
inference engine and makes the result reproducible: every input that can
change the score (the weights, the engine and its version, the dataset, the
sampling settings, the prompt as the model receives it, the hardware and the
software environment) is declared in a spec, checked against what the engine
actually uses, and recorded with every answer. Runs can then be compared
answer by answer and token by token.

Published studies show that the inference engine alone can move benchmark
scores by up to 16.6 points [1]. hermeval applies the build-system notion
of hermeticity to LLM evaluation: it implements the reporting and controls
recommended by Pape et al. (2026) [1] and related work, and verifies them
against what the engine reports, rather than relying on what the user
declares.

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
- **Verification, not trust.** The weights the engine *loaded* are hashed
  (an order-independent hash for GGUF, so the same weights match across
  engines), and checked with the dataset and prompt hashes before any
  question is sent.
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
- **Analysis.** Bootstrap confidence intervals, paired tests (McNemar,
  Benjamini-Hochberg), Cohen's kappa, pass@k, disagreement rate,
  token-level divergence, log-probability drift, length error, and the
  measures across runs of [2]; Markdown, JSON or CSV.
- **Timing.** Seconds per answer, time to first token and between tokens
  (streaming), throughput.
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
(for example `github:bharatsikka/hermeval/v0.3.3`). Nix remembers where a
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

In a hermeval shell (`nix develop github:bharatsikka/hermeval`), get a small
model and a question set. Qwen2.5-0.5B-Instruct (about 490 MB, Apache-2.0)
answers in seconds on a laptop's CPU; GSM8K's test set (1,319 school maths
questions, MIT licence) is already in the format hermeval reads:

```sh
curl -L -o model.gguf https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
curl -L -o questions.jsonl https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl
```

Start an engine with the model, here llama.cpp:

```sh
llama-server -m model.gguf --port 8080 -c 4096 -np 1 --alias my-model
```

Write the spec in the browser (it creates `run.toml`, starts with the first
20 questions, and fills in the hashes it observes), or by hand by copying
the [example below](#configuration):

```sh
nix run github:bharatsikka/hermeval#ui
```

(or `hermeval ui` in a hermeval shell).

Check it, run it, and compare runs:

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
         -> Add to [prompt]: tokens_sha256 = "6970bd67..."
ok       repeatability: the settings ask for repeatable answers

hermetic: yes (1 open: prompt)
```

*Hermetic* means the dataset and weights are pinned and the engine loaded
those weights; whether the answers repeat is what the repeatability items
and the report's repeats say ([more](docs/outputs.md#hermetic)).

## Command-line interface

| Command | Does | Options |
|---|---|---|
| `hermeval guide` | start here: the steps, what *hermetic* means and does not mean, why a run repeats its questions, and how to read a comparison | |
| `hermeval check SPEC` | checks everything the run depends on, without sending a question | `--json` |
| `hermeval run SPEC` | runs the spec after the same checks as `check`; resumes if interrupted, with the same hermeval revision and environment; prints the score and the results directory | `--out DIR` (default `results`), `--timeout SECONDS` per answer, `--resume-anyway` (continue a run another hermeval revision or environment started; recorded in its manifest) |
| `hermeval report RUN...` | compares result directories; the first is the baseline | `--format markdown\|json\|csv` |
| `hermeval ui [SPEC]` | edits, checks and runs a spec (default `run.toml`), and compares runs, in the browser | `--port` (default 8765), `--no-browser` |
| `hermeval weights PATH` | prints a model file's hash, and for GGUF its order-independent weights hash; for a model directory (vLLM, SGLang), the directory's hash | |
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

[local]                        # paths on this machine; not part of the hash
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
system = "Solve the problem. End with the final number alone on the last line."
template = "{question}"
render = "engine"              # or "hermeval" (chat template applied here), or "plain"
# tokens_sha256 = ""           # optional: pins the rendered tokens

[settings]                     # required: sent with every request
temperature = 0.0
seed = 0
max_tokens = 512
cache_prompt = false           # llama.cpp: no reuse of work between requests
logprobs = true                # token probabilities, for token-level comparison
top_logprobs = 5
stream = true                  # optional: time to first token and between tokens

[scoring]                      # optional; see "Other kinds of task" below
method = "last_number"         # or gsm8k, exact_match, regex, token_f1, rouge_l,
                               # bleu, multiple_choice, choice_logprob

[determinism]                  # optional
repeats = 3
seeds = [0, 1, 2]              # optional: one pass per seed
cold_start = false             # Ollama: unload the model before each request

[batching]                     # optional
concurrency = 1                # requests in flight at once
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
task_path = "arc_easy.yaml"    # from lm_eval/tasks/; the dataset is still local

[prompt]
render = "plain"               # the prompt as text, without a chat template

[task]
source = "lm-evaluation-harness"
name = "arc_easy"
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

| | llama.cpp | Ollama | vLLM | SGLang | Hosted |
|---|---|---|---|---|---|
| Installed by | Nix | Nix | uv lock file | uv lock file | the provider |
| Weights verified | file it loaded | blob it serves | model directory | model directory | no |
| Rendered tokens reported | yes | no | yes | no | no |
| Finished text (`render = "hermeval"`) | `/v1/completions` | native API, raw mode | `/v1/completions` | `/v1/completions` | `/v1/completions` |
| Multiple choice by probability | no: probabilities of generated tokens only | no: likewise | yes (`echo`), tested live | yes (`/generate`), tested live | no |
| Repeatable answers | `cache_prompt = false` | `cold_start = true` | `--no-enable-prefix-caching`; `VLLM_BATCH_INVARIANT=1` when batching | `--enable-deterministic-inference` | not from outside |
| Startup options checked against `engine.flags` | context, slots (`/props`) | no | context, KV cache incl. prefix caching (`/v1/models`, `/metrics`) | every option it reports (`/server_info`) | no |
| Tested live | CPU and GPU (build 9190) | CPU and GPU (0.32.3) | GPU (0.33.0) | GPU (0.5.23) | not yet: against a fake service only |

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
written to disk); their runs are never marked hermetic.

## Outputs

`hermeval run` writes one directory per run, named after the run and its
spec hash:

| File | Contents |
|---|---|
| `manifest.json` | the spec and its hash; observed hashes; what the engine reports about itself (version, default settings, chat template); hardware; environment commit |
| `responses.jsonl` | one line per answer: the request, the full reply with token probabilities, the extracted value and verdict, token counts, timing, who answered |
| `summary.json` | scores, pass@k, lengths, timing, written when the run completes |

All three are plain JSON. [What a run records](docs/outputs.md) documents
every field and every measure in the report.

## Background

| Finding | Source |
|---|---|
| The engine alone moved benchmark scores by up to 16.6 points with weights, settings and hardware fixed | [1] |
| The largest gaps came from hidden defaults (Ollama's repetition penalty, an added start token); fixing them recovered up to about 12 points | [1] |
| Batch size and the number and type of GPUs changed a reasoning model's score by up to 9 points under greedy decoding | [2] |
| About 39% of the variation practitioners see comes from the engine | [3] |
| With 32 questions in flight, vLLM and SGLang changed 78–91% of answers and up to 20% of verdicts between identical runs; their deterministic modes made ten repeats byte-identical | ours, GPU |
| With one question at a time, only reused work (llama.cpp's prompt cache, vLLM's prefix cache, an Ollama model kept loaded) made answers change; turning it off made every answer repeat | ours, GPU |
| Ollama's default repetition penalty changed a third of its answers and a fifth of its verdicts against llama.cpp on the same weights; set to 1.0 and reloaded per question, Ollama gave llama.cpp's answers byte for byte | ours, GPU |
| Across engines and precisions, scores stayed within the confidence interval (none different beyond chance) while 2–21% of verdicts differed | ours, GPU |
| The same chat template, applied by hermeval, gave the same 46,328 prompt tokens on all four engines | ours, GPU |
| Run again on a second RTX 4090 (another data center, driver and CPU) from the 0.3.0 tag, five of six setups gave byte-identical answers (13,500 answers); batching without a deterministic mode reproduced its disagreement rate (91%), not its answers | ours, GPU |

Our findings come from 30 runs on one RTX 4090: Qwen2.5 1.5B and 7B, 500
GSM8K questions, llama.cpp, Ollama, vLLM and SGLang. They show the tool
working on real engines; a second GPU type, model family and benchmark
would be needed to generalise them. See the
[GPU results](experiments/feasibility/GPU-RESULTS.md) and the earlier
[CPU feasibility runs](experiments/feasibility/README.md).

### How hermeval maps to the recommendations

| Recommended in [1, 3] | In hermeval |
|---|---|
| Report engine, version, precision, hardware, decoding | The spec declares them; the manifest records what was observed |
| Release pinned environments | A Nix shell at one nixpkgs commit; hash-locked installs for vLLM and SGLang; the commit in every manifest |
| Say how templates are handled; apply the chat template outside the engine [1, 2] | `render = "hermeval"` applies the model's own template and sends finished text; the rendered prompt is hashed (text and tokens) and can be pinned |
| Same weights across engines | The weights the engine loaded are hashed, in a way that holds across engines' file layouts |
| Publish per-sample outputs for paired tests | Every raw response is stored; the report gives paired comparisons |
| Separate repeat variance from differences between setups | Repeats per spec; answers changed across repeats are reported |
| Control caching and batching | `cache_prompt`, `cold_start` and `batching.concurrency` are spec inputs; vLLM's prefix cache is read from the engine and warned about |
| Align hidden engine defaults (repetition penalty, added start token) | The engine's own defaults are recorded; unexplained prompt tokens are reported; a check warns about Ollama's repetition penalty |
| Report disagreement, length and token-level divergence, not only the score | The report gives all of them when token probabilities are recorded |
| Report throughput, time to first token and inter-token latency [1] | Every answer is timed; streamed runs add the first-token and between-token times |
| Hosted services: provider, exact model, date, API parameters, system fingerprints; routers: routing, provider per request, fallbacks [1] | Recorded for `hosted` runs; the report flags a fingerprint that changed |
| Report mean accuracy, answer length and error bars over several runs [2] | Several seeds and repeats per spec; spread of score and of length |

## Related tools

hermeval is narrow on purpose: it checks and records the setup an
evaluation runs on, and compares setups. Broad evaluation frameworks run
many benchmarks and are complementary to it:

| Tool | Focus | What hermeval adds |
|---|---|---|
| [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) (EleutherAI) | hundreds of benchmark tasks (MMLU, HellaSwag, ARC, GSM8K, IFEval, ...), multiple choice and generative, on many backends | verifying the weights the engine loaded, hidden engine defaults, one chat template for every engine, answer-by-answer and token-level comparison of engines |
| [HELM](https://github.com/stanford-crfm/helm), [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai), [lighteval](https://github.com/huggingface/lighteval), [OpenCompass](https://github.com/open-compass/opencompass) | benchmark breadth, scoring, agentic and safety evaluations | the same: control and verification of the inference setup, rather than more benchmarks |

hermeval runs the common kinds of task those frameworks run: generated
answers scored by a number, exact match, a regular expression, token F1,
ROUGE-L or BLEU, and multiple choice by letter or by answer probability
(acc and acc_norm). It can take an lm-evaluation-harness task file as the
task, for the common subset of its features (multiple choice by
probability; generate-until with exact match and regex filters), and
refuses the rest with the reason: tasks that run the harness's Python,
few-shot prompts, and other metrics. For the full catalogue, the harness
itself remains the tool; hermeval brings its checks to the tasks you care
most about. It does not run generated code, use a model as judge, or run
agentic tasks. The studies it builds on [1, 2, 3] describe their own
experiments rather than a general tool; as far as we found, no other tool
verifies the served weights or pins the engines themselves with Nix.

## Documentation

| Guide | Contents |
|---|---|
| [hermeval, explained simply](docs/explained.md) | an introduction for LLM users without technical background |
| [The UI guide](docs/ui.md) | the browser UI, screen by screen |
| [The spec and what a run records](docs/outputs.md) | every spec key, output field and report measure, with its source |
| [Licences](docs/licences.md) | the licences of all dependencies, tools, data and models |
| [Changelog](CHANGELOG.md) and [releasing](docs/releasing.md) | what changed in each version, and how a release is made |
| [The GPU results](experiments/feasibility/GPU-RESULTS.md) | 30 runs on an RTX 4090: four engines, two model sizes, batching, caches, hidden defaults |
| [The first experiment](experiments/feasibility/README.md) | the CPU runs it began with, and the GPU plan |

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

The Python tests (about 170) cover the edge cases too: broken or truncated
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

Status: early (0.3.3). Tested live on llama.cpp and Ollama (CPU and GPU) and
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
  version = {0.3.3},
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

hermeval uses the deterministic modes of [7] and [8] and checks what they
achieve; it does not implement deterministic kernels [4, 5, 6].

## Licence

Copyright 2026 Bharat Sikka. Licensed under the [Apache License 2.0](LICENSE);
see also [NOTICE](NOTICE). The licences of everything hermeval uses are in
[docs/licences.md](docs/licences.md).
