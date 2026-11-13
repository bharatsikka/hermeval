# Hermetic LLM evaluation (working name)

An evaluation run (fixed questions, model answers, a score) should be
hermetic: every input that can change the score is declared and pinned, as
in a Nix build. That covers the model weights (by content hash, with format
and quantisation), the inference engine and its version, the dataset, the
sampling settings, the rendered prompt, and a record of the hardware.

Status: scaffold only. The first goal is the feasibility experiment in
[experiments/feasibility](experiments/feasibility/README.md).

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
