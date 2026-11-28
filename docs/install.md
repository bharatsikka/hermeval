# Installing hermeval

How to get hermeval: with Nix (recommended, everything pinned) or with pip. Back to the [README](../README.md).

## Installation

hermeval is a Nix flake and a Python package.

### Nix

| Command | Gives you |
|---|---|
| `nix run github:bharatsikka/hermeval#ui` | the browser UI, straight away, on `run.toml` in the current folder (`#ui -- my.toml` for another spec) |
| `nix run github:bharatsikka/hermeval -- <command>` | `hermeval`, run once without installing (`-- --help` lists the commands) |
| `nix develop github:bharatsikka/hermeval` | a shell with `hermeval`, llama.cpp, Ollama and uv |
| `nix develop github:bharatsikka/hermeval#ui` | the same shell, with the browser UI |
| `nix develop github:bharatsikka/hermeval#hub` | the UI shell with pyarrow, for `hermeval fetch-dataset` on Parquet datasets. On Linux every shell has pyarrow already (from nixpkgs' binary cache); on Apple Silicon Macs this one builds Apache Arrow from source the first time, which takes a while. Not on Intel Macs, where nixpkgs marks Arrow broken; there `fetch-dataset` uses pyarrow's own wheel through uv |
| `nix shell github:bharatsikka/hermeval` | `hermeval` in your shell, for an engine you already have |
| `nix profile install github:bharatsikka/hermeval` | `hermeval` installed in your profile |

Add `/<commit>` or `/<tag>` after the repository name for an exact version
(for example `github:bharatsikka/hermeval/v0.6.17`). Nix remembers where a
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

**A pip install reaches *verified* at most, not *hermetic*.** Everything
works the same way: the weights, the dataset and the prompts are hashed and
checked against the engine, the settings are checked, and runs are compared
answer by answer. But *hermetic* also needs hermeval's own environment
pinned (the Python and every library, exactly as one commit specifies), and
today only Nix provides that: pip installs whatever versions the machine
resolves. The checklist says so ("environment: not in hermeval's Nix
environment") with the fix, which is to run the same spec in `nix develop
github:bharatsikka/hermeval`. Accepting a locked pip environment (installed
from a lock file with hashes, and checked at run time) is a known
limitation that may be lifted; see the [roadmap](roadmap.md).

For llama.cpp and Ollama built for NVIDIA GPUs, and for vLLM and SGLang, see [Supported engines](engines.md).
