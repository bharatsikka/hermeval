# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Prepare a release: set the version everywhere and date the changelog.

    python3 tools/release.py 0.2.0

It changes, in place:

- `pkg/python/pyproject.toml`: the version (the flake reads it from here)
- `pkg/python/src/hermeval/__init__.py`: `__version__`
- `CITATION.cff`: `version` and `date-released`
- `README.md`: the version in the BibTeX entry and the status line
- `docs/install.md`, `docs/offline.md`: the examples that pin a tag
  (`github:bharatsikka/hermeval/v<version>`)
- `README.md`: the quick start's example spec, downloaded from the tag
  (`raw.githubusercontent.com/bharatsikka/hermeval/v<version>/...`), so
  that it matches the released version
- `engines/transformers/uv.lock`: hermeval's own version, which the lock
  records (`uv sync --locked` refuses a lock that names another one; re-run
  `uv lock` there when hermeval's dependencies change)
- `CHANGELOG.md`: the "Unreleased" section becomes this version's, dated
  today, with a new empty "Unreleased" above it

Then commit on a branch, open a pull request, and after it is merged tag
the merge commit (see docs/releasing.md). With `--root`, it works on
another copy of the repository (the flake's `consistency` check uses this).
"""

import argparse
import datetime
import pathlib
import re
import sys
import tomllib

SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def parse(version: str) -> tuple[int, int, int]:
    match = SEMVER.match(version)
    if not match:
        raise ValueError(f"{version!r} is not a version like 1.2.3")
    return tuple(int(part) for part in match.groups())


def replace_one(path: pathlib.Path, pattern: str, replacement: str) -> None:
    text = path.read_text()
    new, count = re.subn(pattern, replacement, text, count=1, flags=re.M)
    if count != 1:
        raise ValueError(f"{path}: did not find {pattern!r}")
    path.write_text(new)


def release(root: pathlib.Path, version: str, today: str) -> str:
    """Set `version` everywhere under `root`; return the previous version."""
    pyproject = root / "pkg/python/pyproject.toml"
    current = tomllib.loads(pyproject.read_text())["project"]["version"]
    if parse(version) <= parse(current):
        raise ValueError(f"{version} is not after the current version {current}")

    changelog = root / "CHANGELOG.md"
    text = changelog.read_text()
    unreleased = re.search(r"^## \[Unreleased\]\n(.*?)(?=^## \[|^\[Unreleased\]:)", text, re.S | re.M)
    if not unreleased or not unreleased.group(1).strip():
        raise ValueError("CHANGELOG.md: the Unreleased section is empty; say what changed first")

    replace_one(pyproject, r'^version = "[^"]+"', f'version = "{version}"')
    replace_one(
        root / "pkg/python/src/hermeval/__init__.py",
        r'^__version__ = "[^"]+"',
        f'__version__ = "{version}"',
    )
    citation = root / "CITATION.cff"
    replace_one(citation, r"^version: .*$", f"version: {version}")
    if re.search(r"^date-released: ", citation.read_text(), re.M):
        replace_one(citation, r"^date-released: .*$", f'date-released: "{today}"')
    else:
        replace_one(citation, r"^(version: .*)$", f'\\1\ndate-released: "{today}"')
    readme = root / "README.md"
    replace_one(readme, r"^  version = \{[^}]+\},", f"  version = {{{version}}},")
    replace_one(readme, r"^Status: ([a-z]+) \([^)]+\)", f"Status: \\1 ({version})")
    for page in ("docs/install.md", "docs/offline.md"):
        path = root / page
        page_text, count = re.subn(
            r"github:bharatsikka/hermeval/v\d+\.\d+\.\d+",
            f"github:bharatsikka/hermeval/v{version}",
            path.read_text(),
        )
        if not count:
            raise ValueError(f"{path}: no github:bharatsikka/hermeval/v<version> example")
        path.write_text(page_text)
    replace_one(
        readme,
        r"raw\.githubusercontent\.com/bharatsikka/hermeval/v\d+\.\d+\.\d+/examples/quickstart\.toml",
        f"raw.githubusercontent.com/bharatsikka/hermeval/v{version}/examples/quickstart.toml",
    )
    replace_one(
        root / "engines/transformers/uv.lock",
        r'^(name = "hermeval"\nversion = )"[^"]+"',
        f'\\1"{version}"',
    )

    # The changelog: date this version, open a new Unreleased section, and
    # point the links at the comparisons on GitHub.
    base = "https://github.com/bharatsikka/hermeval"
    text = text.replace(
        "## [Unreleased]\n", f"## [Unreleased]\n\n## [{version}] - {today}\n", 1
    )
    links = re.search(r"^\[Unreleased\]: .*$", text, re.M)
    previous_tag = re.search(rf"^\[(\d+\.\d+\.\d+)\]: ", text, re.M)
    since = f"v{previous_tag.group(1)}" if previous_tag else None
    new_links = f"[Unreleased]: {base}/compare/v{version}...HEAD\n"
    new_links += (
        f"[{version}]: {base}/compare/{since}...v{version}"
        if since
        else f"[{version}]: {base}/releases/tag/v{version}"
    )
    text = text[: links.start()] + new_links + text[links.end() :]
    changelog.write_text(text)
    return current


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("version", help="the new version, for example 0.2.0")
    parser.add_argument("--root", default=pathlib.Path(__file__).resolve().parent.parent)
    parser.add_argument("--date", default=datetime.date.today().isoformat())
    options = parser.parse_args()
    try:
        current = release(pathlib.Path(options.root), options.version, options.date)
    except ValueError as error:
        sys.exit(f"release: {error}")
    print(f"{current} -> {options.version}. Next: commit on a branch, open a pull request,")
    print(f"and after it is merged: git tag -a v{options.version} -m 'hermeval {options.version}'")
    print(f"then: git push origin v{options.version} (the release workflow does the rest)")


if __name__ == "__main__":
    main()
