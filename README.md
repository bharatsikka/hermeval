# hermeval

**Trustworthy LLM evaluations: every input that can change a score is
written down, checked, and comparable.**

When people compare AI models, they give each one an exam (a list of
questions with known answers) and count the right answers. Research has
shown that the same model on the same exam can score quite differently
depending on the program that runs it and on settings nobody recorded.
hermeval runs your evaluation so that none of that goes unnoticed: it pins
every input, checks them before the run, and shows exactly where two
results differ.

**New to this?** Read [hermeval, explained simply](docs/explained.md): what
an evaluation is, why scores move, what the research found, and how
hermeval helps, without any jargon.

## What it does

- **Records everything** a result depends on: the model file, the engine
  and its version, the questions, every setting, the exact prompt, the
  hardware, and the software environment.
- **Checks instead of trusting.** It asks the engine which model it actually
  loaded and compares fingerprints (hashes) with what you declared, and
  stops if they differ.
- **Warns about hidden settings** that engines apply on their own, which
  research found behind the largest score differences.
- **Can wrap the questions itself**, using the template stored in the model
  file, so every engine receives exactly the same text.
- **Repeats and compares**: whether answers repeat, how many changed
  between two runs, the exact word where they part, and whether a score
  difference is larger than the score's own uncertainty.
- **Works with** llama.cpp, Ollama, vLLM, SGLang, and hosted services, from
  the command line or a browser UI.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-7-checklist-review-dark.png">
  <img alt="The hermeval UI: the checklist says what each problem is and how to fix it" src="docs/images/ui-7-checklist-review.png">
</picture>

## Quick start

With [Nix](https://nixos.org/download/) installed, this opens a shell with
hermeval, llama.cpp and Ollama, all at fixed versions:

```sh
nix develop github:bharatsikka/hermeval#ui
```

You need a model (any GGUF file) and your questions, one per line in a
file such as `questions.jsonl`:

```json
{"question": "What is 2 + 3?", "answer": "#### 5"}
```

Start an engine with the model:

```sh
llama-server -m model.gguf --port 8080 --alias my-model
```

Then describe your evaluation in the browser; it creates `run.toml` and
tells you what is missing:

```sh
hermeval ui run.toml
```

Run it, and compare two runs:

```sh
hermeval run run.toml --out results
```

```sh
hermeval report results/first-run-… results/second-run-…
```

## What the research found, and what we found

| Finding | Source |
|---|---|
| The engine alone moved benchmark scores by up to 16.6 points, with weights, settings and hardware held fixed | [1] |
| The largest gaps came from hidden defaults, such as Ollama's repetition penalty and a start token it adds; fixing them recovered up to about 12 points | [1] |
| Rounding differences from batch size, number and type of GPUs changed a reasoning model's score by up to 9 points, even with greedy decoding | [2] |
| About 39% of the variation people see comes from the engine | [3] |
| On our laptop, a quarter of llama.cpp's answers changed between two identical runs, because it reused work between questions; switching that off made every answer repeat | this repository |
| Setting Ollama's repetition penalty to 1.0 halved its differences from llama.cpp on the same weights (70% to 35% of answers), and cut right/wrong flips from 20% to 5% | this repository |
| When hermeval applied the chat template itself, each engine gave the same answers as with its own templating, token for token (no answer differed; log-probability difference 0.0000) | this repository |

Our own numbers come from 10 to 20 questions on a small model; they show
the tool working, not general results. Details are in
[experiments/feasibility](experiments/feasibility/README.md).

## Install

### A shell with everything

The quick start above uses the shell with the browser UI. Without the UI,
the shell needs nothing built on your machine:

```sh
nix develop github:bharatsikka/hermeval
```

Runs made in a hermeval shell record the repository's commit, which
identifies the whole environment. To use an exact version, name its commit
or tag: `nix develop github:bharatsikka/hermeval/<commit>`.

### As a Nix package

hermeval is also an ordinary Nix package: the `hermeval` command and the
Python library, with no engines. To run the command once, without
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
  inputs.hermeval.url = "github:bharatsikka/hermeval";
  # hermeval's own nixpkgs, which it is tested with
  inputs.nixpkgs.follows = "hermeval/nixpkgs";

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

Each of these was checked on a clean environment: `nix run`, `nix build`
with the program run outside any shell, `nix profile install`, a separate
flake using the overlay, and the UI started from the `with-ui` package
alone. `nix flake check` builds the package through the overlay too, so CI
keeps it working.

### Without Nix

With Python 3.12 or later, install hermeval with pip and bring your own
engine:

```sh
pip install "git+https://github.com/bharatsikka/hermeval#subdirectory=pkg/python"
```

## Run an evaluation

You can describe an evaluation in the browser (`hermeval ui run.toml`; see
[the UI guide](docs/ui.md)) or write the spec file yourself. Both produce
the same file. By hand:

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

## How hermeval follows the research

The studies above recommend reporting the engine, its version, precision,
hardware, decoding and template handling, releasing pinned environments,
and keeping every answer [1, 3]. hermeval does not measure the effect
again; it makes each of those inputs declared, pinned and checked.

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

## Documentation

| Guide | For |
|---|---|
| [hermeval, explained simply](docs/explained.md) | anyone: what evaluations are, why scores move, how hermeval helps |
| [The UI guide](docs/ui.md) | using the browser UI, with screenshots |
| [What a run records](docs/outputs.md) | every file, field, setting and measure, and which study it comes from |
| [Licences](docs/licences.md) | the licences of everything hermeval uses |
| [The first experiment](experiments/feasibility/README.md) | what we ran and found |

## Develop

```sh
git clone https://github.com/bharatsikka/hermeval
cd hermeval
nix develop .#dev
```

gives Python with the package from source, pytest and ruff.

Everything is built and tested by Nix. One command builds the package
(which runs its tests), builds it again with the UI and through the overlay,
and runs ruff; CI runs exactly this, on Linux for every pull request and on
macOS on request:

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
| `docs/` | the guides listed above |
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

Apache-2.0. The licences of everything hermeval uses are listed in
[docs/licences.md](docs/licences.md).
