# hermeval

Hermetic LLM evaluation. An evaluation run (fixed questions, model answers, a
score) should be hermetic: every input that can change the score is declared
and pinned, as in a Nix build. That covers the model weights (by content
hash, with format and quantisation), the inference engine and its version,
the dataset, the sampling settings, the rendered prompt, and a record of the hardware.

Status: the runner and the analysis work and are tested against a fake
engine; no real model has been run yet. The first goal is the feasibility
experiment in [experiments/feasibility](experiments/feasibility/README.md).

## Use

Inside an engine's shell, with the engine serving a model:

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

## Shells

Each engine has its own pinned environment, entered from the repository root:

```sh
nix develop                # base: Python, tests, analysis; no engine
nix develop .#llama-cpp    # llama.cpp (llama-server)
nix develop .#ollama       # Ollama
nix develop .#vllm         # vLLM with CUDA (x86_64 Linux only)
nix develop .#sglang       # SGLang with CUDA (x86_64 Linux only)
nix develop .#vllm-metal   # vLLM on Apple Silicon (aarch64 macOS only)
```

vLLM and SGLang are not built by Nix. Their shells pin Python and uv, and uv
installs the engine from a lock file that fixes the version and hash of every
package (vLLM 0.33.0, SGLang 0.5.23):

```sh
nix develop .#vllm
cd engines/vllm
uv sync --locked
```

These two installs are locked but have not yet been run on a GPU.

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

Or, inside a shell:

```sh
cd pkg/python
python -m pytest
ruff check .
```

## Where things are

| Path | What |
|---|---|
| `flake.nix`, `default.nix` | the flake; `default.nix` lists the engine bundles |
| `bundles/<engine>/` | what each bundle contains: interpreter, Python packages, tools, platforms |
| `environments/` | the Python interpreters a bundle may select, with asserted versions |
| `overlays/` | builds the bundles from those lists |
| `pkgs/python-packages/by-name/` | Python packages nixpkgs does not provide, including this one |
| `pkg/python/` | the `hermeval` Python package |
| `engines/` | uv lock files for the engines Nix does not build (vLLM, SGLang) |
| `experiments/feasibility/` | the first experiment: specs and results |

## Licence

Apache-2.0.
