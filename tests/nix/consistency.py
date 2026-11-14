# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Things that must agree across the repository: the version everywhere it
is written, the links in the documentation, the README's example spec, and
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
for match in re.finditer(r'version = "([^"]+)";', (root / "flake.nix").read_text()):
    versions.setdefault("flake.nix", match.group(1))
if len(set(versions.values())) != 1:
    problems.append(f"versions differ: {versions}")

# Every relative link and image in the documentation resolves.
pages = [root / "README.md", *sorted((root / "docs").glob("*.md")), *sorted(root.glob("experiments/*/README.md"))]
for page in pages:
    text = page.read_text()
    links = re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text) + re.findall(r'(?:srcset|src)="([^"]+)"', text)
    for link in links:
        if link.startswith(("http://", "https://", "mailto:")):
            continue
        if not (page.parent / link).exists():
            problems.append(f"{page.relative_to(root)}: broken link {link}")

# The README's example spec is valid TOML with every required table.
readme = (root / "README.md").read_text()
example = re.search(r"```toml\n(\[run\].*?)```", readme, re.S)
if not example:
    problems.append("README: no example spec")
else:
    spec = tomllib.loads(example.group(1))
    for table in ("engine", "model", "dataset", "prompt", "settings"):
        if table not in spec:
            problems.append(f"README example spec: no [{table}]")

# The engine lock files are for the Python the flake pins.
for lock in sorted(root.glob("engines/*/pyproject.toml")):
    wanted = tomllib.loads(lock.read_text())["project"]["requires-python"]
    if wanted != "==3.12.*":
        problems.append(f"{lock.relative_to(root)}: requires-python {wanted}, the flake pins 3.12")

if problems:
    print("\n".join(problems))
    sys.exit(1)
print(f"consistency: version {versions['pyproject.toml']}, {len(pages)} pages, all good")
