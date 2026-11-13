# Hermetic LLM evaluation (working name)

An evaluation run (fixed questions, model answers, a score) should be
hermetic: every input that can change the score is declared and pinned, as
in a Nix build. That covers the model weights (by content hash, with format
and quantisation), the inference engine and its version, the dataset, the
sampling settings, the rendered prompt, and a record of the hardware.

Status: the runner and the analysis work and are tested against a fake
engine; no real model has been run yet. The first goal is the feasibility
experiment in [experiments/feasibility](experiments/feasibility/README.md).

## Use

Inside an engine's shell, with the engine serving a model:

```sh
python -m hermetic_eval weights path/to/model.gguf
python -m hermetic_eval hash experiments/feasibility/specs/example.toml
python -m hermetic_eval check experiments/feasibility/specs/example.toml
python -m hermetic_eval run experiments/feasibility/specs/example.toml --out experiments/feasibility/results
python -m hermetic_eval report experiments/feasibility/results/<baseline> experiments/feasibility/results/<other>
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
nix develop .#vllm-metal   # vLLM on Apple Silicon (aarch64 macOS only)
```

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
| `pkg/python/` | the `hermetic_eval` Python package |
| `experiments/feasibility/` | the first experiment: specs and results |

## Licence

Apache-2.0.
