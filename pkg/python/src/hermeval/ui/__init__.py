# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The browser UI: build a spec, see what is missing, fix it.

Needs Shiny for Python: `pip install 'hermeval[ui]'`.
"""

import os
from typing import Any

__all__ = ["make_app"]


def make_app(path: str | os.PathLike[str]) -> Any:
    """A Shiny app that edits the spec at `path` and shows its checklist.

    The file is created, from a starting spec, when it does not exist. The
    app reads and writes the same TOML file the command line uses.
    """
    try:
        from hermeval.ui._app import make_app as build
    except ImportError as error:  # pragma: no cover - depends on the extra
        raise ImportError(
            "The UI needs Shiny for Python; see "
            "https://github.com/bharatsikka/hermeval#installation"
        ) from error
    return build(path)
