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
| `docs` | the documentation site builds with no warning (a broken link between pages, a page left out of the contents, a docstring Sphinx cannot read) |
| `shell-default`, `shell-ui`, `shell-dev` | every `nix develop` shell builds |
| `consistency` | one version everywhere, no broken link in the docs, a valid example spec, engine lock files for their shells' Python, `llms.txt` and `AGENTS.md` naming only pages, commands and flake outputs that exist |
| `ruff`, `licence`, `citation` | lint and formatting; a licence header on every source file; a valid `CITATION.cff` |

The Python tests (over 550) cover the edge cases too: broken or truncated
files, datasets missing fields, typos in a spec, engines that drop the connection or answer
with something that is not JSON, stopping and resuming, and result files
written by older versions. CI runs the whole check on Linux (x86_64 and
ARM) for every pull request that is not a draft, on every push to `main`,
and every Monday.
The macOS check runs on a pull request that changes `flake.nix` or
`flake.lock`, on a release tag, and by hand (`gh workflow run macos.yml
--ref <branch>`). Open a pull request as a draft while still pushing to
it, and push commits together rather than one at a time: each push is a
run. Intel Macs, which the Nix that CI installs no longer supports, are
checked by hand (`nix flake check -L` on one) before a release.

A small parity check (`.github/workflows/parity.yml`) runs hermeval's
`suite core` and lm-evaluation-harness 0.4.13 on the reference engine, and
fails unless every prompt, verdict, pick, answer and log-probability is the
same (`experiments/parity-core/check.py`). It runs on the first question of
every task on a pull request that changes what the suite's numbers depend
on, and on the first 3 every Monday and by hand (`gh workflow run
parity.yml --ref <branch>`). It prints each lane's latest line every two
minutes, and keeps the lanes' logs as an artifact; the full run is described in
[the parity method](../experiments/parity-core/README.md).

The documentation site (https://bharatsikka.github.io/hermeval/) is built
by Sphinx from the repository's own Markdown and the package's docstrings
(`site/conf.py`, `site/index.md` for its contents): `nix build .#docs`
puts it in `./result`. Every push to `main` that changes a page publishes
it (`.github/workflows/pages.yml`). A new guide in `docs/` needs a line in
`site/index.md`'s contents, or the build fails.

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
