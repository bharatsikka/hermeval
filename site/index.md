# hermeval

**Hermetic LLM evaluation.** hermeval runs a question set against an LLM
inference engine, records everything the score depends on, checks it
against what the engine reports before the first question, and compares
runs answer by answer. `hermeval suite core` gives lm-evaluation-harness's
numbers on GSM8K, ARC-Challenge, MMLU, Winogrande and TruthfulQA with that
record attached.

```sh
pip install hermeval                      # every check; up to verified
nix run github:bharatsikka/hermeval#ui    # the browser UI; up to hermetic
```

Start with the [overview](../README.md), or, new to LLM evaluation,
[hermeval, explained simply](../docs/explained.md). The source is on
[GitHub](https://github.com/bharatsikka/hermeval), the package on
[PyPI](https://pypi.org/project/hermeval/), and every release on
[Zenodo](https://doi.org/10.5281/zenodo.24649029).

```{toctree}
:caption: Getting started
:maxdepth: 1

Overview <../README>
../docs/explained
../docs/install
../docs/usage
../docs/ui
```

```{toctree}
:caption: Guides
:maxdepth: 1

../docs/suite
../docs/harness
../docs/parity
../docs/offline
../docs/engines
../docs/nix
../docs/outputs
```

```{toctree}
:caption: Blog
:maxdepth: 1

All posts <../blog/index>
```

```{toctree}
:caption: Evidence
:maxdepth: 1

The parity results <../experiments/parity-core/RESULTS>
The parity method <../experiments/parity-core/README>
The core-1.1 parity results <../experiments/parity-core-1.1/RESULTS>
The core-1.1 parity method <../experiments/parity-core-1.1/README>
The review's GPU results <../experiments/review-gpu/RESULTS>
The review's GPU plan <../experiments/review-gpu/README>
The first GPU results <../experiments/feasibility/GPU-RESULTS>
The first experiment <../experiments/feasibility/README>
Multiple choice on GPU engines <../experiments/mc-live/README>
../docs/background
```

```{toctree}
:caption: Reference
:maxdepth: 1

api
../docs/licences
../docs/roadmap
../CHANGELOG
```

```{toctree}
:caption: Project
:maxdepth: 1

../CONTRIBUTING
../docs/development
../docs/releasing
../CODE_OF_CONDUCT
../SECURITY
```
