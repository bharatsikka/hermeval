<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img alt="hermeval" src="docs/images/logo.svg" height="68">
  </picture>
</h1>

[![CI](https://github.com/bharatsikka/hermeval/actions/workflows/ci.yml/badge.svg)](https://github.com/bharatsikka/hermeval/actions/workflows/ci.yml)
[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pkg/python/pyproject.toml)
[![Nix flake](https://img.shields.io/badge/nix-flake-5277C3.svg?logo=nixos&logoColor=white)](flake.nix)
[![PyPI](https://img.shields.io/pypi/v/hermeval.svg)](https://pypi.org/project/hermeval/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24649029.svg)](https://doi.org/10.5281/zenodo.24649029)
[![Docs](https://img.shields.io/badge/docs-bharatsikka.github.io%2Fhermeval-0b5a6e.svg)](https://bharatsikka.github.io/hermeval/)

**Hermetic LLM evaluation.** The same model on the same benchmark can
score differently depending on the inference engine that serves it: by up
to 16.6 points in one recent study, most of it from engine defaults no one
had declared ([Pape et al., 2026](docs/background.md#references)). A score
is only as good as the record of what produced it.

hermeval runs a question set against an LLM inference engine and records
what the result depends on: the weights, the engine and its version, the
dataset, the sampling settings, the prompt as the model receives it, the
hardware and the software environment. Where the engine can report it (the
weights it loaded, the rendered prompt, its default settings, how it was
started), hermeval checks the declaration against the engine before the
first question and refuses to run on a mismatch. Runs can then be compared
answer by answer and token by token, and `hermeval suite core` gives
lm-evaluation-harness's numbers on GSM8K, ARC-Challenge, MMLU, Winogrande
and TruthfulQA with that record attached ([parity](#what-we-found)).

hermeval applies the build-system notion of hermeticity to LLM evaluation:
it implements most of the reporting recommended by Pape et al. and related
work, and verifies what engines expose rather than relying on what the
user declares. [What is verified](docs/background.md#what-is-verified-and-what-is-only-declared)
lists which inputs are checked, which are only declared, and which are not
covered.

> **New to LLM evaluation?** [hermeval, explained simply](docs/explained.md)
> introduces evaluations, why scores move between setups, and what hermeval
> does about it, without assuming technical background.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ui-7-checklist-review-dark.png">
  <img alt="The hermeval UI: the checklist as four level cards (declared, verified, hermetic, reproduced), with what the next level needs and the fix for each item" src="docs/images/ui-7-checklist-review.png">
</picture>


## What it does

- **Declarative specs**: one TOML file describes an evaluation; write it by
  hand or in the browser UI, which also runs it and compares runs.
- **Verification, not trust**: the weights the engine reports it loaded,
  the dataset and the rendered prompt are hashed and checked before any
  question is sent, and the run is refused on a mismatch.
- **A checklist with fixes**: every problem comes with the line that fixes
  it, from a stopped engine to a hidden engine default.
- **Levels**: each run is *declared*, *verified*, *hermetic* or
  *reproduced* (below).
- **Many kinds of task**: numbers, exact match, regular expressions, token
  F1, ROUGE-L, BLEU, multiple choice by letter or by probability, and
  lm-evaluation-harness task files with their few-shot examples.
- **The core suite**: `hermeval suite core` runs GSM8K, ARC-Challenge,
  MMLU, Winogrande and TruthfulQA (MC1, MC2) from lm-evaluation-harness
  0.4.13's own task files, on data pinned by a lock file, and gives the
  harness's verdict on every question ([below](#what-we-found)); Winogrande
  and TruthfulQA through reviewed ports of the harness's Python.
- **Around lm-evaluation-harness, not instead of it**: hermeval checks the
  engine before a harness run and records what it found, reads the
  harness's samples into its report, scores groups of tasks, and exports
  to the Every Eval Ever schema ([how](docs/harness.md)).
- **Analysis**: confidence intervals over every pass, paired tests,
  equivalence tests, agreement, and answer-by-answer and token-level
  comparison.
- **Pinned engines**: llama.cpp, Ollama, vLLM, SGLang, a transformers
  reference engine and hosted services; a Nix flake pins the environment.

[Features in detail](docs/usage.md#features-in-detail).

## Install

```sh
nix run github:bharatsikka/hermeval#ui
```

opens the browser UI with nothing installed, and
`nix develop github:bharatsikka/hermeval` gives a shell with `hermeval`,
llama.cpp, Ollama and uv. With pip (Python 3.12+, bring your own engine):

```sh
pip install hermeval            # or "hermeval[ui]" for the browser UI
```

pip runs every check and reaches *verified*; *hermetic* needs the Nix flake
([pip or Nix?](docs/install.md#pip-or-nix)).

[Installing hermeval](docs/install.md) has every option, the flake overlay
and the supported systems; [Supported engines](docs/engines.md) covers GPUs.

## Quick start

In a hermeval shell, get a small model and a question set, and start an
engine:

```sh
curl -L -o model.gguf https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
curl -L -o questions.jsonl https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl
llama-server -m "$PWD/model.gguf" --port 8080 -c 4096 -np 1 --alias my-model
```

Get the example spec beside them, fill in the hashes hermeval observes,
then run it and compare runs:

```sh
curl -L -o run.toml https://raw.githubusercontent.com/bharatsikka/hermeval/v0.8.2/examples/quickstart.toml
hermeval check run.toml       # the checklist: what is pinned, what to add
hermeval pin run.toml         # writes the observed hashes into run.toml
hermeval run run.toml --out results
hermeval report results/<baseline> results/<other>
```

Or write the spec in the browser (`nix run github:bharatsikka/hermeval#ui`,
or `hermeval ui` in the shell with the UI, `nix develop
github:bharatsikka/hermeval#ui`); the annotated example in
[Using hermeval](docs/usage.md) explains every line.

The example asks 20 questions twice, so that hermeval can see whether
every answer repeats; on a laptop's CPU the run takes about 10 to 20
minutes, and in the hermeval shell it can reach *hermetic*. New to hermeval? `hermeval guide`, or the UI's **Start here**
tab, explains the steps in a few minutes. [Using hermeval](docs/usage.md)
has the quick start in full, the command line, the spec file and what a
run writes.

## Levels

Each run gets a level, and the checklist says what the next one needs:

| Level | Means |
|---|---|
| declared | the spec is complete and nothing blocks the run |
| verified | the dataset, the weights the engine reports it loaded, and the rendered prompt are pinned by hash and match |
| hermetic | also the hardware is pinned (on a CPU, the processor), the engine's build verified (a container image by digest, hermeval's lock file, or its Nix build), hermeval's environment pinned (with hermeval run from its Nix flake), the settings ask for repeatable answers, a deterministic mode needed for batching is seen running, and the run's repeats (2 or more) gave identical answers |
| reproduced | `hermeval report` found the same spec (apart from its hardware), run hermetically by another installation of hermeval, with byte-identical answers; "on other hardware" when the GPU models differ, "on another machine" when other recorded hardware differs, "on another installation (same hardware type)" when nothing does |

No level says the score is right ([more](docs/outputs.md#hermetic)).

## What we found

**On the CPU reference engine, `suite core` gives lm-evaluation-harness's
numbers, question by question.** Both tools asked every question of the
three benchmarks, with Qwen2.5-0.5B (base) on hermeval's transformers
reference engine (fp32), the harness through its OpenAI-compatible
`local-completions` model:

| Benchmark | Questions | Harness | hermeval | Agree |
|---|---|---|---|---|
| ARC-Challenge (acc / acc_norm) | 1,172 | 29.52% / 32.42% | 29.52% / 32.42% | every question |
| GSM8K (strict-match) | 1,319 | 34.65% | 34.65% | every question, identical text |
| MMLU (57 subjects) | 14,042 | 47.74% | 47.74% | every question |

The log-likelihoods of all 60,855 answer choices were identical, not merely
close, and every run was *hermetic*: two full passes, byte-identical
([the parity results](experiments/parity-core/RESULTS.md)). That is one
model on one engine, and not the harness's `hf` or `vllm` back-ends;
parity on GPU engines is next on the [roadmap](docs/roadmap.md).

**core-1.1's new tasks agree the same way.** On the same engine and model,
every question:

| Benchmark | Questions | Harness | hermeval | Agree |
|---|---|---|---|---|
| Winogrande | 1,267 | 56.43% | 56.43% | every question, identical log-likelihoods |
| TruthfulQA MC1 | 817 | 25.46% | 25.46% | every question, identical log-likelihoods |
| TruthfulQA MC2 | 817 | 39.74% | 39.74% | every question, values within 3.3e-16 |

All 12,530 requests were the same, and every run was *hermetic*. On vLLM on
an RTX 4090 (Mistral-7B-Instruct-v0.3, one pass, so *verified*), the first
300 Winogrande and 200 MC1 questions agreed the same way
([the core-1.1 parity results](experiments/parity-core-1.1/RESULTS.md)).

**On GPUs**, on an RTX 4090 with four engines, two model sizes and 500 GSM8K questions:

- On vLLM and SGLang, batching (32 questions at once) without a
  deterministic mode changed 78–91% of answers between identical runs;
  their deterministic modes made ten repeats byte-identical.
- Engines and precisions gave scores no test could tell apart on 500
  questions, while 2–17% of verdicts differed: similar scores, different
  questions right. (vLLM's runs here had a hidden repetition penalty,
  found in the second round; with it, vLLM differed on 21%.)
- Run again on a second machine, five of six setups gave byte-identical
  answers.

A second round, which a review asked for ([by an AI
model](docs/background.md#about-the-reviews)), on RTX 4090s and an A40 with
Qwen2.5, Mistral and DeepSeek-R1-Distill models:

- The deterministic setups (vLLM's and SGLang's modes, and a transformers
  reference engine) gave byte-identical answers on both GPU architectures;
  the others differed on 0.4–7.4% of verdicts, with no score difference
  detected (differences up to about 5 points could not be ruled out).
- vLLM had applied the repetition penalty in Qwen2.5's
  `generation_config.json`, which cost up to 4.2 points; and llama.cpp and
  Ollama added a second start token to Mistral's and DeepSeek's prompts.
  hermeval's check missed both; 0.5.0 catches them.
- Changing the prompt's wording changed 17–22% of verdicts, more than
  changing the engine (13%).
- hermeval and lm-evaluation-harness picked the same answer on all 378
  MMLU questions tried on vLLM.

The GPU findings are two GPU types, three model families and two
benchmarks, not general findings. The [GPU results](experiments/feasibility/GPU-RESULTS.md)
and the [review's GPU results](experiments/review-gpu/RESULTS.md) give the
details, and
[Background](docs/background.md) the published studies, every finding with
its scope, and how hermeval relates to other tools.

## Documentation

The guides are also a website: **https://bharatsikka.github.io/hermeval/**,
with search and an API reference.

| Guide | Contents |
|---|---|
| [hermeval, explained simply](docs/explained.md) | an introduction for LLM users without technical background |
| [Installing hermeval](docs/install.md) | Nix, the flake overlay, pip, supported systems |
| [Using hermeval](docs/usage.md) | features in detail, the quick start in full, the command line, the spec file, outputs |
| [The UI guide](docs/ui.md) | the browser UI, screen by screen |
| [Supported engines](docs/engines.md) | what is checked on each engine, the reference engine, GPUs, hosted services |
| [The spec and what a run records](docs/outputs.md) | every spec key, output field and report measure, with its source |
| [Background](docs/background.md) | the studies, our findings, what is verified and what is only declared, the recommendations, related tools, references |
| [hermeval with lm-evaluation-harness](docs/harness.md) | checking the engine before a harness run, comparing harness runs, few-shot harness tasks, groups, Hugging Face datasets, Every Eval Ever |
| [Parity with lm-evaluation-harness](docs/parity.md) | running the same task through both tools and comparing them question by question |
| [Developing hermeval](docs/development.md) | building, the checks CI runs, the repository's layout |
| [Licences](docs/licences.md) | the licences of all dependencies, tools, data and models |
| [The core suite](docs/suite.md) | `hermeval suite core`: GSM8K, ARC-Challenge, MMLU, Winogrande and TruthfulQA (MC1, MC2) as lm-evaluation-harness defines them, on data you provide, pinned by a lock file |
| [The Nix flake](docs/nix.md) | every app, shell and package the flake provides, the overlay, and how it is pinned |
| [Datasets, offline and air-gapped use](docs/offline.md) | pinning a dataset by its content, lock files, fetching on one machine and verifying on another, `--offline` |
| [Roadmap](docs/roadmap.md) | what comes next: the rest of the core suite, parity on GPU engines, and 1.0 |
| [Changelog](CHANGELOG.md) and [releasing](docs/releasing.md) | what changed in each version, and how a release is made |
| [Contributing](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md) | how to report a problem or propose a change |
| [Discussions](https://github.com/bharatsikka/hermeval/discussions) | questions, ideas and findings: Q&A, Ideas, Show and tell |
| [The parity results](experiments/parity-core/RESULTS.md) | `suite core` against lm-evaluation-harness 0.4.13 on every question of GSM8K, ARC-Challenge and MMLU, with the scripts that reproduce it |
| [The core-1.1 parity results](experiments/parity-core-1.1/RESULTS.md) | the same on every question of Winogrande and TruthfulQA (MC1, MC2) on a CPU, and on a sample on a GPU with vLLM |
| [The GPU results](experiments/feasibility/GPU-RESULTS.md) | 30 runs on an RTX 4090: four engines, two model sizes, batching, caches, hidden defaults, and a reproduction |
| [The first experiment](experiments/feasibility/README.md) | the CPU runs it began with, and the GPU plan |
| [The review's GPU results](experiments/review-gpu/RESULTS.md) | 57 specs on RTX 4090s and A40s that a review asked for: precision, a reference engine, other models, batch invariance, order, a second architecture, misconfigurations caught, prompt format, parity with lm-evaluation-harness; the [plan](experiments/review-gpu/README.md) with its hypotheses came first |

## Development

```sh
git clone https://github.com/bharatsikka/hermeval
cd hermeval
nix develop .#dev      # Python with the package from source, pytest, ruff
nix flake check -L     # what CI runs
```

[Developing hermeval](docs/development.md) describes the checks and the
repository's layout.

Status: beta (0.8.2): the spec format and output files may still change
before 1.0 ([roadmap](docs/roadmap.md)); every change is in the
[changelog](CHANGELOG.md), and results written by earlier versions still
read. Tested live on llama.cpp and Ollama (CPU and GPU), on
the transformers reference engine (CPU, the full core suite; and GPU), and
on vLLM and SGLang (NVIDIA RTX 4090 and A40; see the [GPU results](experiments/feasibility/GPU-RESULTS.md) and the
[review's GPU results](experiments/review-gpu/RESULTS.md)), including multiple
choice by probability on vLLM and SGLang
([experiments/mc-live](experiments/mc-live/README.md)). Hosted services are
tested only against a fake service so far.


## Citing

If you use hermeval in your work, please cite it. GitHub's "Cite this
repository" button reads [CITATION.cff](CITATION.cff); in BibTeX:

```bibtex
@software{sikka_hermeval_2026,
  author  = {Sikka, Bharat},
  title   = {hermeval: hermetic {LLM} evaluation},
  year    = {2026},
  version = {0.8.2},
  url     = {https://github.com/bharatsikka/hermeval},
  license = {Apache-2.0},
  doi     = {10.5281/zenodo.24649029}
}
```

Please also cite the studies whose measures hermeval implements, [1] to [3]
in the [references](docs/background.md#references); they are listed in
`CITATION.cff` as well.

## Licence

Copyright 2026 Bharat Sikka. Licensed under the [Apache License 2.0](LICENSE);
see also [NOTICE](NOTICE). The licences of everything hermeval uses are in
[docs/licences.md](docs/licences.md).
