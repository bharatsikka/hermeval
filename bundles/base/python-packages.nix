# Shared by every bundle. The hermetic_eval package itself is used from
# source in the shells (PYTHONPATH, set in flake.nix).
[
  "pytest"

  # Statistics: bootstrap confidence intervals, paired tests
  "numpy"
  "scipy"

  # HTTP client for the engines' OpenAI-compatible endpoints
  "httpx"
]
