# Releasing hermeval

hermeval uses [semantic versioning](https://semver.org/). While the version
starts with 0, a new minor version (0.x.0) may change the spec format, the
output files or the command line; a new patch version (0.x.y) only fixes and
adds. Every run's manifest records the version and the exact commit, so a
result can always be traced to the code that produced it.

## Where the version lives

| File | What |
|---|---|
| `pkg/python/pyproject.toml` | the version; the flake reads it from here |
| `pkg/python/src/hermeval/__init__.py` | `__version__`, for the Python package |
| `CITATION.cff` | `version` and `date-released` |
| `README.md` | the BibTeX entry and the status line |
| `CHANGELOG.md` | a dated section per version |

`nix flake check` fails if they disagree, and it runs the release script on
a copy of the repository to make sure the script keeps them in step.

## Between releases

Every pull request that changes what users see adds a line to the
"Unreleased" section of `CHANGELOG.md`, under Added, Changed or Fixed.

## Making a release

1. On a branch, set the version everywhere and date the changelog:

   ```sh
   python3 tools/release.py 0.2.0
   ```

2. Commit, push, open a pull request, run the macOS check on its branch
   (`gh workflow run macos.yml --ref <branch>`), and merge it once both
   pass.

3. Tag the merge commit on `main` and push the tag:

   ```sh
   git checkout main && git pull
   git tag -a v0.2.0 -m "hermeval 0.2.0"
   git push origin v0.2.0
   ```

   The release workflow checks that the tag matches the version, runs every
   check, and publishes a GitHub release with that version's changelog
   section as its notes.

4. Anyone can then use exactly this version, for example
   `nix run github:bharatsikka/hermeval/v0.2.0#ui`, or the tag as a flake
   input.

PyPI is not used yet; it comes when the repository is public.
