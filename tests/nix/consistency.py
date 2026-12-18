# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Things that must agree across the repository: the version everywhere it
is written, the links in the documentation, the usage guide's example spec, and
the engine lock files' Python. Run by the flake's `consistency` check."""

import pathlib
import re
import sys
import tomllib

root = pathlib.Path(sys.argv[1])
problems = []

# One version everywhere.
versions = {
    "pyproject.toml": tomllib.loads((root / "pkg/python/pyproject.toml").read_text())["project"]["version"],
    "__init__.py": re.search(r'__version__ = "([^"]+)"', (root / "pkg/python/src/hermeval/__init__.py").read_text()).group(1),
    "CITATION.cff": re.search(r"^version: (\S+)", (root / "CITATION.cff").read_text(), re.M).group(1),
}
readme_text = (root / "README.md").read_text()
versions["README.md BibTeX"] = re.search(r"^  version = \{([^}]+)\},", readme_text, re.M).group(1)
versions["README.md status"] = re.search(r"^Status: [a-z]+ \(([^)]+)\)", readme_text, re.M).group(1)
if len(set(versions.values())) != 1:
    problems.append(f"versions differ: {versions}")
version = versions["pyproject.toml"]

# The changelog: an Unreleased section, and a dated section for the current
# version once there has been a release.
changelog = (root / "CHANGELOG.md").read_text()
if "## [Unreleased]" not in changelog:
    problems.append("CHANGELOG.md: no Unreleased section")
if version != "0.0.1" and not re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.M):
    problems.append(f"CHANGELOG.md: no dated section for {version}")

# Every relative link and image in the documentation resolves.
pages = [root / "README.md", root / "AGENTS.md", *sorted((root / "docs").glob("*.md")), *sorted(root.glob("experiments/*/README.md"))]
for page in pages:
    text = page.read_text()
    links = re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text) + re.findall(r'(?:srcset|src)="([^"]+)"', text)
    for link in links:
        if link.startswith(("http://", "https://", "mailto:")):
            continue
        if not (page.parent / link).exists():
            problems.append(f"{page.relative_to(root)}: broken link {link}")

# The example spec in the usage guide is valid TOML with every required table.
readme = (root / "docs/usage.md").read_text()
example = re.search(r"```toml\n(\[run\].*?)```", readme, re.S)
if not example:
    problems.append("docs/usage.md: no example spec")
else:
    spec = tomllib.loads(example.group(1))
    for table in ("engine", "model", "dataset", "prompt", "settings"):
        if table not in spec:
            problems.append(f"docs/usage.md example spec: no [{table}]")
    # and hermeval itself finds nothing wrong with it.
    from hermeval.spec import SCHEMA
    from hermeval.spec import problems as spec_problems

    errors, warnings = spec_problems(spec)
    problems += [f"docs/usage.md example spec: {message}" for message in errors + warnings]

# The quick start's example file is the usage guide's example.
quickstart = (root / "examples/quickstart.toml").read_text()
if example and tomllib.loads(quickstart) != tomllib.loads(example.group(1)):
    problems.append("examples/quickstart.toml differs from docs/usage.md's example spec")

# The spec reference documents every key hermeval knows.
outputs = (root / "docs/outputs.md").read_text()
reference = outputs.split("## The spec", 1)[1].split("\n## ", 1)[0]
for table, keys in SCHEMA.items():
    section = re.search(rf"\*\*`\[{table}\]`\*\*(.*?)(?=\*\*`\[|\n### |\Z)", reference, re.S)
    if not section:
        problems.append(f"docs/outputs.md: the spec reference has no [{table}]")
        continue
    for key in keys:
        if f"`{key}`" not in section.group(1):
            problems.append(f"docs/outputs.md: the spec reference does not describe {table}.{key}")

# The engine lock files are for the Python their shell gives uv on Linux:
# the flake's Python (3.14, nixpkgs 26.11's default), and 3.12 for SGLang
# (the `sglang` shell).
pythons = {"sglang": "3.12"}
for lock in sorted(root.glob("engines/*/pyproject.toml")):
    wanted = tomllib.loads(lock.read_text())["project"]["requires-python"]
    python = pythons.get(lock.parent.name, "3.14")
    if wanted != f"=={python}.*":
        problems.append(f"{lock.relative_to(root)}: requires-python {wanted}, its shell gives uv Python {python}")

# The reference engine's lock is for this hermeval: its version, and its
# dependencies and extras as pyproject.toml declares them (`uv sync
# --locked` refuses a lock that does not match).
project = tomllib.loads((root / "pkg/python/pyproject.toml").read_text())["project"]
locked = next(
    p for p in tomllib.loads((root / "engines/transformers/uv.lock").read_text())["package"]
    if p["name"] == "hermeval"
)
if locked["version"] != version:
    problems.append(
        f"engines/transformers/uv.lock: names hermeval {locked['version']}, "
        f"not {version} (run `uv lock` in engines/transformers)"
    )


def requirement(text, extra=None):
    # name[extras] specifier ; marker: the lock records the name and the
    # specifier (extras and markers would need a fuller parser).
    text = text.split(";", 1)[0]
    name, specifier = re.match(r"^([A-Za-z0-9_.-]+)\s*(?:\[[^\]]*\])?\s*(.*)$", text).groups()
    return (name.lower(), extra, specifier.strip() or None)


declared = {requirement(r) for r in project["dependencies"]}
for extra, requirements in project.get("optional-dependencies", {}).items():
    declared |= {requirement(r, extra) for r in requirements}
recorded = set()
for r in locked["metadata"]["requires-dist"]:
    marker = re.match(r"^extra == '([^']+)'$", r.get("marker", ""))
    recorded.add((r["name"].lower(), marker.group(1) if marker else None, r.get("specifier")))
if declared != recorded:
    problems.append(
        "engines/transformers/uv.lock: hermeval's dependencies differ from pyproject.toml "
        f"({sorted(declared ^ recorded, key=str)}; run `uv lock` in engines/transformers)"
    )

# The Nix flake page names only outputs the flake has.
flake_text = (root / "flake.nix").read_text()
for name in sorted(set(re.findall(r"\.#([a-z][a-z0-9-]*)", (root / "docs/nix.md").read_text()))):
    if not re.search(rf"(^|\s){re.escape(name)} = |inherit [^;]*\b{re.escape(name)}\b", flake_text, re.M):
        problems.append(f"docs/nix.md: .#{name} is not an output of flake.nix")

# The quick start downloads its example spec from the current release's
# tag, so that it matches the version a user installs.
quick = re.findall(r"raw\.githubusercontent\.com/bharatsikka/hermeval/([^/]+)/examples/quickstart\.toml", readme_text)
if quick != [f"v{version}"]:
    problems.append(f"README.md: the quick start's spec comes from {quick}, not the tag v{version}")

# `nix develop` takes its interactive bash from the input named `nixpkgs`,
# so that input must be the one Intel Macs are built from: the only one
# with packages for every system.
if 'if system == "x86_64-darwin" then nixpkgs else' not in flake_text:
    problems.append("flake.nix: the input named nixpkgs must be the one Intel Macs use (nix develop takes bash from it)")

# The docs site's index for language models (site/extra/llms.txt, served
# as /llms.txt) lists every guide, points only at files that exist, and
# names only commands hermeval has; AGENTS.md names only flake outputs
# that exist.
llms = (root / "site/extra/llms.txt").read_text()
raw = "https://raw.githubusercontent.com/bharatsikka/hermeval/main/"
listed = set(re.findall(rf"\]\({re.escape(raw)}([^)]+)\)", llms))
for path in sorted(listed):
    if not (root / path).is_file():
        problems.append(f"site/extra/llms.txt: links to {path}, which does not exist")
for guide in sorted((root / "docs").glob("*.md")):
    if f"docs/{guide.name}" not in listed:
        problems.append(f"site/extra/llms.txt: does not list docs/{guide.name}")
cli_text = (root / "pkg/python/src/hermeval/cli.py").read_text()
subcommands = set(re.findall(r'add_parser\(\s*"([a-z-]+)"', cli_text))
for command in sorted(set(re.findall(r"`hermeval ([a-z][a-z-]*)", llms))):
    if command not in subcommands:
        problems.append(f"site/extra/llms.txt: hermeval has no command {command!r}")
for name in sorted(set(re.findall(r"\.#([a-z][a-z0-9-]*)", (root / "AGENTS.md").read_text()))):
    if not re.search(rf"(^|\s){re.escape(name)} = |inherit [^;]*\b{re.escape(name)}\b", flake_text, re.M):
        problems.append(f"AGENTS.md: .#{name} is not an output of flake.nix")

# The release script keeps everything in step: run it on a copy.
import shutil
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as scratch:
    copy = pathlib.Path(scratch) / "repo"
    shutil.copytree(root, copy, ignore=shutil.ignore_patterns("experiments"))
    # Files copied out of the Nix store are read-only.
    for path in [copy, *copy.rglob("*")]:
        path.chmod(path.stat().st_mode | 0o200)
    # Something to release, as there would be after a pull request or two.
    log_path = copy / "CHANGELOG.md"
    log_path.write_text(
        log_path.read_text().replace(
            "## [Unreleased]\n", "## [Unreleased]\n\n### Fixed\n\n- A rehearsal change.\n", 1
        )
    )
    major, minor, patch = (int(x) for x in version.split("."))
    after = f"{major}.{minor + 1}.0"
    done = subprocess.run(
        [sys.executable, str(copy / "tools/release.py"), after, "--root", str(copy), "--date", "2030-01-02"],
        capture_output=True, text=True,
    )
    if done.returncode:
        problems.append(f"tools/release.py failed: {done.stderr.strip()}")
    else:
        moved = tomllib.loads((copy / "pkg/python/pyproject.toml").read_text())["project"]["version"]
        log = (copy / "CHANGELOG.md").read_text()
        cff = (copy / "CITATION.cff").read_text()
        relocked = next(
            p for p in tomllib.loads((copy / "engines/transformers/uv.lock").read_text())["package"]
            if p["name"] == "hermeval"
        )["version"]
        pinned_tags = all(
            f"hermeval/v{after}" in (copy / page).read_text()
            for page in ("docs/install.md", "docs/offline.md", "README.md")
        )
        if moved != after or relocked != after or not pinned_tags or f"## [{after}] - 2030-01-02" not in log or 'date-released: "2030-01-02"' not in cff:
            problems.append("tools/release.py did not update every place")
        if version != "0.0.1" and f"compare/v{version}...v{after}" not in log:
            problems.append("tools/release.py did not link the comparison with the previous release")
        again = subprocess.run(
            [sys.executable, str(copy / "tools/release.py"), after, "--root", str(copy)],
            capture_output=True, text=True,
        )
        if again.returncode == 0:
            problems.append("tools/release.py accepted a version that is not newer")

if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"consistency: version {version}, {len(pages)} pages, the release script, all good")
