# hermeval

Hermetic LLM evaluation. An evaluation run (fixed questions, model answers, a
score) should be hermetic: every input that can change the score is declared
and pinned, as in a Nix build. That covers the model weights, the inference
engine and its version, the dataset, the sampling settings, the prompt as the
model receives it, and a record of the hardware.

hermeval runs a question set against any engine with an OpenAI-compatible
endpoint (llama.cpp, Ollama, vLLM, SGLang), checks that what the engine
loaded is what you declared, stores every answer, and compares runs with
confidence intervals.

Status: early. It has been run on llama.cpp and Ollama on a CPU; vLLM and
SGLang are supported but not yet run on a GPU.

## Why

Recent studies show that the inference stack alone changes benchmark scores.
With weights, decoding settings and hardware held fixed, the choice of
inference engine shifted scores by up to 16.6 points [1]; batch size, GPU
count and GPU type change answers under greedy decoding [2]; and a large
share of the variability a practitioner sees comes from the backend and its
defaults [3]. The causes they identify include prefix caching, CUDA graphs,
engine-specific kernels and defaults, and tokens an engine adds to the
prompt.

Those papers recommend reporting the engine, its version, precision,
hardware, decoding and template handling, releasing pinned environments, and
keeping per-sample outputs [1, 3]. hermeval is a tool for doing that: it
does not measure the effect again, it makes each of those inputs declared,
pinned and checked.

| Recommended in [1, 3] | In hermeval |
|---|---|
| Report engine, version, precision, hardware, decoding | The spec declares them; the manifest records what was observed |
| Release pinned environments | A Nix shell at one nixpkgs commit; hash-locked installs for vLLM and SGLang; the commit in every manifest |
| Say how templates are handled; apply the chat template outside the engine [1, 2] | `render = "hermeval"` applies the model's own template and sends finished text; the rendered prompt is hashed (text and tokens) and can be pinned |
| Same weights across engines | The weights the engine loaded are hashed, in a way that holds across engines' file layouts |
| Publish per-sample outputs for paired tests | Every raw response is stored; the report gives paired comparisons |
| Separate repeat variance from differences between setups | Repeats per spec; answers changed across repeats are reported |
| Control caching and batching | `cache_prompt`, `cold_start` and `batching.concurrency` are spec inputs |
| Align hidden engine defaults (repetition penalty, added start token) | The engine's own defaults are recorded; unexplained prompt tokens are reported; a check warns about Ollama's repetition penalty |
| Report disagreement, length and token-level divergence, not only the score | The report gives all of them when token probabilities are recorded |
| Report throughput, time to first token and inter-token latency [1] | Every answer is timed; streamed runs add the first-token and between-token times |
| Hosted services: provider, exact model, date, API parameters, system fingerprints; routers: routing, provider per request, fallbacks [1] | Recorded for `hosted` runs; the report flags a fingerprint that changed |
| Report mean accuracy, answer length and error bars over several runs [2] | Several seeds and repeats per spec; spread of score and of length |

## Install

With [Nix](https://nixos.org/download/), nothing needs installing. This
opens a shell with the `hermeval` command, llama.cpp (`llama-server`),
Ollama and uv, all fixed by this repository's `flake.lock`. Everything in it
comes ready-built, so nothing is compiled on your machine:

```sh
nix develop github:bharatsikka/hermeval
```

Runs made in that shell record the repository's commit, which identifies
the whole environment. To use an exact version, name its commit or tag:

```sh
nix develop github:bharatsikka/hermeval/<commit>
```

The browser UI is separate, because its one dependency is built on your
machine the first time (a minute or two). For the same shell with the UI:

```sh
nix develop github:bharatsikka/hermeval#ui
```

hermeval is also an ordinary Nix package. To run the command once, without
installing anything:

```sh
nix run github:bharatsikka/hermeval -- check run.toml
```

To have the command in a shell, for use with an engine you already have:

```sh
nix shell github:bharatsikka/hermeval
```

To install it into your profile:

```sh
nix profile install github:bharatsikka/hermeval
```

In your own flake, add hermeval as an input. Its overlay adds
`pkgs.hermeval` to your nixpkgs:

```nix
{
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
  inputs.hermeval.url = "github:bharatsikka/hermeval";

  outputs = { self, nixpkgs, hermeval }:
    let
      pkgs = import nixpkgs {
        system = "x86_64-linux";
        overlays = [ hermeval.overlays.default ];
      };
    in {
      devShells.x86_64-linux.default = pkgs.mkShell {
        packages = [ pkgs.hermeval ];
      };
    };
}
```

The package is the command line and the Python library. The same package
with the browser UI is `github:bharatsikka/hermeval#with-ui`:

```sh
nix run github:bharatsikka/hermeval#with-ui -- ui run.toml
```

Without Nix (Python 3.12 or later), install hermeval alone with pip and
bring your own engine:

```sh
pip install "git+https://github.com/bharatsikka/hermeval#subdirectory=pkg/python"
```

## Run an evaluation

There are two ways to describe an evaluation: in the browser, or by writing
the spec file yourself. Both produce the same file.

### In the browser

```sh
hermeval ui run.toml
```

The UI takes you through the engine, the model, the dataset, the prompt and
the settings, shows what is still missing at each step, and fills in the
hashes it observes. See [the UI guide](docs/ui.md) for a walk-through with
screenshots.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-7-checklist-review-dark.png">
  <img alt="The hermeval UI: the checklist" src="docs/images/ui-7-checklist-review.png">
</picture>

### By hand


The steps below use llama.cpp; the other engines differ only in step 3.

**1. Get a model and a dataset.** The model is a GGUF file (or, for vLLM and
SGLang, a model directory). The dataset is a JSON Lines file with one
question per line:

```json
{"question": "What is 2 + 3?", "answer": "#### 5"}
```

An answer counts as right when the last number in the model's reply equals
the number after `####` (the GSM8K convention).

**2. Hash them.**

```sh
hermeval weights model.gguf
shasum -a 256 questions.jsonl
```

**3. Start the engine.**

```sh
llama-server -m model.gguf --port 8080 -c 4096 -np 1 --alias my-model
```

**4. Write a spec**, `run.toml`, declaring every input:

```toml
[run]
name = "my-first-run"          # a label; not part of the spec's hash

[local]                        # where things are on this machine; not hashed
endpoint = "http://127.0.0.1:8080/v1"
dataset_path = "questions.jsonl"

[engine]
name = "llama.cpp"             # llama.cpp, ollama, vllm or sglang
version = "9190"
flags = "-c 4096 -np 1"

[model]
name = "my-model"              # the name the engine serves it under
format = "gguf"
quantisation = "Q4_K_M"
weights_sha256 = "..."         # from `hermeval weights`

[dataset]
name = "my-questions"
sha256 = "..."

[prompt]
system = "Solve the problem. End with the final number alone on the last line."
template = "{question}"

[settings]                     # sent with every request
temperature = 0.0
seed = 0
max_tokens = 512
cache_prompt = false           # llama.cpp: do not reuse work between requests
logprobs = true                # record token probabilities with each answer
top_logprobs = 5

[determinism]
repeats = 3
```

A fuller example, with every option explained, is
[experiments/feasibility/specs/example.toml](experiments/feasibility/specs/example.toml).

**5. Check it.** This goes through everything the run depends on, without
sending any question, and says what to do about each problem:

```sh
hermeval check run.toml
```

```text
ok       spec: has every required table
ok       dataset: the file matches the declared hash
ok       engine: llama.cpp answers at http://127.0.0.1:8080/v1
ok       weights: the engine loaded the declared weights
warning  prompt: 2 prompts render to 84 tokens; not pinned
         -> Add to [prompt]: tokens_sha256 = "fd5ce719..."
ok       repeatability: the settings ask for repeatable answers

hermetic: yes
```

A `BLOCKED` line stops the run (the engine is not running, a hash does not
match); a `warning` does not, but tells you what is left unpinned or
unrepeatable. `hermetic: yes` means the dataset and the weights are pinned
and the engine loaded those weights. `--json` gives the same list for other
programs.

**6. Run it.**

```sh
hermeval run run.toml --out results
```

Each run gets a directory named after the run and its spec hash, holding
`manifest.json` (the spec, what was observed, the hardware),
`responses.jsonl` (every answer with the engine's full reply, scored) and
`summary.json` (scores, lengths, timing). A run that stops continues where
it stopped when started again.

**7. Compare runs.** Change one thing in a copy of the spec (the
quantisation, the engine, the batching), run it, then:

```sh
hermeval report results/my-first-run-1a2b3c4d5e6f results/my-second-run-6f5e4d3c2b1a
```

The report gives each run's score with a bootstrap 95% interval, how its
answers held up across repeats, and its timing; then it compares each run
with the first on the same questions: the difference and whether it is
significant, how many answers differ, and, token by token, where the answers
part and how far the probabilities had drifted before that. `--format json`
and `--format csv` give the same numbers to other programs.

[What a run records, and what the report measures](docs/outputs.md)
explains every file, field and column.

### Other engines

| Engine | `engine.name` | To get repeatable answers | Notes |
|---|---|---|---|
| llama.cpp | `llama.cpp` | `cache_prompt = false` in `[settings]` | reports its weights file and rendered tokens |
| Ollama | `ollama` | `cold_start = true` in `[determinism]` | serves a reordered copy of an imported GGUF file, so pin it with `weights_sha256`; cannot report rendered tokens |
| vLLM | `vllm` | start it with `VLLM_BATCH_INVARIANT=1` | load the model from a local directory and pin it with `model.sha256`; reports rendered tokens |
| SGLang | `sglang` | start it with `--enable-deterministic-inference` | load the model from a local directory; cannot report rendered tokens |
| A hosted service or router | `hosted` | cannot be made repeatable from outside | never hermetic; see [hosted services](docs/outputs.md#hosted-services-and-routers) |

vLLM and SGLang are not built by Nix. On a Linux machine with an NVIDIA
GPU, uv installs them from lock files in this repository that fix the
version and hash of every package (vLLM 0.33.0, SGLang 0.5.23):

```sh
git clone https://github.com/bharatsikka/hermeval
cd hermeval
nix develop
cd engines/vllm
uv sync --locked
```

To send several requests at once, set `concurrency` in a `[batching]` table.
The engine then batches them, and an answer can depend on what else is in
the batch.

## What a spec pins

| Input | In the spec | Checked against |
|---|---|---|
| Weights | `model.weights_sha256` (GGUF) or `model.sha256` (a file or a model directory) | what the engine reports loading |
| Dataset | `dataset.sha256` | the file |
| Rendered prompt | `prompt.tokens_sha256` (optional) | the tokens the engine renders (llama.cpp, vLLM) |
| Who applies the chat template | `prompt.render` (`engine` or `hermeval`) | with `hermeval`: the template's hash (`prompt.chat_template_sha256`) and the finished text (`prompt.text_sha256`) |
| Settings | `[settings]`, sent with every request | |
| Requests in flight | `batching.concurrency` | |
| Reused work | `cache_prompt = false` (llama.cpp), `determinism.cold_start = true` (Ollama) | |
| Seeds | `settings.seed`, or `determinism.seeds` for several | |
| Timing | `settings.stream = true` for time to first token and between tokens | |
| Engine | `engine.name`, `engine.version`, `engine.flags` | the version against what the engine reports |
| Settings the engine applies on its own | recorded from the engine | `hermeval check` warns when the spec leaves one to the engine |

A run's manifest says `hermetic: true` only when the weights and dataset
hashes are declared and the weights the engine loaded match.

## Develop

```sh
git clone https://github.com/bharatsikka/hermeval
cd hermeval
nix develop .#dev
```

gives Python with the package from source, pytest and ruff.

Everything is built and tested by Nix. One command builds the package
(which runs its tests), builds it again with the UI, and runs ruff; CI runs
exactly this, on Linux for every pull request and on macOS on request:

```sh
nix flake check -L
```

Changes reach `main` through pull requests, never by a direct push: make a
branch, push it, open a pull request, and merge it (squashed) once CI
passes. A hook refuses pushes to `main`; enable it once in each checkout:

```sh
git config core.hooksPath .githooks
```

## Where things are

| Path | What |
|---|---|
| `pkg/python/` | the `hermeval` Python package |
| `engines/` | uv lock files for the engines Nix does not build (vLLM, SGLang) |
| `tools/install-nix.sh` | installs Nix on a rented machine that is a container |
| `docs/` | guides: [the UI](docs/ui.md), [what a run records and what the report measures](docs/outputs.md) |
| `experiments/` | experiments made with hermeval: specs, results, notes |
| `flake.nix` | the packages (with and without the UI), the shells, the checks CI runs |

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

Apache-2.0.
