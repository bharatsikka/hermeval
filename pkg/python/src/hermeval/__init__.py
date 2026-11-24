# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Hermetic LLM evaluation: every input that can change a score is pinned."""

__version__ = "0.6.14"

from hermeval.runner import run
from hermeval.spec import load_spec, spec_hash, unpinned

__all__ = ["load_spec", "run", "spec_hash", "unpinned"]
