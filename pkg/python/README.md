# hermeval

**Hermetic LLM evaluation.** hermeval runs a question set against an LLM
inference engine (llama.cpp, Ollama, vLLM, SGLang, a transformers reference
engine, or a hosted API) and records everything the score depends on: the
weights, the engine and its version, the dataset, the prompt as the model
receives it, the sampling settings, the hardware and the software
environment. Where the engine reports them, hermeval checks these against
the engine before the first question and refuses to run on a mismatch;
then it compares runs answer by answer. `hermeval suite core` runs GSM8K,
ARC-Challenge, MMLU, Winogrande and TruthfulQA (MC1, MC2) from
lm-evaluation-harness's own task files, and on the CPU reference engine
gives the harness's verdict on every question (the parity results for
[core-1.0](https://github.com/bharatsikka/hermeval/blob/main/experiments/parity-core/RESULTS.md)
and [core-1.1](https://github.com/bharatsikka/hermeval/blob/main/experiments/parity-core-1.1/RESULTS.md)).

```sh
pip install hermeval            # Python 3.12+; bring your own engine
pip install "hermeval[ui]"      # with the browser UI
```

**pip or Nix?** Both run every check: the weights, the dataset and the
rendered prompt are hashed and verified however hermeval is installed, so a
pip install reaches *verified*. *Hermetic* also needs hermeval's own
environment pinned (its Python and libraries), which today only its Nix
flake does: `nix run github:bharatsikka/hermeval`. See
[Installing hermeval](https://github.com/bharatsikka/hermeval/blob/main/docs/install.md#pip-or-nix).

```sh
hermeval guide                  # the steps, in a few minutes
hermeval check run.toml         # the checklist, before any question
hermeval run run.toml --out results
hermeval report results/<baseline> results/<other>
```

The quick start, the spec format and every guide are on the
documentation site, https://bharatsikka.github.io/hermeval/, and the
source is at https://github.com/bharatsikka/hermeval.

Status: beta. The spec format and output files may still change before
1.0; every change is in the
[changelog](https://github.com/bharatsikka/hermeval/blob/main/CHANGELOG.md).
Licensed under the Apache License 2.0.
