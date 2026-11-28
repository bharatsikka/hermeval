# Developing hermeval

Building, testing and changing hermeval. Back to the [README](../README.md); see also [CONTRIBUTING](../CONTRIBUTING.md).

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

The Python tests (over 550) cover the edge cases too: broken or truncated
files, datasets missing fields, typos in a spec, engines that drop the connection or answer
with something that is not JSON, stopping and resuming, and result files
written by older versions. CI runs the whole check on Linux for every pull
request that is not a draft (not again after the merge: the pull request's
run checked the change). The macOS check runs by hand, `gh workflow run
macos.yml --ref <branch>`: for a change to `flake.nix` or `flake.lock`, and
before a release. Open a pull request as a draft while still pushing to it,
and push commits together rather than one at a time: each push is a run.

Before a commit, `gitleaks git --config .gitleaks.toml .` scans the history
for secrets (in `nix shell nixpkgs#gitleaks`); the configuration allows the
SHA-256 hashes hermeval records, which look like keys to its generic rule.

Changes reach `main` through pull requests. Enable the hook that refuses
direct pushes once per checkout: `git config core.hooksPath .githooks`.

| Path | Contents |
|---|---|
| `pkg/python/` | the `hermeval` Python package and its tests |
| `engines/` | uv lock files for vLLM, SGLang and the reference engine |
| `docs/` | the guides; `docs/images/` holds the UI screenshots and the logo |
| `experiments/` | specs, results and notes of experiments made with hermeval |
| `tools/install-nix.sh` | installs Nix on a container machine (rented GPUs) |
| `flake.nix` | packages, shells, overlay and checks |

The logo is a sealed glass ampoule with a check mark: hermetic, and
checked. `docs/images/logo.svg` and `logo-dark.svg` are the mark with the
name, for light and dark backgrounds; `logo-mark.svg` is the mark alone;
`social-preview.png` (1280 × 640) is for the repository's social preview
(Settings, General). The UI draws the same mark in its header, in the
theme's colours, and uses it as the browser tab's icon
(`pkg/python/src/hermeval/ui/_app.py`). Its teal is the UI's brand colour,
`#0e5a6b` (`#5fb8c9` on dark backgrounds).

The project's status is on the [README](../README.md#development).
