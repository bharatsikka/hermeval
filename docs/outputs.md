# The spec, what a run records, and what the report measures

Everything hermeval writes is plain JSON, so another program (or a paper's
appendix) can use it without hermeval. This page lists every key of a spec,
says what is in each file a run writes, and what each number in the report
means.

The measures are the ones used by the studies hermeval builds on; the
numbers in square brackets are the [references in the README](../README.md#references).

## The spec

A spec is a TOML file. hermeval refuses a table or key it does not know,
and suggests the one you probably meant (`temprature` gives "Did you mean
temperature?"). The one exception is `[settings]`: its keys are sent to the
engine as they are, so an engine's own setting is allowed, with a warning.
`[run]` and `[local]` are not part of the spec's hash; everything else is.

**`[run]`** (optional)

| Key | Type | Meaning |
|---|---|---|
| `name` | text | a label for the run and its results directory |

**`[local]`** (required): where things are on this machine. Paths are
relative to the spec file.

| Key | Type | Meaning |
|---|---|---|
| `endpoint` | text | the engine's OpenAI-compatible address, ending in `/v1` |
| `dataset_path` | text | the questions file (see [The dataset](#the-dataset)) |
| `model_path` | text | optional: the model file or directory, so hermeval can hash it and read its chat template |
| `api_key_env` | text | hosted services: the name of the environment variable holding the key |

**`[engine]`** (required)

| Key | Type | Meaning |
|---|---|---|
| `name` | text | `llama.cpp`, `ollama`, `vllm`, `sglang` or `hosted` |
| `version` | text | checked against what the engine reports; a mismatch stops the run |
| `flags` | text | how the engine was started, recorded so others can start it the same way; the options the engine reports are compared with what it reports (see [Engine configuration](#engine-configuration)) |
| `chat_template` | text | a note on the engine's templating, recorded only |
| `provider`, `router`, `fallbacks` | text, text, true/false | hosted services; see [below](#hosted-services-and-routers) |

**`[model]`** (required)

| Key | Type | Meaning |
|---|---|---|
| `name` | text | the model's name; also the name it is requested by, unless `served_name` is set |
| `served_name` | text | the name the engine serves it under (llama.cpp's `--alias`, Ollama's model name), if different from `name` |
| `format`, `quantisation`, `revision` | text | recorded with the run, for example `gguf`, `Q4_K_M`, a hub revision |
| `weights_sha256` | text | pins a GGUF model: a hash of its contents that does not depend on their order or on how the model was once split into files, so it matches in every engine (`hermeval weights FILE`; see [The GGUF weights hash](#the-gguf-weights-hash)) |
| `sha256` | text | pins any other model: the hash of the file, or of every file in a directory (`hermeval weights FILE` or `hermeval weights DIRECTORY`) |

**`[dataset]`** (required)

| Key | Type | Meaning |
|---|---|---|
| `name`, `split` | text | recorded with the run |
| `items` | whole number, at least 1 | use only the first N questions, in file order; leave it out to use them all |
| `sha256` | text | pins the questions file; a different file stops the run |

**`[prompt]`** (required)

| Key | Type | Meaning |
|---|---|---|
| `system` | text | the system message sent before every question |
| `template` | text | what each question is put into; `{question}` is replaced by it |
| `render` | `engine` or `hermeval` | who applies the model's chat template; see [below](#who-applies-the-chat-template) |
| `chat_template_path`, `chat_template_sha256` | text | with `render = "hermeval"`: a template file to use instead of the model's own, and the template's hash |
| `tokens_sha256` | text | pins the rendered prompts as tokens, where the engine reports them (llama.cpp, vLLM) |
| `text_sha256` | text | pins the finished prompt text, with `render = "hermeval"` |

**`[settings]`** (required): sent with every request, except
`context_length`.

| Key | Type | Meaning |
|---|---|---|
| `temperature` | number, 0 or more | 0 always picks the most likely token, for repeatable answers |
| `seed` | whole number | fixes the engine's random choices |
| `max_tokens` | whole number | the longest answer; without it each engine uses its own limit |
| `top_p`, `top_k`, `min_p` | number | sampling limits; they matter only above temperature 0 |
| `repeat_penalty`, `presence_penalty`, `frequency_penalty`, `stop` | number, or text for `stop` | passed to the engine as given |
| `cache_prompt` | true/false | llama.cpp: `false` stops reuse of work between requests, which changes answers |
| `logprobs`, `top_logprobs` | true/false, whole number | record token probabilities (and the 5 most likely alternatives) for token-level comparison; much slower on llama.cpp and Ollama (see [Recording token probabilities](#responsesjsonl)) |
| `stream` | true/false | receive answers token by token, to time them; see [Streaming](#streaming-for-timing) |
| `context_length` | whole number | the context the engine was started with, per request (for llama.cpp, per slot); recorded, not sent, and checked where the engine reports it (see [Engine configuration](#engine-configuration)) |

**`[scoring]`** (optional)

| Key | Type | Meaning |
|---|---|---|
| `method` | `last_number` or `gsm8k` | how an answer is read; see [Scoring](#scoring) |
| `question_field`, `answer_field` | text | the dataset's field names, if not `question` and `answer` |

**`[determinism]`** (optional)

| Key | Type | Meaning |
|---|---|---|
| `repeats` | whole number, at least 1 | how many times to run the same pass |
| `seeds` | list of whole numbers | run the dataset once per seed |
| `cold_start` | true/false | Ollama: unload the model before every request |
| `required` | true/false | `true`: a setting that makes answers unrepeatable stops the run instead of being a warning |

**`[batching]`** (optional)

| Key | Type | Meaning |
|---|---|---|
| `concurrency` | whole number, at least 1 | requests in flight at once; above 1, an answer can depend on what else is in the batch |

### The dataset

A JSON Lines file: one JSON object per line, each with a question and its
reference answer, by default in the fields `question` and `answer`:

```json
{"question": "Tom has 3 apples and buys 2 more. How many has he?", "answer": "3 + 2 = 5\n#### 5"}
```

The reference value is the number after `####` (the GSM8K convention), or
the last number in the answer when there is no `####`, so `"answer": "5"`
works too.

### Hermetic

A run is *hermetic* when the dataset and the weights are pinned by hash and
the engine was seen to load those weights, with nothing in the checklist to
fix. It says the inputs are known; it does not say the answers repeat. The
checklist's repeatability items, and repeats in the report, say that.
`hermeval check` and the end of a run list what is still open beside the
verdict, and every manifest records it under `checklist`.

Hermetic depends on the hashes alone. The checklist also compares what the
spec declares about the engine with what the engine reports, where it
reports it (see [Engine configuration](#engine-configuration)): a context
smaller than `settings.context_length` stops the run, and an option in
`engine.flags` that the engine contradicts is a warning. These do not change
the verdict, because `engine.flags` is a record, not a pin: options an
engine does not report are taken as written. Among the repeatability items,
vLLM's prefix cache (on unless vLLM is started with
`--no-enable-prefix-caching`) is a warning like llama.cpp's `cache_prompt`;
in one 1.5B run on vLLM 0.33, 17% of prompt tokens came from that cache, and
answers changed between repeats.

Every answer in a run comes from the hermeval revision and environment its
manifest records: a stopped run continues only with those (see
[Stopping and continuing a run](#stopping-and-continuing-a-run)).

## The files of a run

A run is a directory named after the run and the first twelve characters of
its spec hash, for example `results/my-first-run-1a2b3c4d5e6f/`:

| File | What it holds | Written |
|---|---|---|
| `manifest.json` | what was declared and what was observed about the environment | when the run starts |
| `responses.jsonl` | one line per answer, with the engine's full reply | as each answer arrives |
| `summary.json` | the run's scores, lengths and timing | when the run completes |

## manifest.json

| Field | Meaning |
|---|---|
| `spec`, `spec_hash` | the spec as run, and its hash; two runs with the same hash declared the same inputs |
| `hermetic`, `unpinned` | whether the dataset and weights were pinned and the weights verified; what was left unpinned |
| `checklist` | what `hermeval check` left open when the run started (its warnings), and its verdict |
| `model` | the hashes of the weights the engine loaded (`served`; for GGUF both `weights_sha256` and `weights_sha256_legacy`), whether they match the spec (`verified`), and which hash matched (`matched`: `weights_sha256`, `weights_sha256_legacy` or `sha256`) |
| `dataset` | the dataset file's hash |
| `prompts` | who applied the chat template (`render`), the template's source and hash, and the hashes and number of tokens of all rendered prompts |
| `engine_observed.version` | the version the engine reports about itself |
| `engine_observed.generation_defaults` | the settings the engine applies when a request does not give them |
| `engine_observed.chat_template`, `chat_template_sha256` | the template the engine wraps messages in |
| `engine_observed.bos_token` | the token the engine may put at the start of a prompt |
| `engine_configuration` | how the engine says it was started, where it can say: `context_length`, `prefix_caching` (true, false, or null when the engine does not say), and `reported`, what it reported as it reported it (see [Engine configuration](#engine-configuration)) |
| `engine_lock` | for vLLM and SGLang, the lock file they were installed from, with its hash |
| `hosted` | for a hosted service: the provider and router declared, and the date of the evaluation |
| `host` | operating system, processor, Python version |
| `gpus`, `gpu_count`, `cuda` | each GPU's name, driver and memory; how many; the CUDA version |
| `gpu_memory_used_mib` | memory in use on each GPU when the run started (and, in `summary.json`, when it ended) |
| `repository`, `environment` | the commit and `flake.lock` hash of the repository the spec is in; the commit of hermeval's Nix environment |
| `started_at`, `hermeval_version`, `hermeval_revision` | when the run started, and with which hermeval: its version and the commit it was built from |
| `resumed_anyway` | only when a stopped run was continued with `--resume-anyway` by another hermeval revision or environment: each one's `hermeval_revision`, `environment` and time (`at`) |

`generation_defaults` matters more than it looks. The largest differences
between engines in [1] came from settings no one had declared: Ollama's
default repetition penalty, and a start token it adds to the prompt. hermeval
records what the engine would apply, and `hermeval check` warns when the
spec leaves such a setting to the engine.

## responses.jsonl

One line per answer:

| Field | Meaning |
|---|---|
| `seed`, `repeat`, `item` | which pass through the dataset, and which question (by position) |
| `item_sha256` | the hash of the question itself, so answers can be matched without the dataset's order |
| `request_sha256` | the hash of the exact request sent |
| `prompt` | the rendered prompt's token count and hashes, where the engine can report them |
| `text` | the answer |
| `predicted`, `expected`, `correct` | the value read from the answer (null if none was found), the reference value, the verdict |
| `finish_reason` | why the engine stopped; `length` means the answer was cut off |
| `prompt_tokens`, `completion_tokens` | the engine's own token counts |
| `seconds` | how long the request took |
| `first_token_seconds`, `token_gaps` | streamed answers only: seconds until the first token, and the seconds between each later one |
| `system_fingerprint`, `model_reported`, `provider_reported` | who answered, as the engine or service said; for a router, the provider it chose |
| `request` | the exact request sent (its hash is `request_sha256`) |
| `raw` | the engine's whole reply, including token probabilities when asked for; a streamed reply is put back together into the same shape |

To record token probabilities, add to `[settings]`:

```toml
logprobs = true
top_logprobs = 5
```

Without them, runs can be compared by their text and verdicts but not token
by token. llama.cpp, Ollama, vLLM and SGLang accept these two settings;
hosted services mostly do.

They are not free on llama.cpp: build 9190 generated 8.5 tokens per second
with them and 164 without, on an RTX 4090. Ollama runs models with
llama.cpp's library and is expected to slow down the same way (not measured
separately). The checklist warns about it (*speed*) on both engines. For a
long run, leave them off and record them in a separate run on a few
questions, for the token-level comparisons.

## Engine configuration

`engine.flags` records how the engine was started. Where the engine reports
its configuration, `hermeval check` compares the two, and every run records
what the engine reported (`engine_configuration` in the manifest):

| Engine | Read from | Compared with `engine.flags` | Context | Prefix cache |
|---|---|---|---|---|
| llama.cpp | `/props` | `-c`/`--ctx-size` (the context of each slot, or of all slots together), `-np`/`--parallel` | `n_ctx`, per slot | a per-request setting, `cache_prompt` |
| vLLM | `/v1/models`, `/metrics` | `--max-model-len`, `--enable-prefix-caching`/`--no-enable-prefix-caching`, `--block-size`, `--gpu-memory-utilization`, `--kv-cache-dtype`, `--prefix-caching-hash-algo` | `max_model_len` | `enable_prefix_caching` in `vllm:cache_config_info` |
| SGLang | `/server_info` (or the older `/get_server_info`) | every option it reports, by name, except paths | `context_length` | `disable_radix_cache` |
| Ollama, hosted | nothing | nothing | | |

For vLLM, `reported` also holds the prefix cache's counters when the run
started (`prefix_cache_queries`, `prefix_cache_hits`: prompt tokens looked
up, and found, since vLLM started). vLLM's fuller `/server_info` exists only
when vLLM runs with `VLLM_SERVER_DEV_MODE=1`, so hermeval does not use it.
When `/metrics` cannot be read, the prefix cache is taken to be on, vLLM's
default, unless `engine.flags` has `--no-enable-prefix-caching`. For SGLang,
`reported` includes `launch_command`, the command line it was started with.

The comparison is deliberately narrow: an option is compared only when the
engine reports it under a known name and the values can be compared plainly
(numbers as numbers, a flag without a value as true). Paths are skipped,
since a relative path and the absolute one the engine reports name the same
directory. A contradiction is a warning: one of the two is wrong, and the
record should be corrected. The context length is the exception: when the
engine reports less room per request than `settings.context_length`
declares, the spec cannot run as declared, and the run stops; more room than
declared is a warning, with the engine's value offered as the fix.

## The GGUF weights hash

`weights_sha256` hashes each metadata entry and each tensor of a GGUF file
on its own, and combines them sorted by name, so the order of the file does
not matter (Ollama reorders the file it imports) and any change to a value
or a weight does. Three metadata keys are left out: `split.no`,
`split.count` and `split.tensors.count`. They only record how a model was
once split into several files. `llama-gguf-split --merge` keeps them in the
merged file and Ollama drops them from its copy, so with them the merged
file and Ollama's copy of it hashed differently although all 339 tensors and
all other metadata were the same.

hermeval 0.1.2 and earlier included those keys. That hash is still computed,
as `weights_sha256_legacy`, and a declared `weights_sha256` verifies when it
matches either: a spec pinned before still verifies, and the checklist says
when it is the legacy hash that matched. For a file without split keys, which
is most files, the two hashes are the same. `hermeval weights` prints the
legacy hash only when it differs, and the manifest records which one matched
(`model.matched`). New pins should use `weights_sha256`, which `hermeval
check` and `hermeval weights` suggest.

## Stopping and continuing a run

A run that stops part-way (stopped, interrupted, or an engine that failed)
continues where it stopped when started again with the same spec and
results folder: the answers stored are kept, and only the rest are asked.
It continues only when the hermeval revision (`hermeval_revision`) and the
environment (`environment`, the commit of hermeval's Nix shell) are the ones
in the run's manifest; otherwise `hermeval run` refuses, naming both, so a
manifest never describes answers that another build of hermeval produced.
`--resume-anyway` (in the UI, **Continue a run another hermeval build
started**) continues regardless and records each such continuation in the
manifest under `resumed_anyway`. A run that has every answer asks nothing,
so it is not refused. A revision ending in `-dirty` (uncommitted changes)
cannot tell two sets of uncommitted changes apart.

## Who applies the chat template

A model expects its prompt wrapped in its own chat template (markers for
the system message, the user's message and where its answer starts). By
default the engine applies it: hermeval sends the messages. The studies
hermeval builds on apply it themselves and give the engine finished text,
so that no engine can wrap it differently [1, 2]. To do that:

```toml
[prompt]
render = "hermeval"
# chat_template_path = "template.jinja"   # otherwise the model file's own
```

The template is read from the model itself: a GGUF file's metadata, or a
model directory's `tokenizer_config.json` or `chat_template.jinja`. So it
is pinned with the weights, and its hash is recorded in the manifest
(`prompts.template`); `prompt.chat_template_sha256` declares it. Templates
are code written by whoever published the model, so hermeval runs them in a
sandbox that cannot reach files or the network.

The finished text goes to each engine without any wrapping: to
`/v1/completions` for llama.cpp, vLLM and SGLang, and to Ollama's native
API in raw mode (its OpenAI-style completions endpoint would wrap the text
a second time). `prompt.text_sha256` pins the finished text on every
engine, including those that cannot report their tokens.

Checked on llama.cpp and Ollama with ten questions each: with the template
applied by hermeval, each engine gave exactly the same answers as with its
own templating, token for token. No answer differed, the log-probability
difference on every token was 0.0000, and the prompt length was the same
946 tokens both ways. hermeval's rendering also matched llama.cpp's own
template output byte for byte. So switching to `render = "hermeval"`
removes one possible source of difference between engines without adding
another (see `experiments/feasibility/README.md`).

What hermeval cannot control is a token an engine adds on its own, such as
a start token: [1] found Ollama adding one even in raw mode. The report's
"Prompt tokens differ" column shows when two engines counted different
prompt lengths for the same text.

## Streaming, for timing

To measure how long the first token takes and the time between tokens, as
[1] does, add to `[settings]`:

```toml
stream = true
```

The engine then sends the answer token by token. hermeval puts it back
together, so a streamed answer is stored and scored exactly like a whole
one; only the timing is added. On llama.cpp and Ollama, streamed and whole
answers were checked to be identical.

## Seeds, repeats and passes

A *pass* is one trip through the dataset. `repeats` runs the same pass
again with nothing changed, to see whether the answers repeat. `seeds`
runs the dataset once per seed, as [1] does with twelve:

```toml
[determinism]
repeats = 2
seeds = [0, 1, 2]
```

That is six passes: two for each seed.

## The report

```sh
hermeval report results/baseline results/other
```

The first run is the baseline. `--format json` and `--format csv` give the
same numbers for other programs.

### Each run

| Column | Meaning |
|---|---|
| Score | share of right answers in the first pass |
| 95% interval, Width | bootstrap interval for the score, and how wide it is |
| Score range, Spread | lowest and highest score over all passes, and their standard deviation ("Std@Acc" in [2]) |
| Answers changed | share of questions whose answer text differs between repeats of one seed |
| Verdicts changed | share whose right/wrong verdict differs between those repeats |
| Parted at token | for the answers that changed, the average position of the first differing token ("Div_Index" in [2]) |
| Top-1 probability spread | before the answers part, how much the chosen token's probability varies across repeats ("Avg_Std@top1_prob" in [2]) |
| Output tokens, Length spread | average answer length, and how much each answer's length varies across passes ("Avg_Std@Output_Length" in [2]) |
| Cut off | share of answers that hit the length limit |
| No answer found | share of answers with no value to score |
| Seconds per answer, 95th percentile, Tokens per second | timing as seen from hermeval |
| First token, 95th percentile | streamed runs: seconds until the first token arrived ("TTFT" in [1]); `--format json` also gives the median and the 99th percentile |
| Between tokens | streamed runs: average time between tokens ("ITL" in [1]) |
| After the first token | streamed runs: tokens per second once the first has arrived |
| Unexplained prompt tokens | questions where the engine counted more or fewer prompt tokens than the rendered prompt has: a sign it added a token of its own |
| System fingerprints, Models reported, Providers reported | every value seen during the run; more than one fingerprint means something behind the endpoint changed, and the report says so |
| pass@k | with several passes: the chance that at least one of k answers to a question is right (pass@1 is the mean score over all passes) [2] |

### Each run against the baseline

| Column | Meaning |
|---|---|
| Difference, 95% interval | score minus the baseline's, with a paired bootstrap interval |
| McNemar p, Adjusted p | paired test of the verdicts; the second is corrected for making several comparisons at once (Benjamini-Hochberg, as in [3]) |
| Larger than the baseline interval's width | whether the difference exceeds the baseline's own uncertainty |
| Answers differ | share of questions where the two runs give a different answer value, right or wrong (the "disagreement rate" of [1]) |
| Verdicts differ, Severe | share where one is right and the other wrong; severe above 5% [3] |
| Kappa | agreement of the verdicts beyond chance (Cohen's kappa, as in [3]); 1 is full agreement |
| Answers parted, Parted at token | share of answers whose tokens differ, and where on average |
| Divergence score | that position divided by the longer answer's length, averaged; 1 means identical [1] |
| Log-probability error | on the tokens both answers share, the root mean squared difference of the chosen token's log-probability [1] |
| Top-5 overlap | on those tokens, how much the five most probable candidates overlap; 1 is identical [1] |
| Length bias, Length magnitude | average signed and absolute difference in answer length, in tokens [1] |
| Within 25 tokens | share of answers whose length is within 25 tokens of the baseline's [1] |
| Prompt tokens differ | questions where the two engines counted different prompt lengths |

### Across all runs

With two or more runs, the report also measures how much the same
questions vary across all of them at once, as [2] does across its runtime
configurations: the spread and range of the score ("Std@Acc"), the share of
questions whose verdict is not the same in every run, the share whose
answers are not identical in every run and where they first part
("Div_Percent", "Div_Index"), how much the chosen token's probability
varies before that ("Avg_Std@top1_prob"), and how much each answer's length
varies ("Avg_Std@Output_Length").

## Scoring

`[scoring] method` chooses how an answer is read:

| Method | Reads |
|---|---|
| `last_number` (default) | the last number in the answer |
| `gsm8k` | as [1]'s code does: a number after `####`, then in `\boxed{}`, then after "The answer is", and only then the last number |

The reference answer's number is the one after `####`.

A dash means the number could not be computed: usually because token
probabilities were not recorded, or the run has a single pass.

## Hosted services and routers

hermeval is built for engines you run yourself, where every input can be
pinned. It can also run against a hosted service or a router with an
OpenAI-compatible endpoint, recording what [1] asks for in that case:

```toml
[local]
endpoint = "https://api.example.com/v1"
api_key_env = "EXAMPLE_API_KEY"   # the name of the variable, never the key

[engine]
name = "hosted"
provider = "example"              # the company or service
# router = "..."                  # if requests go through a router
# fallbacks = false               # whether the router may switch provider
```

The key is read from the environment variable when the run starts and is
never written to any file. Every run records the provider, the date, and,
for every answer, the model, system fingerprint and provider the service
reported.

Such a run is never `hermetic`: the weights behind a hosted model name
cannot be verified and may change. `hermeval check` says so, and the
report shows whether the fingerprint changed during the run. Treat the
result as belonging to the day it was made, and repeat important
evaluations.
