# The Nix flake

Everything hermeval's flake provides, and how it is pinned. Back to the
[README](../README.md). For installing with Nix in the first place, see
[Installing hermeval](install.md); for why Nix matters to the levels, see
[pip or Nix?](install.md#pip-or-nix).

## Pinning

| | |
|---|---|
| nixpkgs | `nixpkgs-26.05-darwin`, the last nixpkgs branch that supports Intel Macs (it gets security fixes until the end of 2026), at the commit in `flake.lock` |
| Python | 3.12, from that nixpkgs |
| Systems | `x86_64-linux`, `aarch64-linux`, `aarch64-darwin` (Apple silicon), `x86_64-darwin` (Intel Macs). CI checks `x86_64-linux` and `aarch64-darwin`; `aarch64-linux` is not tested yet |
| hermeval's environment | the shells and the `nix run` apps set `HERMEVAL_NIX_REVISION` to the flake's commit, which every run's manifest records; with a clean commit and hermeval running from the Nix store, the checklist counts hermeval's environment as pinned, which *hermetic* needs |

Add `/<tag>` or `/<commit>` after the repository to use an exact version,
for example `nix run github:bharatsikka/hermeval/v0.7.0#ui`. Without it,
Nix uses `main` (and remembers where it pointed for an hour; `--refresh`
gets the latest sooner).

## Apps (`nix run`)

| Command | What it runs |
|---|---|
| `nix run github:bharatsikka/hermeval -- <command>` | `.#default`: the `hermeval` command line, once, without installing (`-- --help` lists the commands) |
| `nix run github:bharatsikka/hermeval#ui` | `.#ui`: the browser UI, on `run.toml` in the current folder (`#ui -- my.toml` for another spec) |

Both put uv on the path, at the flake's Python, so that `hermeval
fetch-dataset` can read Parquet with pyarrow's wheel where hermeval's own
environment has no pyarrow.

## Shells (`nix develop`)

| Shell | Systems | What it has |
|---|---|---|
| `.#default` | all | `hermeval`, llama.cpp and Ollama at the flake's nixpkgs commit, uv, GNU coreutils; pyarrow on Linux |
| `.#ui` | all | the same, with `hermeval ui` |
| `.#hub` | all but Intel Macs | `.#ui` with pyarrow, for `hermeval fetch-dataset` on Parquet datasets (on Apple silicon it builds Apache Arrow from source the first time) |
| `.#gpu` | `x86_64-linux` | `hermeval` with llama.cpp and Ollama built for NVIDIA GPUs (from the NixOS CUDA cache) |
| `.#sglang` | `x86_64-linux` | `hermeval`, uv and NVIDIA's compiler (`CUDA_HOME`, nvcc, ninja) for the kernels SGLang compiles when it starts; no llama.cpp or Ollama |
| `.#dev` | all | for working on hermeval: Python with the package's dependencies, pytest and ruff, and the checkout's source on `PYTHONPATH` |

On Linux, the shells link only the NVIDIA driver's libraries from the
machine (in `~/.cache/hermeval/nvidia-driver`), so that Python wheels with
CUDA find them without loading the machine's C library. vLLM, SGLang and
the transformers reference engine are installed by uv from the lock files
in `engines/` ([Supported engines](engines.md)).

## Packages (`nix build`, `nix shell`, `nix profile install`)

| Package | What it is |
|---|---|
| `.#default` | the `hermeval` command line, built with its tests |
| `.#with-ui` | the same, with the browser UI (Shiny) |
| `.#docs` | this documentation site, as HTML |
| `.#ci-deps` | what CI builds first and keeps in its cache (Shiny and the dependencies nixpkgs' binary cache lacks for Python 3.12) |

`nix shell` and `nix profile install` run hermeval from the Nix store but
not from the flake's shell or app, so the checklist says its environment is
not checked as pinned; use `nix run` or `nix develop` for *hermetic*.

## The overlay

`overlays.default` adds `pkgs.hermeval` (the command line) to your own
nixpkgs:

```nix
{
  inputs.hermeval.url = "github:bharatsikka/hermeval/v0.7.0";
  outputs = { nixpkgs, hermeval, ... }: {
    # in a NixOS module, a devShell or a package set:
    #   pkgs = import nixpkgs { overlays = [ hermeval.overlays.default ]; ... };
    #   then pkgs.hermeval
  };
}
```

The overlay builds hermeval with *your* nixpkgs' Python and libraries, not
the flake's pins, so the result is the same code in a different
environment.

## Checks (`nix flake check`)

`nix flake check -L` is what CI runs; [Developing hermeval](development.md)
lists every check. Building a package runs its tests, so the checks also
run hermeval's whole test suite in the Nix sandbox.
