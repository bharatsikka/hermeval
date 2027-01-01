# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Sphinx configuration for hermeval's documentation site.

The site is built from the repository's own Markdown (the README, docs/,
the experiments' write-ups, the changelog), read by MyST as it is, plus an
API reference from the package's docstrings. Build it with

    nix build .#docs        # the site in ./result
    sphinx-build -c site . _site    # from a shell with the packages below

The source folder is the repository's root, so that every relative link in
the Markdown resolves as it does on GitHub; `exclude_patterns` keeps
everything else out.
"""

import html
import os
import re
import shutil
import sys
import time
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "pkg/python/src"))

project = "hermeval"
author = "Bharat Sikka"
# The year of the commit being built (SOURCE_DATE_EPOCH, which the Nix build
# sets from it), else this year's: `2026` at first, `2026-2027` and so on
# after. Sphinx rewrites a copyright's year only when it is the current one,
# so the range is written here rather than left to it.
_year = time.gmtime(int(os.environ.get("SOURCE_DATE_EPOCH") or time.time())).tm_year
copyright = f"{'2026' if _year <= 2026 else f'2026-{_year}'}, Bharat Sikka"
release = tomllib.loads((root / "pkg/python/pyproject.toml").read_text())["project"]["version"]
version = release

root_doc = "site/index"
extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
]
source_suffix = {".md": "markdown"}

# Only these files are pages; the rest of the repository is not.
include = [
    "site/*.md",
    "README.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "docs/*.md",
    "blog/*.md",
    "experiments/*/README.md",
    "experiments/*/RESULTS.md",
    "experiments/*/GPU-RESULTS.md",
]
included = {str(p.relative_to(root)) for pattern in include for p in root.glob(pattern)}
exclude_patterns = [
    str(p.relative_to(root))
    for p in root.rglob("*.md")
    if str(p.relative_to(root)) not in included
] + ["_site", "result", "**/.venv", "**/node_modules", "experiments/*/work"]

# MyST: GitHub's heading anchors (#pip-or-nix), so links between pages keep
# working; HTML (the README's <picture> elements) passes through.
myst_heading_anchors = 4
myst_enable_extensions = ["colon_fence", "deflist", "html_image"]
suppress_warnings = ["myst.header", "myst.xref_missing"]

# The API reference: documented members, in source order.
autodoc_member_order = "bysource"
autodoc_default_options = {"members": True, "undoc-members": False}
autodoc_mock_imports = ["shiny", "pyarrow", "torch", "transformers"]

html_theme = "furo"
html_title = f"hermeval {release}"
html_logo = str(root / "docs/images/logo-mark.svg")
html_favicon = str(root / "docs/images/logo-mark.svg")
html_theme_options = {
    "source_repository": "https://github.com/bharatsikka/hermeval/",
    "source_branch": "main",
    "source_directory": "",
    "navigation_with_keys": True,
}
html_show_sourcelink = False
html_copy_source = False
# Where the site is published: every page gets a canonical link, and the
# sitemap (written after the build) lists every page at this address.
html_baseurl = "https://bharatsikka.github.io/hermeval/"
# Copied to the site's root as they are: Google Search Console's
# verification file, which must stay for the site to stay verified.
html_extra_path = ["extra"]  # site/extra

GITHUB = "https://github.com/bharatsikka/hermeval/blob/main/"


def _github_links(app, docname, source):
    """A link to a file of the repository that is not a page (a script, the
    licence, the flake) goes to that file on GitHub, as it does in the
    README on GitHub, rather than becoming a broken link."""
    folder = (root / docname).parent

    def replace(match):
        target = match.group(1)
        if re.match(r"^[a-z]+:|^#|^mailto:", target):
            return match.group(0)
        path_part, _, anchor = target.partition("#")
        resolved = (folder / path_part).resolve()
        try:
            relative = str(resolved.relative_to(root))
        except ValueError:
            return match.group(0)
        if relative in included or relative.startswith(("docs/images/", "blog/images/")):
            return match.group(0)
        if not resolved.exists():
            return match.group(0)
        kind = "tree" if resolved.is_dir() else "blob"
        url = GITHUB.replace("/blob/", f"/{kind}/") + relative + (f"#{anchor}" if anchor else "")
        return f"]({url})"

    # The target of every Markdown link, badges' nested ones included.
    source[0] = re.sub(r"\]\(([^)\s]+)\)", replace, source[0])
    # On GitHub the README's title is the logo (HTML); here it needs a
    # Markdown title, or Sphinx takes each of its sections for a page.
    if docname == "README":
        source[0] = re.sub(r"^<h1>.*?</h1>\s*", "# Overview\n\n", source[0], count=1, flags=re.S)


def _images(app, exception):
    """The README and the guides show screenshots with HTML (<picture>),
    which Sphinx does not copy: copy docs/images where those paths point."""
    if exception is None and app.builder.format == "html":
        out = Path(app.outdir)
        shutil.copytree(root / "docs/images", out / "docs/images", dirs_exist_ok=True)
        # The site's root goes to the home page (site/index.html).
        (out / "index.html").write_text(
            '<!DOCTYPE html><meta charset="utf-8"><title>hermeval</title>'
            '<meta http-equiv="refresh" content="0; url=site/index.html">'
            '<link rel="canonical" href="site/index.html">'
            '<a href="site/index.html">hermeval documentation</a>\n'
        )
        _sitemap(app, out)


def _sitemap(app, out):
    """sitemap.xml: every page, in a fixed order, for search engines. No
    dates, so that the same commit gives the same file."""
    urls = "".join(
        f"  <url><loc>{html.escape(html_baseurl + app.builder.get_target_uri(name))}</loc></url>\n"
        for name in sorted(app.env.found_docs)
    )
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n"
    )


def setup(app):
    app.connect("source-read", _github_links)
    app.connect("build-finished", _images)
