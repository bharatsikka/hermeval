# Licences

hermeval is licensed under the Apache License 2.0 (see [LICENSE](../LICENSE)
and [NOTICE](../NOTICE)). Copyright 2026 Bharat Sikka. Every source file
carries an SPDX licence header, which `nix flake check` verifies.
Everything it depends on, everything it builds with, and the data and models
used in its experiments are under permissive licences that allow commercial
use. The one exception is NVIDIA's CUDA libraries, which vLLM and SGLang
download on a GPU machine, and which the `gpu` shell's llama.cpp and Ollama
are built with; see [below](#engines).

The versions and licences below are those of the pinned nixpkgs 26.11
(see `flake.lock`; Intel Macs use 26.05, with somewhat older versions),
read from each package's metadata on 2026-12-19.

## What hermeval needs to run

The command line and the Python library:

| Package | Version | Licence | What for |
|---|---|---|---|
| Python | 3.14.10 | PSF-2.0 | the language |
| NumPy | 2.5.4 | BSD-3-Clause | statistics |
| SciPy | 1.18.1 | BSD-3-Clause | statistical tests |
| Jinja2 | 3.1.6 | BSD-3-Clause | applying a model's chat template (`render = "hermeval"`), and the templates of lm-evaluation-harness task files |
| MarkupSafe | 3.0.4 | BSD-3-Clause | used by Jinja2 |
| PyYAML | 6.0.4 | MIT | reading lm-evaluation-harness task files |

Everything else hermeval does uses Python's own standard library. The text
scorers (token F1, ROUGE-L, BLEU) are hermeval's own code, written from
the published definitions; no package such as sacrebleu or rouge-score is
used or copied.

## lm-evaluation-harness

[lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness)
(EleutherAI) is under the MIT licence (checked in its `LICENSE.md` on
2026-11-16). hermeval does not depend on it, install it or copy its code:
it reads task files and follows the harness's documented behaviour. A task
file you copy from the harness stays under the harness's MIT licence.

The core suite ([The core suite](suite.md)) ships the task files it runs:
`gsm8k.yaml`, `arc_easy.yaml`, `arc_challenge.yaml` and MMLU's 57 subject
files with their `_default_template_yaml`, from lm-evaluation-harness
0.4.13, unchanged, in `pkg/python/src/hermeval/suites/core-1.0/tasks`, with
the harness's licence beside them (`LICENSE-lm-evaluation-harness`) and in
[NOTICE](../NOTICE). The suite's lock file holds hashes of the datasets'
files and rows, and their row counts, not their questions.

The harness's licence does not cover the datasets its tasks name: each has
its own, given on its dataset card. Record it in `[dataset] licence`; the
checklist warns when it is missing or does not allow commercial use (a
Creative Commons NC licence, "research only", "academic only"). Some
common ones, from their dataset cards (check the card for the version you
use):

| Dataset | Licence |
|---|---|
| GSM8K (`openai/gsm8k`) | MIT |
| MMLU (`cais/mmlu`) | MIT |
| ARC (`allenai/ai2_arc`) | CC-BY-SA-4.0 |
| Winogrande (`allenai/winogrande`) | CC-BY, stated in its source repository's README (no version); its card states none |
| TruthfulQA (`truthfulqa/truthful_qa`) | Apache-2.0 |
| HellaSwag (`Rowan/hellaswag`) | not stated on its card; its source repository is blocked by a DMCA notice ([#156](https://github.com/bharatsikka/hermeval/issues/156)) |
| BoolQ (`google/boolq`) | CC-BY-SA-3.0 |

CC-BY-SA allows commercial use, with attribution and share-alike terms for
the data itself. A dataset whose licence is not stated cannot be assumed to
allow anything.

## The browser UI

`hermeval ui` (`nix run github:bharatsikka/hermeval#ui`, the `with-ui`
package, or the `ui` extra with pip) adds
Shiny for Python and what it uses:

| Package | Version | Licence |
|---|---|---|
| shiny | 1.7.0 | MIT |
| shinychat | 0.3.0 | MIT |
| htmltools | 0.7.0 | MIT |
| starlette | 1.7.0 | BSD-3-Clause |
| uvicorn | 0.51.0 | BSD-3-Clause |
| websockets | 17.0.1 | BSD-3-Clause |
| anyio | 4.15.1 | MIT |
| asgiref | 3.13.0 | BSD-3-Clause |
| click | 8.5.1 | BSD-3-Clause |
| deprecated | 1.3.1 | MIT |
| h11 | 0.16.0 | MIT |
| idna | 3.20 | BSD-3-Clause |
| importlib-metadata | 9.0.0 | Apache-2.0 |
| linkify-it-py | 2.2.0 | MIT |
| markdown-it-py | 4.2.0 | MIT |
| mdit-py-plugins | 0.6.1 | MIT |
| mdurl | 0.1.2 | MIT |
| narwhals | 2.25.0 | MIT |
| opentelemetry-api | 1.43.0 | Apache-2.0 |
| orjson | 3.13.0 | Apache-2.0 or MIT |
| packaging | 26.3 | BSD-2-Clause or Apache-2.0 |
| platformdirs | 4.11.3 | MIT |
| prompt-toolkit | 3.0.53 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| questionary | 2.1.1 | MIT |
| setuptools | 83.0.0 | MIT |
| toml | 0.10.2 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| uc-micro-py | 1.0.3 | MIT |
| watchfiles | 1.3.0 | MIT |
| wcwidth | 0.9.2 | MIT |
| wrapt | 2.2.2 | BSD-2-Clause |
| zipp | 4.1.0 | MIT |

The UI uses no web fonts and loads nothing from the internet.

## Engines

hermeval does not include any inference engine; it talks to one over its
network endpoint. The ones it is tested with:

| Engine | Version | Licence | How it is installed |
|---|---|---|---|
| llama.cpp | build 12359, which nixpkgs calls 1.0.0 (Intel Macs: build 9190) | MIT | in hermeval's Nix shell |
| Ollama | 0.40.17 (Intel Macs: 0.40.3) | MIT | in hermeval's Nix shell |
| vLLM | 0.35.0 | Apache-2.0 | by uv, from `engines/vllm/uv.lock` |
| SGLang | 0.5.23 | Apache-2.0 | by uv, from `engines/sglang/uv.lock` |

hermeval's own reference engine (`hermeval reference-server`) uses PyTorch
(BSD-3-Clause) and Hugging Face transformers (Apache-2.0), which hermeval
does not install: `pip install "hermeval[reference]"` adds them. On a GPU,
PyTorch's wheels bring NVIDIA's CUDA libraries, under NVIDIA's licence, as
below.

`hermeval fetch-dataset` reads splits stored as Parquet with pyarrow
(Apache-2.0), which hermeval does not install either: `pip install
"hermeval[hub]"` adds it. The datasets it downloads keep their own
licences, which their cards give; hermeval records the licence you declare.
`hermeval export-eee` writes files in the Every Eval Ever schema (MIT); it
uses no code from that project.

vLLM and SGLang depend on PyTorch (BSD-3-Clause), Triton (MIT), FlashInfer
(Apache-2.0) and other permissively licensed packages. **They also download
NVIDIA's CUDA libraries** (the `nvidia-*` packages in the lock files, such
as `nvidia-cuda-runtime`, `nvidia-cublas` and `nvidia-cudnn-cu13`), which
are under NVIDIA's own licence agreements, not an open-source licence.
They are installed only when you install vLLM or SGLang on a GPU machine,
and hermeval does not redistribute them.

The same holds for `nix develop .#gpu` (Linux only): its llama.cpp and
Ollama are nixpkgs' CUDA builds, which link those NVIDIA libraries. That
shell alone allows such packages; it fetches them from the NixOS CUDA cache
when it is entered, and no other shell or package of hermeval uses them. The
`sglang` shell also brings NVIDIA's CUDA compiler and headers (CUDA 13.0),
under the same NVIDIA licence, for the kernels SGLang compiles.

## Tools used to build and test hermeval

| Tool | Licence | What for |
|---|---|---|
| Nix | LGPL-2.1 | building the environments (a tool on your machine; nothing of it is distributed with hermeval) |
| nixpkgs | MIT | the package collection the environments come from |
| uv | Apache-2.0 or MIT | installing vLLM and SGLang from their lock files |
| hatchling | MIT | building the Python package |
| pytest | MIT | the tests |
| ruff | MIT | checking and formatting the code |
| actions/checkout | MIT | CI |
| cachix/install-nix-action | Apache-2.0 | CI |
| nix-community/cache-nix-action | MIT | CI: keeping built packages between runs |
| pypa/gh-action-pypi-publish | BSD-3-Clause | publishing releases to PyPI |
| Sphinx | BSD-2-Clause | the documentation site |
| MyST-Parser | MIT | the documentation site: reading the Markdown |
| Furo | MIT | the documentation site's theme |
| sphinx-copybutton | MIT | the documentation site: copy buttons on code |
| actions/upload-pages-artifact, actions/deploy-pages | MIT | publishing the documentation site |

## Data and models used in the experiments

hermeval does not ship any model. The experiments in `experiments/`
download these. Every one is openly downloadable (not gated) and licensed
for commercial use, as [CONTRIBUTING](../CONTRIBUTING.md) requires; each
was checked on its Hugging Face card.

| | Licence | Used in |
|---|---|---|
| GSM8K (grade-school maths questions, OpenAI; `openai/gsm8k`) | MIT | all GSM8K runs |
| MMLU (`cais/mmlu`, Hendrycks et al.) | MIT | `experiments/mc-live`; review E9; `experiments/parity-core` |
| ARC-Challenge (`allenai/ai2_arc`, Allen Institute for AI) | CC-BY-SA-4.0 | `experiments/parity-core`, `experiments/parity-core-1.1` |
| Winogrande (`allenai/winogrande`, Allen Institute for AI) | CC-BY | `experiments/parity-core-1.1` |
| TruthfulQA (`truthfulqa/truthful_qa`, Lin et al.) | Apache-2.0 | `experiments/parity-core-1.1` |
| Qwen2.5-0.5B-Instruct (GGUF, Alibaba's Qwen team) | Apache-2.0 | the CPU runs |
| Qwen2.5-0.5B (base, safetensors) | Apache-2.0 | `experiments/parity-core`, `experiments/parity-core-1.1` |
| Qwen2.5-1.5B-Instruct (GGUF and safetensors) | Apache-2.0 | the GPU runs |
| Qwen2.5-7B-Instruct (GGUF and safetensors) | Apache-2.0 | the GPU runs |
| Mistral-7B-Instruct-v0.3 (Mistral AI) | Apache-2.0 | the review's GPU runs (E3); `experiments/parity-core-1.1` |
| DeepSeek-R1-Distill-Qwen-7B (DeepSeek) | MIT | the review's GPU runs (E3) |

Models whose download is gated behind a licence agreement (such as Meta's
Llama models) and data that do not allow commercial use are not used.

The experiments' result files, and the screenshots in `docs/images/`,
contain questions and reference answers from GSM8K, and
`experiments/mc-live`'s contain MMLU questions. Their MIT licences and
copyright notices are reproduced in [NOTICE](../NOTICE), as those licences
require.

The answers and logs of the larger runs are kept outside git, as data
attached to GitHub releases (the v0.2.0 release's GPU results, and the
prereleases `review-gpu-results` and `parity-core-results`): they are the
evidence for the results pages, not a way of distributing the datasets, which hermeval never does (see the
[roadmap's principles](roadmap.md#principles)). They contain rows of GSM8K
and MMLU (MIT) and, in `parity-core-results`, of ARC-Challenge
(CC-BY-SA-4.0: the files derived from it are under that licence, with
attribution to the Allen Institute for AI). Each of these releases names its
datasets, their sources and licences, and carries a `LICENCES.txt`.

## Research cited

The studies listed in the [README's references](background.md#references)
are cited, not copied. hermeval implements the measures they describe in
its own code.
