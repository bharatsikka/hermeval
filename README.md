# hermeval

Hermetic LLM evaluation. An evaluation run (fixed questions, model answers, a
score) should be hermetic: every input that can change the score is declared
and pinned, as in a Nix build. That covers the model weights (by content
hash, with format and quantisation), the inference engine and its version,
the dataset, the sampling settings, the rendered prompt, and a record of the hardware.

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
| Release pinned environments | A Nix bundle at one nixpkgs commit; hash-locked installs for vLLM and SGLang; the bundle's commit in every manifest |
| Say how templates are handled | The rendered prompt is hashed as tokens and can be pinned in the spec |
| Same weights across engines | The weights the engine loaded are hashed, in a way that holds across engines' file layouts |
| Publish per-sample outputs for paired tests | Every raw response is stored; the report gives paired comparisons |
| Separate repeat variance from differences between setups | Repeats per spec; answers changed across repeats are reported |
| Control caching and batching | `cache_prompt`, `cold_start` and `batching.concurrency` are spec inputs |

Status: the runner, the checks and the report work, and have been run on
llama.cpp and Ollama on a CPU. vLLM and SGLang are supported and tested
against a fake engine, but have not yet been run on a GPU. A paper is on
hold until the tool is proven; see
[experiments/feasibility](experiments/feasibility/README.md).

## Use

Inside an engine's shell (see Environments), with the engine serving a model:

```sh
python -m hermeval weights path/to/model.gguf
python -m hermeval hash experiments/feasibility/specs/example.toml
python -m hermeval check experiments/feasibility/specs/example.toml
python -m hermeval run experiments/feasibility/specs/example.toml --out experiments/feasibility/results
python -m hermeval report experiments/feasibility/results/<baseline> experiments/feasibility/results/<other>
```

`weights` prints a model file's hash and, for GGUF files, a hash of its
contents that does not depend on their order in the file. `check` asks the
running engine which weights it loaded and says whether the spec is hermetic,
without running anything.

`run` writes `manifest.json` (the spec, its hash, the observed environment)
and `responses.jsonl` (every raw response, scored). A run that stops
continues where it stopped. `report` prints each run's score with a bootstrap
95% interval and how many answers changed across repeats, then compares each
run with the first on the same items.

## Environment

The pinned environment is a bundle, `hermeval-bundle`, in the Nix overlay
repository `nix-overlay-sikkabais` (private): Python 3.12, llama.cpp, Ollama
and uv, at one nixpkgs commit. Enter its shell from this repository's root:

```sh
nix develop /path/to/nix-overlay-sikkabais#hermeval
```

Every run's manifest records the bundle's name and the overlay's commit.

vLLM and SGLang are not built by Nix. uv installs them, with the bundle's
Python, from lock files here that fix the version and hash of every package
(vLLM 0.33.0, SGLang 0.5.23):

```sh
cd engines/vllm
uv sync --locked
```

These two installs are locked but have not yet been run on a GPU.

To work on hermeval itself, without an engine:

```sh
nix develop
```

## What a spec pins

| Input | In the spec | Checked against |
|---|---|---|
| Weights | `model.weights_sha256` (GGUF) or `model.sha256` (a file or a model directory) | what the engine reports loading |
| Dataset | `dataset.sha256` | the file |
| Rendered prompt | `prompt.tokens_sha256` (optional) | the tokens the engine renders (llama.cpp, vLLM) |
| Settings | `[settings]`, sent with every request | |
| Requests in flight | `batching.concurrency` | |
| Reused work | `cache_prompt = false` (llama.cpp), `determinism.cold_start = true` (Ollama) | |
| Engine | `engine.name`, `engine.version`, `engine.flags` | recorded, not yet checked |

A run's manifest says `hermetic: true` only when the weights and dataset
hashes are declared and the weights the engine loaded match.

## Test

```sh
nix flake check -L
```

CI runs that check, then `ruff check` and `ruff format --check`, on every
push to `main` and every pull request.

Or, inside a shell:

```sh
cd pkg/python
python -m pytest
ruff check .
```

## Changing hermeval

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
| `experiments/feasibility/` | the first experiment: specs, results, the GPU plan |
| `engines/` | uv lock files for the engines Nix does not build (vLLM, SGLang) |
| `tools/install-nix.sh` | installs Nix on a rented machine that is a container |
| `flake.nix` | builds and tests the package; a shell for working on it |

## References

1. D. Pape, J. Evertz, L. Schönherr. "The Silent Hyperparameter: Quantifying
   the Impact of Inference Backends on LLM Reproducibility." arXiv:2605.19537,
   2026.
2. Yuan et al. "Understanding and Mitigating Numerical Sources of
   Nondeterminism in LLM Inference." arXiv:2506.09501, 2025.
3. S. Masoudian, P. Shafaei, M. Swain, M. Schedl. "What We Observe as LLM
   Behavior Can Be a Side-effect of Inference Backend." arXiv:2608.04714,
   2026.
4. L. Cooper, S. Jeong, H. Jeon, J. Young, H. Kim. "Accelerating the
   Mitigation of LLM Inference Nondeterminism Across GPU Architectures."
   arXiv:2609.25624, 2026.
5. "LLM-42: Enabling Determinism in LLM Inference with Verified
   Speculation." arXiv:2601.17768, 2026.
6. Thinking Machines Lab. "Defeating Nondeterminism in LLM Inference." 2025.
7. vLLM documentation, "Batch invariance"
   (https://docs.vllm.ai/en/stable/features/batch_invariance/).
8. "Towards Deterministic Inference in SGLang and Reproducible RL Training."
   LMSYS blog, 2025
   (https://www.lmsys.org/blog/2025-09-22-sglang-deterministic).

hermeval uses the deterministic modes of [7] and [8] and checks what they
achieve; it does not implement deterministic kernels [4, 5, 6].

## Licence

Apache-2.0.
