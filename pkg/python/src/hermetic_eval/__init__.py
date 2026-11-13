"""Hermetic LLM evaluation: every input that can change a score is pinned."""

from hermetic_eval.spec import load_spec, spec_hash, unpinned

__version__ = "0.0.1"
__all__ = ["load_spec", "spec_hash", "unpinned"]
