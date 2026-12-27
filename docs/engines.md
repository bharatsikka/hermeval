# Supported engines

What hermeval checks on each engine, how each is installed, and what has been tested live. Back to the [README](../README.md). Numbers in brackets refer to the [references](background.md#references).

## Supported engines

| | llama.cpp | Ollama | vLLM | SGLang | Reference (`transformers`) | Hosted |
|---|---|---|---|---|---|---|
| Installed by | Nix | Nix | uv lock file | uv lock file | `engines/transformers/uv.lock` (pinned), or `pip install "hermeval[reference]"` (unpinned; Linux or an Apple-silicon Mac) | the provider |
| Weights verified | file it loaded | blob it serves | model directory | model directory | model directory | no |
| Rendered tokens reported | yes | no | yes | no | yes | no |
| Finished text (`render = "hermeval"`) | `/v1/completions` | native API, raw mode | `/v1/completions` | `/v1/completions` | `/v1/completions` | `/v1/completions` |
| Multiple choice by probability | no: probabilities of generated tokens only | no: likewise | yes (`echo`), tested live | yes (`/generate`), tested live | yes (`echo`), tested live | no |
| Repeatable answers | `cache_prompt = false` | `cold_start = true` | `--no-enable-prefix-caching`; `VLLM_BATCH_INVARIANT=1` when batching | `--enable-deterministic-inference` | designed to: one request at a time, greedy, nothing reused, PyTorch's deterministic algorithms; identical answers on an RTX 4090 and an A40 | not from outside |
| Startup options checked against `engine.flags` | context, slots (`/props`) | no | context, KV cache incl. prefix caching (`/v1/models`, `/metrics`) | every option it reports (`/server_info`) | precision and device (`/reference/info`) | no |
| Tested live | CPU and GPU (build 9190); GPU (build 12359) | CPU and GPU (0.32.3); GPU (0.40.17) | GPU (0.33.0, Python 3.12 and 3.14; 0.35.0; 0.36.0) | GPU (0.5.23) | CPU (the full core suite) and GPU (RTX 4090, A40) | not yet: against a fake service only |

With Ollama and the default `render = "engine"`, Ollama applies the chat
template through its chat API and does not report the prompt it renders,
so the prompt cannot be pinned and a run reaches *declared* at most. Ollama
also applies its own repetition penalty (1.1) unless the model's Modelfile
sets `PARAMETER repeat_penalty 1.0`. With `render = "hermeval"`, hermeval
applies the model's own template and sends the finished text through
Ollama's native API, setting the penalty in each request; the prompt text
is pinned, and runs reach *verified* and *hermetic*. Whether Ollama adds a
start token of its own to text that already begins with one is measured,
not assumed: Ollama 0.32 adds none.

llama.cpp and vLLM report the tokens they render. With `render = "hermeval"`,
when the engine would add a start token to text whose template already
wrote one (Mistral's `<s>`), hermeval sends the prompt as tokens with a
single start token. SGLang reports no tokens for text, so whether it adds
its own is measured from its prompt token counts (SGLang 0.5.23 does); when
it does, hermeval sends the text without the template's start token, so the
model gets one. The same measurement is made for any other server run as
`engine.name = "hosted"` (TGI, LMDeploy, a provider); when it cannot be
made, the checklist says so and the run stays below *hermetic*. A server
that adds more than one token of its own to every prompt (one that applies
a chat template to completions, as Ollama's `/v1` does) is refused for
`render = "hermeval"`, since the text would be templated twice. For multiple
choice by probability, the context is scored with one start token too. With `render = "plain"`, any engine's prompts can be pinned
by their text (`text_sha256`). With
`render = "engine"`, the text llama.cpp builds is compared with the model's
own template where hermeval has it (`local.model_path`): llama.cpp b9190
drops Gemma 3's system message, which the checklist reports.

The reference engine is hermeval's own: `hermeval reference-server MODEL`
serves a model directory with Hugging Face transformers, one request at a
time, greedily, in fp32 by default (`--dtype`), the plainest way to run a
model and the reference the published studies compare engines with [1, 3].
Specs use `engine.name = "transformers"`. It is slow, and an fp32 7B model
needs about 30 GB of GPU memory. It is designed to repeat its answers (one
request at a time, PyTorch's deterministic algorithms, which stop it with an
error where an operation has no deterministic version). In the [review's
GPU runs](../experiments/review-gpu/RESULTS.md) it repeated its answers
exactly and gave the same answers on an RTX 4090 and an A40, from the
environment `engines/transformers/uv.lock` pinned then (PyTorch 2.14.0,
transformers 5.20.2). The lock now pins transformers 5.25.1, for a
security fix; on an A40, in fp32, 40 questions twice, it gave the same 80
answers, word for word, as 5.20.2 did there. The server
sets `USE_HUB_KERNELS=NO`, so transformers never downloads kernels from the
Hugging Face Hub (which 5.25 does by default for some layers, FP8 among
them); it runs only the code its lock pins.

It takes the completions API's forms of `prompt`: a text, a token list,
or a list of either, as lm-evaluation-harness's `local-completions` model
sends them (a batch of token lists). A batch is answered one prompt at a
time, in order, so each answer is the one it would get alone. With `echo`,
the prompt's tokens and their log-probabilities come first, then any
generated tokens, which is how the harness reads a choice's probability
(it sends `max_tokens` 1 and leaves out the last entry). The generated
token is there even when it is the end token, as an entry with no text,
as vLLM gives it; otherwise the harness would cut the choice's own last
token. So the harness and hermeval can be run against
the same reference server and compared item by item.

"Live" means real runs on the engine: a Mac CPU for the first experiment,
and an NVIDIA RTX 4090 for the [GPU results](../experiments/feasibility/GPU-RESULTS.md).
The unit tests also run every engine's code paths against a fake
OpenAI-compatible server, so they need no engine or GPU.

On a Linux machine with an NVIDIA GPU, `nix develop .#gpu` gives llama.cpp
and Ollama built with CUDA (from the NixOS CUDA cache; trust it with
`tools/install-nix.sh` or the [NixOS wiki](https://wiki.nixos.org/wiki/CUDA)).
vLLM and SGLang need such a machine too, but not that shell: from a clone,
in `nix develop`, `cd engines/vllm && uv sync --locked` (vLLM 0.36.0, whose
log-probabilities on an RTX 4090 were those of 0.35.0, bit for bit, on 700
multiple-choice questions; on an A40 0.35.0's answers repeated exactly,
and 76 to 78 of 80 verdicts were those of 0.33.0's greedy runs on an RTX
4090); for
SGLang 0.5.23 likewise in `engines/sglang`, inside `nix develop .#sglang`,
which adds NVIDIA's compiler for the kernels SGLang compiles when it starts
(and leaves out llama.cpp and Ollama). Install one engine at a time: two
`uv sync` runs share uv's cache, and the second can give up waiting for it
("Timeout (300s) when waiting for lock"); if you must run them together, set
`UV_LOCK_TIMEOUT=3600`. With SGLang, start it with
`--enable-deterministic-inference` (or `--disable-radix-cache`): with its
radix cache on and its deterministic mode off, answers changed between
repeats even one request at a time, so the checklist warns and the run stays
below *hermetic*. Hosted services take `engine.provider` and `local.api_key_env`
(the name of the environment variable holding the key, which is never
written to disk); their runs never reach *verified*, since the weights
behind a hosted model cannot be seen.
