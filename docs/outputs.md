# The spec, what a run records, and what the report measures

Everything hermeval writes is plain JSON, so another program (or a paper's
appendix) can use it without hermeval. This page lists every key of a spec,
says what is in each file a run writes, and what each number in the report
means.

The measures are the ones used by the studies hermeval builds on; the
numbers in square brackets are the [references in the README](background.md#references).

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
| `task_path` | text | with `[task]`: the lm-evaluation-harness task file (YAML); see [Tasks](#tasks) |
| `fewshot_path` | text | with `prompt.fewshot`: the file of worked examples (JSON Lines, like the dataset); see [Few-shot examples](#few-shot-examples) |
| `rows_path` | text | each pinned row's hash, one per line (a lock file's `.rows` file; `suite core` sets it). A run on other rows then says which rows differ, and a run on the first `dataset.items` rows that are the pinned ones, row by row, is comparable on them; see [The core suite](suite.md) |
| `prompt_rows_path` | text | each pinned prompt's text hash, one per row (`suite core` sets it from its `prompts.rows/`): with `prompt.text_sha256` and `render = "plain"`, a run whose prompts are the first pinned ones, row by row, is verified even when the rest of the file differs; see [The core suite](suite.md) |

**`[engine]`** (required)

| Key | Type | Meaning |
|---|---|---|
| `name` | text | `llama.cpp`, `ollama`, `vllm`, `sglang`, `transformers` (hermeval's reference server) or `hosted` |
| `version` | text | checked against what the engine reports; a mismatch stops the run |
| `flags` | text | how the engine was started, recorded so others can start it the same way; the options the engine reports are compared with what it reports (see [Engine configuration](#engine-configuration)) |
| `chat_template` | text | a note on the engine's templating, recorded only |
| `provider`, `router`, `fallbacks` | text, text, true/false | hosted services; see [below](#hosted-services-and-routers) |
| `image` | text | the container image the engine runs from, by digest (`vllm/vllm-openai@sha256:...`); verified with docker or podman as the image of the container publishing the endpoint's port, which identifies the engine's build for *hermetic*. A tag can move, so a tag alone is not enough |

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
| `sha256` | text | pins the questions file's bytes; a different file stops the run, unless `content_sha256` matches |
| `content_sha256` | text | pins the rows (canonical JSON per row, in order), whatever the file's format or escaping: the same rows in another file are accepted, other rows stop the run (or with `run --allow-mismatch`, mark it not comparable). See [Datasets, offline and air-gapped use](offline.md) |
| `format` | `jsonl`, `json`, `parquet` or `csv` | the file's format; by default from its extension |
| `licence` | text | the dataset's licence, from its card (for example `MIT`, `CC-BY-SA-4.0`); recorded with the run, and the checklist warns when it is missing or does not allow commercial use (a Creative Commons NC licence, "research only") |
| `source` | text | where the file came from, recorded with the run; `hermeval fetch-dataset` prints it for a Hugging Face dataset at a commit (`hf://openai/gsm8k@<commit>`) |

**`[prompt]`** (required)

| Key | Type | Meaning |
|---|---|---|
| `system` | text | the system message sent before every question |
| `template` | text | what each question is put into; `{question}` is replaced by it, and `{choices}` by a multiple-choice question's choices, one per line after their label (`A. ...`); without a template the question is sent as it is |
| `render` | `engine`, `hermeval` or `plain` | who applies the model's chat template: the engine, hermeval, or nobody (`plain`: the text is sent as it is, as lm-evaluation-harness does for a base model; `system` is then not allowed); see [below](#who-applies-the-chat-template) |
| `chat_template_path`, `chat_template_sha256` | text | with `render = "hermeval"`: a template file to use instead of the model's own, and the template's hash |
| `tokens_sha256` | text | pins the rendered prompts as tokens, where the engine reports them (llama.cpp, vLLM). The value the checklist offers covers every question in the dataset file, so the same pin verifies a run on its first part (`dataset.items`), such as a smoke test before the full run; a pin over only the questions used is accepted too |
| `text_sha256` | text | pins the finished prompt text, with `render = "hermeval"`; like `tokens_sha256`, the offered value covers the whole dataset file |
| `date` | text, YYYY-MM-DD | the date a chat template sees when it prints one (Llama 3's and others' do); without it, today's, so the prompt changes from day to day, and the checklist says so. The manifest records the date used (`prompts.template.date`) |
| `fewshot` | whole number, 0 or more | how many worked examples come before each question: the first N of `local.fewshot_path` |
| `fewshot_sha256` | text | pins the examples file; a different file stops the run |

**`[settings]`** (required): sent with every request, except
`context_length`. With them, every request sends the neutral value of each
other sampling setting the engine takes, so the engine has no default of
its own left to apply (a model's `generation_config.json` in vLLM, a
sampler an engine turns on by default):

| Engine | Sent unless the spec sets it |
|---|---|
| llama.cpp | `top_k` 0, `top_p` 1, `min_p` 0, `typical_p` 1, `repeat_penalty` 1, `presence_penalty` 0, `frequency_penalty` 0, `mirostat` 0, `dry_multiplier` 0, `xtc_probability` 0, `top_n_sigma` −1 |
| Ollama, finished text (`render = "hermeval"` or `"plain"`) | `top_k` 0, `top_p` 1, `min_p` 0, `typical_p` 1, `repeat_penalty` 1, `presence_penalty` 0, `frequency_penalty` 0 |
| Ollama, its own template (`render = "engine"`) | `top_p` 1, `presence_penalty` 0, `frequency_penalty` 0: its OpenAI-compatible route takes no repetition penalty, so the checklist checks the Modelfile's |
| vLLM | `top_k` −1 (which every vLLM release accepts), `top_p` 1, `min_p` 0, `repetition_penalty` 1, `presence_penalty` 0, `frequency_penalty` 0 |
| SGLang | `top_k` −1, `top_p` 1, `min_p` 0, `repetition_penalty` 1, `presence_penalty` 0, `frequency_penalty` 0 |
| transformers reference | nothing: it decodes greedily with no sampler |
| hosted | nothing: a service's defaults are its own, and some reject sampling keys |

`temperature`, `seed` and `max_tokens` have no neutral value and are the
spec's to declare. The manifest records what was sent (`settings_sent`).
A setting declared under another engine's name (`repetition_penalty` on
llama.cpp) stops the run, since the engine would ignore it.

| Key | Type | Meaning |
|---|---|---|
| `temperature` | number, 0 or more | 0 always picks the most likely token, for repeatable answers |
| `seed` | whole number | fixes the engine's random choices |
| `max_tokens` | whole number | the longest answer; without it each engine uses its own limit |
| `top_p`, `top_k`, `min_p` | number | sampling limits; they matter only above temperature 0 |
| `repeat_penalty` (llama.cpp, Ollama), `repetition_penalty` (vLLM, SGLang), `presence_penalty`, `frequency_penalty`, `stop` | number, or text for `stop` | passed to the engine as given; the name must be the engine's |
| `cache_prompt` | true/false | llama.cpp: `false` stops reuse of work between requests, which changes answers |
| `logprobs`, `top_logprobs` | true/false, whole number | record token probabilities (and the 5 most likely alternatives) for token-level comparison; much slower on llama.cpp and Ollama (see [Recording token probabilities](#responsesjsonl)) |
| `stream` | true/false | receive answers token by token, to time them; see [Streaming](#streaming-for-timing) |
| `context_length` | whole number | the context the engine was started with, per request (for llama.cpp, per slot); recorded, not sent, and checked where the engine reports it (see [Engine configuration](#engine-configuration)) |

**`[scoring]`** (optional): how answers are scored; see [Tasks](#tasks).
A key that does not apply to the method is refused.

| Key | Type | Meaning |
|---|---|---|
| `method` | `last_number`, `gsm8k`, `exact_match`, `regex`, `token_f1`, `rouge_l`, `bleu`, `multiple_choice` or `choice_logprob` | how an answer is scored |
| `question_field`, `answer_field` | text | the dataset's field names, if not `question` and `answer` |
| `choices_field` | text | multiple choice: the field holding the list of choices |
| `choice_fields` | list of texts | multiple choice: one field per choice, instead of `choices_field` |
| `labels` | list of texts | multiple choice: the labels of the choices, `A`, `B`, `C`, ... by default |
| `choice_continuation` | `text` or `label` | `choice_logprob`: score each choice's text after the prompt (default), or its label |
| `target_delimiter` | text | `choice_logprob`: what comes between the prompt and the choice; a space by default, as in the harness |
| `normalise` | list of texts | text methods: what is ignored when comparing, from `strip`, `case`, `punctuation`, `articles`, `whitespace`; by default `["strip"]`, and SQuAD's `["case", "punctuation", "articles", "whitespace"]` for `token_f1`, `rouge_l` and `bleu` |
| `ignore` | list of texts | text methods: regular expressions whose matches are removed from the answer and the reference before comparing |
| `pattern` | text | text methods: a regular expression that reads the answer out of the reply (its first group that matched, else the whole match); required by `regex` |
| `match` | `last` or `first` | which match of `pattern` is read; `last` by default |
| `threshold` | number from 0 to 1 | `token_f1`, `rouge_l`, `bleu`: an answer counts as right from this value; 1 by default |
| `metric` | `accuracy`, `acc_norm`, `mean` or `corpus_bleu` | what the score, its interval and the paired tests are computed on; by default `mean` for `token_f1` and `rouge_l`, `corpus_bleu` for `bleu`, `accuracy` for the rest (`acc_norm` for `choice_logprob` only) |

**`[task]`** (optional): an lm-evaluation-harness task file defines the
task instead of `[scoring]`; see [Tasks](#tasks). Needs `local.task_path`.

| Key | Type | Meaning |
|---|---|---|
| `source` | `lm-evaluation-harness` | where the task file comes from |
| `name` | text | the task's name (`task:` in its file); checked against the file |
| `version` | text | the task's version (`metadata.version` in its file); checked against the file |
| `sha256` | text | pins the task file (and any file it includes); a different file stops the run |
| `harness_version` | text | the lm-evaluation-harness release the file was taken from; recorded |
| `num_fewshot` | whole number | the examples before each question, overriding the task file's (as `lm_eval --num_fewshot` does); `0` runs it zero-shot. Examples come from `local.fewshot_path`, drawn as the harness draws them ([hermeval with lm-evaluation-harness](harness.md#harness-task-files-in-hermeval-with-few-shot-examples)) |
| `fewshot_seed` | whole number | the harness's `fewshot_random_seed`; 1234 unless set |
| `metric` | `accuracy`, `acc_norm` or `mean` | what the score is computed on; `accuracy` unless set |

**`[determinism]`** (optional)

| Key | Type | Meaning |
|---|---|---|
| `repeats` | whole number, at least 1 | how many times to run the same pass |
| `seeds` | list of whole numbers | run the dataset once per seed |
| `cold_start` | true/false | Ollama: unload the model before every request |
| `required` | true/false | `true`: a setting that makes answers unrepeatable stops the run instead of being a warning |
| `order` | `file` or `shuffled` | the order the questions are asked in: the file's (the default), or shuffled with `order_seed`; every pass uses the same order. What an engine reuses between requests depends on what came before, so the order is an input |
| `order_seed` | whole number | the seed of a shuffled order (0 by default) |

**`[batching]`** (optional)

| Key | Type | Meaning |
|---|---|---|
| `concurrency` | whole number, at least 1 | requests in flight at once; above 1, an answer can depend on what else is in the batch |

**`[hardware]`** (optional): the hardware the run must have. It is compared
with the machine, and a different machine stops the run. Part of the
spec's hash; needed for *hermetic*. `hermeval check` offers the values it
sees.

| Key | Type | Meaning |
|---|---|---|
| `gpu` | text | part of every GPU's name as `nvidia-smi` gives it (`"RTX 4090"`) |
| `gpu_count` | whole number, 0 or more | how many GPUs; 0 for a machine without an NVIDIA GPU |
| `driver` | text | the NVIDIA driver version, exactly |
| `cpu` | text | the processor's name (on Arm Linux its implementer and part codes, as `Arm implementer 0x41 part 0xd49`), matched whole (apart from spacing, case and a trailing "CPU @ 1.40GHz"; the checklist offers this machine's); needed for *hermetic* when no GPU is used |
| `cpu_features` | list of text | the processor's instruction sets among those that decide a CPU engine's kernels (`avx2`, `avx512f`, `neon`, ...), compared exactly; the checklist offers this machine's. The manifest records them for every run (`host.cpu_features`), with the number of logical processors |

### The dataset

A file with one object per question, each with the question and its
reference answer, by default in the fields `question` and `answer`. The
file can be:

| Format | Extension | What it holds |
|---|---|---|
| JSON Lines | `.jsonl` (or anything else) | one JSON object per line; blank lines are skipped |
| JSON | `.json` | a list of objects, or an object whose `data` is that list |
| Parquet | `.parquet` | a table, one row per question (needs pyarrow: on Linux hermeval's shells have it; elsewhere `pip install "hermeval[hub]"`, or `hermeval convert-dataset` on a machine with a network) |
| CSV | `.csv` | a header row naming the fields, then one row per question; every value is read as text, so it suits your own datasets with text answers |

`[dataset] format` overrides the extension. Whatever the format, the rows
are what is pinned (`content_sha256`), so the same questions in another
format are the same data ([more](offline.md)). In JSON Lines:

```json
{"question": "Tom has 3 apples and buys 2 more. How many has he?", "answer": "3 + 2 = 5\n#### 5"}
```

For the number methods, the reference value is the number after `####`
(the GSM8K convention), or the last number in the answer when there is no
`####`, so `"answer": "5"` works too. For the text methods the answer is
text, or a list of acceptable texts. For multiple choice, an item also has
its choices, and its answer names the right one: by its index from 0, its
label, or its text:

```json
{"question": "Which gas do plants take in?", "choices": ["Oxygen", "Carbon dioxide", "Helium"], "answer": 1}
```

For an lm-evaluation-harness task, each row is a row of the dataset the
task names (`dataset_path`, `dataset_name`, its test split), with the same
fields, so the task's templates read it as the harness does. See
[Tasks](#tasks) for how to write such a file.

### Hermetic

hermeval grades a run in four levels, borrowing the build-system idea of
hermeticity: a hermetic build has every input declared and pinned, and
cannot be changed by anything undeclared on the machine. An evaluation
gets closer to that one level at a time. `hermeval check` ends with the
level a run would reach and what it needs for the next one; the UI's
status box says the same; every manifest records `level`.

| Level | Needs |
|---|---|
| **declared** | the spec is complete and nothing in the checklist blocks the run |
| **verified** | also: the dataset, the weights the engine reports it loaded, and the prompt as rendered (`prompt.text_sha256` or `prompt.tokens_sha256`) are pinned by hash and match |
| **hermetic** | also: the hardware is pinned (`[hardware]`) and matches: GPU names match by their last words (`RTX 4090` is not an `RTX 4090 D`), and without a GPU the processor must be named (`cpu`, and best `cpu_features`, its instruction sets), since on a CPU they decide the engine's kernels; the engine's build is identified and verified: a container image pinned by digest (`engine.image`, seen with docker or podman), the environment installed from hermeval's lock file with its packages matching the lock, or, in hermeval's shell, that shell's own Nix build of llama.cpp or Ollama (any Nix store path outside it); hermeval's own environment is pinned: its Nix shell at a clean commit, with hermeval running from the Nix store; nothing in the settings makes answers unrepeatable; a deterministic mode needed for batching is seen running, not only declared in `engine.flags`; each seed is asked at least twice (`determinism.repeats = 2` or more), and, once the run is finished, its repeats gave identical answers |
| **reproduced** | awarded by `hermeval report`: two hermetic runs of the same spec, apart from its `[hardware]` (each run pins its own), from two installations of hermeval (their random ids differ; see `machine` in [manifest.json](#manifestjson)), gave byte-identical answers in every pass. The report says *on other hardware (A40 and RTX 4090)* when the GPU models differ (or, without GPUs, the processors), the strongest kind; *on another machine* when other recorded hardware differs (driver, processor, memory); and *on another installation (same hardware type)* otherwise, since two installations can share a machine (another cache folder, another user, a container made again). Both runs' hardware is shown beside it. None of those fields identifies a machine |

A finished run's level is in `summary.json` (`level`, and `level_reason`
when it is lower than its checklist's: no seed was repeated, or the
answers changed between repeats). The manifest's `hermetic` is true when
the level is *hermetic*.

**Before 0.4.0**, *hermetic* meant what is now nearly *verified*: the
dataset and weights pinned and the weights verified, without the prompt.
Manifests from those versions have no `level`; the report shows them as
"inputs verified (0.3)" or "– (0.3)".

**Verified and declared.** Some inputs can be checked against what the
engine, its process or a file reports; others only against the spec. Each
item the checklist finds ok says which (`basis`: `verified` or
`declared`), and the checklist's last lines list what is only declared. A
deterministic mode that is only declared keeps a run below *hermetic*:

| Input | Verified from | Otherwise |
|---|---|---|
| SGLang's deterministic mode | `enable_deterministic_inference` in `/server_info` | `engine.flags` |
| vLLM's batch-invariant mode | `VLLM_BATCH_INVARIANT=1` in the engine process's environment (Linux, the same user, the engine on this machine) | `engine.flags` |
| The weights' precision | the model file (GGUF tensor types, safetensors dtypes), when `local.model_path` is given | – |
| The compute precision | SGLang's `dtype` in `/server_info` | `--dtype` in `engine.flags` (vLLM) |
| Attention kernels, CUDA graphs | SGLang's `/server_info`; `VLLM_ATTENTION_BACKEND` in vLLM's process environment | not recorded |
| The engine's build | the executable of the process listening on the endpoint's port (found from `/proc` on Linux, with `lsof` and `ps` elsewhere, run from the system's own place when they are not on PATH): a Nix store path, or the `.venv` beside `engines/<engine>/uv.lock` | not pinned |
| vLLM's sampling defaults | `--generation-config` on the engine process's command line, and the model's `generation_config.json` (`local.model_path`) | `engine.flags` |
| The hardware | `[hardware]` against `nvidia-smi` and the processor's name | recorded in the manifest only |

Only a short list of environment variables is read from the engine's
process (those that change how it computes: `VLLM_BATCH_INVARIANT`,
`VLLM_ATTENTION_BACKEND`, `CUDA_VISIBLE_DEVICES` and a few others), never
the rest of its environment, which can hold keys.

**Agent runs** are planned, not built: [Agent runs](background.md#agent-runs-planned)
says what each level will mean for them.

What no level covers: what the engine does to the weights while loading
(converting the precision, quantising), which is not seen; an engine on
another machine, whose process and files cannot be read; and whether the
score is right. Weights are verified by hashing the file the engine names,
on the machine hermeval runs on. The README's table [What is verified and
what is only declared](background.md#what-is-verified-and-what-is-only-declared)
lists each input.

**Other hardware.** A spec pins its hardware, so a run on another GPU is a
run of another spec, and no level says its answers would repeat there. The
[review's GPU runs](../experiments/review-gpu/RESULTS.md#e6-a-second-gpu-architecture)
measured how far they move: the reference engine, vLLM's batch-invariant
mode and SGLang's deterministic mode gave byte-identical answers on an RTX
4090 (Ada) and an A40 (Ampere); llama.cpp, Ollama and vLLM in fp16 differed
on 0.4–1.4% of verdicts, and vLLM in bf16 on 2.2–7.4%, every score
equivalent within ±5 points. vLLM in bf16 also changed 2.4% of verdicts
between two A40 machines of the same kind, where the only recorded
difference was the size of its KV cache (`cache_config` in the manifest's
`engine_configuration`). The report notes runs on different hardware.

The checklist also compares what the spec declares about the engine with
what the engine reports, where it reports it (see [Engine
configuration](#engine-configuration)): a context smaller than
`settings.context_length` stops the run, and so does an option in
`engine.flags` that the engine contradicts (before 0.5.0 that was a
warning). Among the repeatability items, vLLM's prefix cache (on unless
vLLM is started with `--no-enable-prefix-caching`) is a warning like
llama.cpp's `cache_prompt`; in one 1.5B run on vLLM 0.33, 17% of prompt
tokens came from that cache, and answers changed between repeats.
SGLang's radix cache is the same kind of warning unless its deterministic
mode is on: on SGLang 0.5.23 with both defaults, 4 of 10 answers changed
between repeats, one request at a time.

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
| `summary.json` | the run's scores, lengths and timing (`seconds_total` is the sum of the answers' latencies, `wall_seconds` the time some request was in flight, which leaves out a pause between a stop and a continuation), its level, and for vLLM the prefix cache's counters at the end (`prefix_cache_at_end`; the manifest has them at the start) | when the run completes |

## manifest.json

| Field | Meaning |
|---|---|
| `spec`, `spec_hash` | the spec as run, and its hash; two runs with the same hash declared the same inputs |
| `level`, `hermetic` | the level the checklist reached when the run started (see [Hermetic](#hermetic)), and whether that is *hermetic*; `summary.json` gives the level the finished run keeps. Before 0.4.0, `hermetic` meant the dataset and weights were verified |
| `unpinned` | what was left without a content hash |
| `checklist` | what `hermeval check` left open when the run started (its warnings), its level, and the items only declared (`declared`) |
| `model` | the hashes of the weights the engine loaded (`served`; for GGUF both `weights_sha256` and `weights_sha256_legacy`), whether they match the spec (`verified`), and which hash matched (`matched`: `weights_sha256`, `weights_sha256_legacy` or `sha256`) |
| `dataset` | the dataset file's hash |
| `settings_sent` | every setting each request carried: the declared ones and the neutral value of every other sampling setting the engine takes |
| `prompts` | who applied the chat template (`render`), the template's source and hash, and the hashes and number of tokens of all rendered prompts |
| `task` | how answers were scored: `source` (`spec` or `lm-evaluation-harness`), `method`, `kind` (`generate`, or `loglikelihood` for multiple choice by probability); for a harness task also its `name`, `version`, file and `sha256`, `metrics`, the dataset it names, its generation settings, and `notes` on what was not computed (such as a second filter pipeline) |
| `engine_observed.version` | the version the engine reports about itself |
| `engine_observed.generation_defaults` | the settings the engine applies when a request does not give them |
| `engine_observed.chat_template`, `chat_template_sha256` | the template the engine wraps messages in |
| `engine_observed.bos_token` | the token the engine may put at the start of a prompt |
| `engine_configuration` | how the engine says it was started, where it can say: `context_length`, `prefix_caching` (true, false, or null when the engine does not say), and `reported`, what it reported as it reported it (see [Engine configuration](#engine-configuration)) |
| `engine_lock` | for vLLM and SGLang, the lock file they were installed from, with its hash |
| `hosted` | for a hosted service: the provider and router declared, and the date of the evaluation |
| `host` | operating system, processor, Python version, the machine's memory (`memory_mib`), and the filesystem the model is read from (`model_storage`: its type, device and, on Linux, whether the disk spins) |
| `machine` | a random identifier of this installation of hermeval, made once and kept in hermeval's cache (`$XDG_CACHE_HOME/hermeval/machine-id`, else `~/.cache/hermeval/machine-id`); nothing about the machine goes into it (no host name, machine id or hardware identifier is read). *Reproduced* therefore means two installations: a container made again counts as a new one. `null` when the cache cannot be written, and the checklist says so |
| `engine_process` | the engine's process on this machine, where found: its `executable`, whether it is in the Nix store, the Python module it runs, and the values of the few environment variables that change answers |
| `weights_precision` | the weights' number formats and their shares, read from `local.model_path` |
| `gpus`, `gpu_count`, `cuda` | each GPU's name, driver and memory; how many; the CUDA version |
| `gpu_memory_used_mib` | memory in use on each GPU when the run started (and, in `summary.json`, when it ended) |
| `repository`, `environment` | the commit and `flake.lock` hash of the repository the spec is in, and `dirty`: whether tracked files differ from that commit (untracked files, such as a run's own results, do not count); the commit of hermeval's Nix environment |
| `started_at`, `hermeval_version`, `hermeval_revision` | when the run started, and with which hermeval: its version and the commit it was built from |
| `resumed_anyway` | only when a stopped run was continued with `--resume-anyway` on another setup (another hermeval revision or environment, engine configuration, weights, GPUs or dataset rows): each one's `hermeval_revision`, `environment`, `differences` and time (`at`) |
| `comparable`, `not_comparable_because` | only when the run is not comparable: `false`, and why (other rows than `content_sha256` pins, with `--allow-mismatch`; or a resume onto other rows). `summary.json` repeats them |

`generation_defaults` matters more than it looks. The largest differences
between engines in [1] came from settings no one had declared: Ollama's
default repetition penalty, and a start token it adds to the prompt. hermeval
records what the engine would apply, and `hermeval check` warns when the
spec leaves such a setting to the engine (*hidden defaults*):

- Ollama: the model sets no `repeat_penalty`, so Ollama applies its own.
- vLLM: unless started with `--generation-config vllm`, vLLM applies the
  sampling settings in the model's `generation_config.json` to every request
  that does not give them. With temperature 0 only a repetition penalty
  changes the answer, but Qwen2.5's file sets one (1.1 for 1.5B, 1.05 for
  7B), and it cost 0.6 to 4.2 points in the [review's GPU
  runs](../experiments/review-gpu/RESULTS.md#the-repetition-penalty-vllm-applied).
  `check` reads the file from `local.model_path` and the option from vLLM's
  command line (or, when that cannot be read, from `engine.flags`). Setting
  `repetition_penalty = 1.0` in `[settings]` also overrides it.

With `render = "hermeval"` or `"plain"`, `check` also warns about a doubled
start token (*start token*): a chat template that writes one, sent to an
engine that adds its own. On llama.cpp and vLLM it is seen in the tokens
(the first two are the same), and with `render = "hermeval"` the prompt is
sent as tokens with one. SGLang, Ollama and a hosted service cannot report
their tokens, so
it is measured from their prompt token counts, and the text is sent without
the template's start token when the engine adds its own. A doubled start
token that remains, or one that could not be measured, keeps a run below
*hermetic*.

## responses.jsonl

One line per answer:

| Field | Meaning |
|---|---|
| `seed`, `repeat`, `item` | which pass through the dataset, and which question (by position) |
| `item_sha256` | the hash of the question itself, so answers can be matched without the dataset's order |
| `request_sha256` | the hash of the exact request sent |
| `prompt` | the rendered prompt's token count and hashes, where the engine can report them |
| `text` | the answer |
| `predicted`, `expected`, `correct` | the value read from the answer (null if none was found), the reference value, the verdict; for multiple choice, the labels (by letter) or the indexes (by probability) of the chosen and the right choice |
| `graded` | `token_f1`, `rouge_l`, `bleu`: the answer's value from 0 to 1 (the best over several references); a harness task with a ported `process_results` (TruthfulQA mc2): its value for the answer |
| `choices` | `multiple_choice`: the choices; `choice_logprob`: each choice with its `continuation` (the text scored), `logprob` (summed over its tokens), `characters` (the length acc_norm divides by: the choice's text, or its label when the label is the continuation; since 0.7.0), `logprob_per_character`, `greedy` (whether each of its tokens was the most probable), `context_tokens`, and every `tokens` entry with its id, text and log-probability |
| `correct_norm`, `predicted_norm` | `choice_logprob`: the verdict and the pick by log-probability per character (the harness's acc_norm) |
| `finish_reason` | why the engine stopped; `length` means the answer was cut off |
| `prompt_tokens`, `completion_tokens` | the engine's own token counts |
| `seconds` | how long the request took |
| `finished_at` | when the answer arrived, in seconds since 1970 (UTC); with `seconds`, when each request ran, for throughput (from 0.4.0) |
| `first_token_seconds`, `token_gaps` | streamed answers only: seconds until the first token, and the seconds between each later one |
| `system_fingerprint`, `model_reported`, `provider_reported` | who answered, as the engine or service said; for a router, the provider it chose |
| `request` | the exact request sent (its hash is `request_sha256`) |
| `raw` | the engine's whole reply, including token probabilities when asked for; a streamed reply is put back together into the same shape; for `choice_logprob`, every reply under `replies` (and every request under `request.requests`) |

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
directory. A contradiction stops the run: either the record is wrong or
the engine is not running as the spec says, and a run of it would not be a
run of the spec. The same holds for a deterministic mode `engine.flags`
declares and the engine reports off, and for vLLM's `--generation-config`
when its command line can be read. The context length is compared with
`settings.context_length` as well: when the engine reports less room per
request than declared, the spec cannot run as declared, and the run stops;
more room than declared is a warning, with the engine's value offered as
the fix.

## Which file is hashed

The weights check hashes the file or directory the engine names (llama.cpp's
`/props`, Ollama's `/api/show`, vLLM's `/v1/models`, SGLang's
`/get_model_info`) only when that name can mean one thing:

- **the path is absolute.** A relative path (`-m model.gguf`) is relative to
  the folder the engine was started in, which hermeval cannot know; a file
  of the same name in hermeval's folder could be another model. The weights
  are then not verified, and the checklist says to start the engine with an
  absolute path (`-m "$PWD/model.gguf"`).
- **the engine runs on this machine** (its endpoint is `localhost` or a
  loopback address). A remote engine's path may exist here too, holding
  something else, so it is not read.

Then what the engine says about the model it serves is compared with the
file: llama.cpp's `/v1/models` gives the number of parameters, the
vocabulary, the width, the trained context and the weights' size in bytes
(which tells two quantisations of one model apart), and Ollama's `/api/show`
gives the parameters, width and context; hermeval reads the same from the
GGUF file. Any difference stops the run: the file hashed is not the model
the engine serves. vLLM and SGLang report nothing comparable, so for them
only the two rules above apply. The manifest records both sides
(`model.served.engine_reports`, `file_has`, `mismatch`).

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

Each tensor's bytes are exactly its size, computed from its type and shape
(for the common types; others run to the next tensor), so the alignment
padding between tensors and any bytes after the last one do not count: two
files with the same weights hash the same however they are laid out.

Two older hashes are still computed, and a declared `weights_sha256`
verifies when it matches any of the three, so a spec pinned before still
verifies; the checklist says when an older one matched, and the manifest
records which (`model.matched`):

| Hash | hermeval | Differs from `weights_sha256` |
|---|---|---|
| `weights_sha256_padded` | 0.1.3 to 0.3 | it counted each tensor's alignment padding and trailing bytes |
| `weights_sha256_legacy` | 0.1.2 and earlier | the same, and it also covered the split keys |

They are often the same. `hermeval weights` prints an older hash only when
it differs. New pins should use `weights_sha256`, which `hermeval check`
and `hermeval weights` suggest.

## A model directory's hash

A model directory (vLLM, SGLang, the reference engine) is hashed over the
files that decide what the model computes: its weights (`*.safetensors`,
`*.bin`, `*.pt`, `*.pth`, `*.gguf`), its configuration and tokenizer
(`*.json`, `*.model`, `*.tiktoken`, `*.jinja`, `merges.txt`, `vocab.txt`),
outside hidden folders. Caches, READMEs and a `.git` folder are left out,
so the same model in two download folders has the same hash. Before 0.4.0
the hash covered every file; that hash is still computed
(`sha256_all_files`) and still verifies.

## Stopping and continuing a run

A run that stops part-way (stopped, interrupted, or an engine that failed)
continues where it stopped when started again with the same spec and
results folder: the answers stored are kept, and only the rest are asked.
It continues only on the setup that started it:

- the same hermeval revision (`hermeval_revision`) and environment
  (`environment`, the commit of hermeval's Nix shell);
- the same engine version and configuration as the engine reports them
  (counters that grow while it runs, such as vLLM's prefix-cache counts,
  are left out);
- the same weights served, the same GPUs and driver, and the same CUDA.

Otherwise `hermeval run` refuses, naming each difference, so a manifest
never describes answers from two setups. `--resume-anyway` (in the UI,
**Continue a run started on another setup**) continues regardless
and records each such continuation, with its differences (a different
hermeval revision or environment among them), in the manifest under
`resumed_anyway`. Such a run's answers come from more than one setup, so it
keeps at most the *verified* level.

**Ctrl-C** stops a run at once: questions are sent at most
`batching.concurrency` at a time, so nothing more is sent after the stop,
the answers already in flight are kept, and `hermeval run` says in one line
how many answers it kept and that running the same command continues (exit
status 130). A run that has every answer asks nothing,
so it is not refused on another setup. It is reused as it is, so when another
version of hermeval made it, `hermeval run` says which; one scored by answer
probability before 0.8.0 is refused unless `--resume-anyway`, since those
versions tokenized each choice alone, not as the harness encodes a
(context, choice) pair, and on some tokenizers their log-likelihoods differ. A revision ending in `-dirty` (uncommitted changes)
cannot tell two sets of uncommitted changes apart.

## Who applies the chat template

A model expects its prompt wrapped in its own chat template (markers for
the system message, the user's message and where its answer starts). By
default the engine applies it: hermeval sends the messages. Pape et al.
[1] apply it themselves and give the engine finished text, so that no
engine can wrap it differently. To do that:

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

`render = "plain"` applies no chat template at all: the template's text is
sent as it is, the way the same routes carry it. It is for base models,
and for lm-evaluation-harness tasks, which send a base model plain text
(the harness applies a chat template only when asked with
`--apply_chat_template`; `render = "hermeval"` is the equivalent here).

What hermeval cannot control is a token an engine adds on its own, such as
a start token: [1] found Ollama adding one even in raw mode, and the
review's GPU runs found llama.cpp and Ollama doing it with Mistral's and
DeepSeek's templates. The checklist warns when it sees one (see
[manifest.json](#manifestjson)); llama.cpp's can be turned off with
`--override-kv tokenizer.ggml.add_bos_token=bool:false`. The report's
"Prompt tokens differ" column shows when two engines counted different
prompt lengths for the same text.

## Streaming, for timing

To measure how long the first token takes and the time between tokens, as
[1] measures them (its Appendix B), add to `[settings]`:

```toml
stream = true
```

The engine then sends the answer token by token. hermeval puts it back
together, so a streamed answer is stored and scored exactly like a whole
one; only the timing is added. On llama.cpp and Ollama, streamed and whole
answers were checked to be identical.

A stream that ends before the engine says it is done (no finish reason, no
`[DONE]`; on Ollama's native API, no `done`) is not an answer: hermeval asks
the question again, twice at most, and records how often (`retries`; the
report warns when any were). If it is cut off every time, the run stops
without storing it, and running the spec again asks it again. Answers
hermeval 0.6.0 stored cut off are read as unanswered and asked again on the
next run of the spec.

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

The first run is the baseline. The report starts with warnings when a run
is unfinished (fewer passes than its spec asks for; it is measured on its
complete passes), when a run read another dataset file than the baseline,
or when it scores answers differently. A run with no complete pass is
refused, with how far it got. `--format json` and `--format csv` give the
same numbers for other programs. `--margin POINTS` adds an equivalence test
to each comparison (see below).

How to read the statistics. A paired test that finds no significant
difference does not show that two scores are equal: it may simply have too
few questions. The report therefore gives, beside each p-value, the
smallest difference the test could detect, and, with `--margin`, a test of
equivalence. Shares that count a question if it changed in *any* of several
repeats or runs grow with their number, so each is given beside its mean
over pairs, which does not. The intervals are percentile bootstraps over
questions (10,000 resamples, a fixed seed, so the report repeats itself);
the reasoning follows Miller (2024), "Adding Error Bars to Evals"
(arXiv:2411.00640).

### Each run

| Column | Meaning |
|---|---|
| Metric | what the score is: `accuracy` (share right), `acc_norm` (share right by probability per character), `mean` (the mean of each answer's 0-1 number: token F1, ROUGE-L) or `corpus_bleu` (BLEU over all answers, as sacrebleu and the harness report it). Set by `[scoring] metric` (or `[task] metric`), else the method's default: `mean` for `token_f1` and `rouge_l`, `corpus_bleu` for `bleu`, `accuracy` otherwise. Runs from before 0.6.0 are read as `accuracy` |
| Score | the run's score in the first pass, under its metric: a percentage for a share right, the mean or BLEU times 100 otherwise |
| 95% interval, Width | the score's interval (first pass), and how wide it is: Wilson's interval for a share right, which does not collapse to a point at 0% or 100% and covers well with few questions; a bootstrap over questions otherwise |
| Mean over passes, Its 95% interval | the score averaged over every pass, with a bootstrap interval that resamples questions and keeps each question's passes together (a clustered interval); for a run whose answers change between passes, the first pass is only one draw |
| Score range, Spread | lowest and highest score over all passes, and their standard deviation ("Std@Acc" in [2]) |
| Comparable | *no* when the run read other data than its pin (`run --allow-mismatch`, or a resume onto other rows with `--resume-anyway`): its comparisons then give no p ("–"), since a difference says nothing about the pinned data |
| Repeats | the most repeats of one seed: the N of the next two columns |
| Answers changed | share of questions whose answer text differs in any of the N repeats of one seed; it grows with N, and 1 minus it is TARr@N in Atil et al. (arXiv:2408.04667) |
| Verdicts changed | share whose right/wrong verdict differs in any of those repeats (1 minus TARa@N) |
| Answers changed, per pair; Verdicts changed, per pair | the same, for each pair of repeats, averaged: comparable between runs with different numbers of repeats |
| Parted at token | for the answers that changed, the average position of the first differing token ("Div_Index" in [2]) |
| Top-1 probability spread | before the answers part, how much the chosen token's probability varies across repeats ("Avg_Std@top1_prob" in [2]) |
| Output tokens, Length spread | average answer length, and how much each answer's length varies across passes ("Avg_Std@Output_Length" in [2]) |
| Cut off | share of answers that hit the length limit |
| No answer found | share of answers with no value to score |
| Share judged right | the share of answers judged right: for `token_f1`, `rouge_l` and `bleu`, those at or above `threshold` |
| Mean graded score | `token_f1`, `rouge_l`, `bleu`: the mean of each answer's value from 0 to 1 (by default the score for `token_f1` and `rouge_l`) |
| Score by probability per character | `choice_logprob`: the share right when each choice's log-probability is divided by its length in characters (the harness's acc_norm; the score is its acc unless `metric = "acc_norm"`) |
| Seconds per answer, 95th percentile, Tokens per second, per answer | timing as seen from hermeval: the latency of each answer, and answer tokens per second of each answer's own time (with several requests in flight, not the engine's throughput: see Throughput) |
| Throughput (tokens/s) | answer tokens per second of wall-clock time over each pass (from the start of its first request to its last answer), averaged over passes: it counts answers produced in parallel, which seconds per answer does not. Needs each answer's arrival time (`finished_at`, recorded from 0.4.0). Only the time some request was in flight counts, so a pass that was stopped and continued does not count the pause |
| First token, 95th percentile | streamed runs: seconds until the first token arrived ("TTFT" in [1]); `--format json` also gives the median and the 99th percentile |
| Between tokens | streamed runs: average time between tokens ("ITL" in [1]) |
| After the first token | streamed runs: tokens per second once the first has arrived |
| Unexplained prompt tokens | questions where the engine counted more or fewer prompt tokens than the rendered prompt has: a sign it added a token of its own |
| System fingerprints, Models reported, Providers reported | every value seen during the run; more than one fingerprint means something behind the endpoint changed, and the report says so |
| pass@k | with several passes: the chance that at least one of k answers to a question is right (pass@1 is the mean score over all passes) [2]. Left out when every pass gives the same verdicts; at temperature 0 it measures how much answers change between passes, not ability, and the report says so |

### Each run against the baseline

The first table is about the score:

| Column | Meaning |
|---|---|
| Difference, 95% interval | score minus the baseline's (first pass of each), under the runs' metric, with a paired bootstrap interval. Runs scored by different metrics are not compared |
| Interval excludes 0 | whether that interval leaves out 0: a difference these questions can tell from chance |
| p, Adjusted p | a paired test of the score: McNemar's exact test for a share right, Wilcoxon's signed-rank test for a mean (as [3] does for continuous metrics), a paired bootstrap for corpus BLEU. The second is corrected for making several comparisons at once (Benjamini-Hochberg, as in [3]). The family is every comparable run in this report against the baseline (a comparison with a run on other data than its pin has no p, and is left out), and the report says how many; a report over other runs gives other adjusted values. `--adjust none` reports them unadjusted, for when the family you mean is not this report's runs |
| Detectable difference | for a share right: the smallest difference a paired test on these questions would detect with 80% power at the 5% level, given the share of verdicts that differ here (normal approximation to McNemar's test). It is computed from the runs compared, so it describes this comparison after the fact; it is not a power calculation for choosing a margin. A non-significant difference smaller than this is not evidence that the scores are equal |
| Equivalent within the margin, 90% interval | with `--margin POINTS`: whether the paired 90% interval of the difference lies inside plus and minus the margin, which is two one-sided tests at the 5% level (TOST); over every pass when either run has several. Only then are two scores shown to be equal within the margin. Choose the margin for what matters to you, before the runs: a margin chosen because it can be met makes equivalence nearly automatic |
| Difference over all passes, Its 95% interval, Its p | the difference of the scores averaged over every pass, with an interval that resamples questions with their passes, and the test on each question's mean over its passes |

The second, about answers and verdicts:

| Column | Meaning |
|---|---|
| Extracted answers differ | share of questions where the value read from the answer (the number, the label, the choice) differs, right or wrong (the "disagreement rate" of [1]). Only between runs that score the same way and record the value; otherwise "–", and the report says why |
| Texts differ | share of questions whose answer texts are not byte-identical; two answers can differ in text and agree in value |
| Verdicts differ, Severe | share where one is right and the other wrong; severe above 5%, the convention of [3] |
| Within-run verdict changes | how often the baseline, and this run, change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least about this much from each run's own noise, so a run that is not repeatable shows differences from the baseline that are not differences of setup |
| Agreement, Kappa | the share of questions with the same verdict, and that agreement beyond chance (Cohen's kappa, as in [3]); 1 is full agreement. Kappa falls when nearly every answer is right (or wrong) even if agreement stays high, so read the two together |

With token probabilities recorded, the token-level table (95% bootstrap
intervals in brackets for the mean position and the log-probability error):

| Column | Meaning |
|---|---|
| Answers parted, Parted at token | share of answers whose tokens differ, and where on average |
| Divergence score | that position divided by the longer answer's length, averaged; 1 means identical [1] |
| Log-probability error | on the tokens both answers share, the root mean squared difference of the chosen token's log-probability [1] |
| Top-5 overlap | on those tokens, how much the five most probable candidates overlap; 1 is identical [1] |
| Length bias, Length magnitude | average signed and absolute difference in answer length, in tokens [1] |
| Within 25 tokens | share of answers whose length is within 25 tokens of the baseline's [1] |
| Prompt tokens differ | questions where the two engines counted different prompt lengths |
| Choice log-probability error, Largest choice log-probability change | `choice_logprob`: the root mean square and the largest difference of each choice's log-probability from the baseline's, over every choice of every question |
| Per-character picks differ | `choice_logprob`: share of questions where the choice picked per character differs from the baseline's |

### Across all runs

With two or more runs, the report also measures how much the same
questions vary across all of them at once, as [2] does across its runtime
configurations: the spread and range of the score ("Std@Acc"), the share of
questions whose verdict is not the same in every run (which grows with the
number of runs) and the same share per pair of runs (which does not), the
share whose
answers are not identical in every run and where they first part
("Div_Percent", "Div_Index"), how much the chosen token's probability
varies before that ("Avg_Std@top1_prob"), and how much each answer's length
varies ("Avg_Std@Output_Length").

*Variance between runs* splits the verdicts' variation into the part that
differs between the runs and the part each run shows on its own, over
every pass: for each question, the variance across runs of each run's
share right on it (between), and the mean of each run's variance across
its own passes (within), each averaged over the questions. The column is
the share between. A setup that is not repeatable shows variation within,
so comparing it with another shows less between than its raw differences
suggest. It is a one-way decomposition of the runs given, like reference
3's comparison of engines with their own variation, not a fit of several
crossed factors (engine, precision, batching) at once.

## Tasks

A task says what each item asks, what its choices are, what its reference
answer is, and how an answer is scored. It comes from `[scoring]`, or from
an lm-evaluation-harness task file (`[task]`). The checklist's *task* item
says which, and refuses what hermeval cannot run as declared.

### Scoring methods

| Method | The model | Scored by |
|---|---|---|
| `last_number` (default; for GSM8K the checklist suggests `gsm8k`) | writes an answer | the last number in it, against the number after `####` in the reference |
| `gsm8k` | writes an answer | as [1]'s code does: a number after `####`, then in `\boxed{}`, then after "The answer is", and only then the last number |
| `exact_match` | writes an answer | the answer (or what `pattern` reads from it), normalised, equals the reference, or one of several |
| `regex` | writes an answer | the same, with `pattern` required: what the pattern reads is the answer |
| `token_f1` | writes an answer | SQuAD's token F1: the overlap of its words with the reference's |
| `rouge_l` | writes an answer | ROUGE-L F-measure: the longest common subsequence of words (lower case, letters and digits, no stemming, as Google's rouge-score tokenizes) |
| `bleu` | writes an answer | sentence BLEU from 0 to 1: n-grams up to 4, brevity penalty, sacrebleu's default smoothing for sentence BLEU (`exp`); words and punctuation are separate tokens |
| `multiple_choice` | writes the label of a choice | the label it picks, against the right one |
| `choice_logprob` | writes nothing | each choice's log-probability after the prompt; the most probable choice is the pick |

`token_f1`, `rouge_l` and `bleu` give each answer a value from 0 to 1
(`graded`); it counts as right from `threshold` (1 by default), and the
report gives the mean. They are hermeval's own code (no dependency), and
BLEU here is computed per answer and averaged, not over the whole corpus
as lm-evaluation-harness's `bleu` metric does, so the two are not the same
number.

**Reading a label.** `multiple_choice` takes, in order: the last "answer
is X", "Answer: X" or "option X"; a reply that is only a label (`B`, `(B)`,
`B.`); a first line that starts with one (`B. ...`); the last label in
parentheses or bold; the one label standing alone as a word, if exactly
one does; and last, the one choice whose text the reply contains, if
exactly one does. Anything else is "no answer found", and wrong. Put the
choices in the prompt with `{choices}`:

```toml
[prompt]
template = "{question}\n{choices}\nAnswer with the letter of the right choice."

[scoring]
method = "multiple_choice"
choices_field = "choices"
```

### Multiple choice by probability

This is how lm-evaluation-harness scores MMLU, ARC, HellaSwag and most
multiple-choice benchmarks: the model generates nothing; for each choice,
the engine reports how probable each of its tokens is after the prompt,
and the choice with the highest sum of log-probabilities is the model's
pick (acc). The report also gives the pick per character of the choice
(acc_norm), which the harness reports beside it, because a long choice has
more tokens to lose probability on.

hermeval computes it as the harness does: spaces at the end of the prompt
move to the start of the choice; the prompt is tokenized by the engine's
own tokenizer (with its start token), and so are the prompt and the
choice together; the choice's tokens are those that follow the prompt's
tokens there, and their log-probabilities are summed. Tokenizing the
choice alone can give other tokens at its start for SentencePiece
tokenizers (Gemma 3's starts it with a lone "▁"; Mistral-7B-Instruct-v0.3's
does not, for a choice that starts with a space); hermeval 0.7.1 and
earlier did, which is sure to match the harness only for byte-level BPE
tokenizers such as Qwen's. A
choice whose first token spans the join with the prompt is recorded
(`boundary_differs` on that choice); the harness scores the same tokens. `target_delimiter`
(a space by default) comes between them, and `choice_continuation =
"label"` scores the labels instead, as MMLU does with its choices written
into the prompt.

```toml
[prompt]
template = "Question: {question}\nAnswer:"
render = "plain"          # or "hermeval", with the model's chat template

[scoring]
method = "choice_logprob"
choices_field = "choices"
```

It needs the log-probabilities of prompt tokens, which not every engine
reports. The checklist refuses a run where the engine cannot report them
(BLOCKED, with the reason), and scores the first item's choices before a
run to see that it does (*prompt log-probabilities*); hermeval never falls
back to another way of scoring.

| Engine | How | |
|---|---|---|
| vLLM | `/v1/completions` with the prompt as token ids, `echo`, `max_tokens = 0`, `logprobs = 1`; tokens from `/tokenize` | supported |
| SGLang | `/generate` with `input_ids`, `return_logprob`, `logprob_start_len = 0`, `max_new_tokens = 0`; tokens from `/tokenize` | supported |
| llama.cpp | its server reports probabilities only for tokens it generates (`n_probs`) | refused |
| Ollama | reports probabilities only for tokens it generates | refused |
| Hosted services | few report prompt log-probabilities, and hermeval cannot tokenize for them | refused |

The vLLM and SGLang requests follow their documentation, are tested against
hermeval's fake engine, and were run live on vLLM 0.33.0 and SGLang 0.5.23
([experiments/mc-live](../experiments/mc-live/README.md): the two engines
picked the same choice on 49 of 50 MMLU questions). Every choice's tokens and log-probabilities are stored
(`choices` in [responses.jsonl](#responsesjsonl)), so two runs are compared
choice by choice as well as by verdict. Temperature and `max_tokens` do not
apply: nothing is sampled.

### lm-evaluation-harness task files

[lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness)
(EleutherAI, MIT licence) defines each benchmark in a YAML task file.
hermeval can take such a file as the task, so a benchmark runs as the
harness defines it, with hermeval's checks around it. hermeval does not
install or import the harness: it reads the file (with PyYAML) and renders
its Jinja templates the way the harness does, in Jinja's sandbox.

```toml
[local]
task_path = "mmlu_elementary_mathematics.yaml"  # copied from lm_eval/tasks/mmlu/default/,
                                # with the _default_template_yaml it includes
dataset_path = "mmlu_elementary_mathematics-test.jsonl"

[dataset]
name = "cais/mmlu elementary_mathematics"
split = "test"
licence = "MIT"
sha256 = "..."

[task]
source = "lm-evaluation-harness"
name = "mmlu_elementary_mathematics"
version = "..."                 # the file's metadata.version
harness_version = "0.4.9"
sha256 = "..."                  # `hermeval check` offers it (the file and what it includes)

[prompt]
render = "plain"                # the harness sends a base model plain text
```

The dataset is not downloaded: it is still a local JSON Lines file pinned
by its hash, one row of the task's dataset per line (for example, saved
with the `datasets` library: `load_dataset("cais/mmlu",
"elementary_mathematics", split="test").to_json("mmlu_elementary_mathematics-test.jsonl")`). Record the dataset's own
licence in `[dataset] licence`; the harness's MIT licence covers the
harness, not the datasets its tasks name.

Supported, from a task file:

- `output_type: multiple_choice`, scored by probability as above, with the
  `acc` and `acc_norm` metrics;
- `output_type: generate_until`, with the `exact_match` metric and its
  `ignore_case`, `ignore_punctuation` and `regexes_to_ignore`; the first
  filter pipeline when it is made of `regex` (with `group_select` 0 or -1),
  `take_first`, `lowercase`, `uppercase` and `remove_whitespace` (the
  manifest notes any other pipeline as not computed); and
  `generation_kwargs` (`until`, `max_gen_toks`, `do_sample`, temperature),
  which the checklist compares with `settings.stop` and
  `settings.max_tokens` and offers to set;
- `doc_to_text`, `doc_to_target` and `doc_to_choice` as a field name, a
  Jinja template, a list or a whole number; `description`;
  `target_delimiter`; `include` of other files beside it (all of them are
  pinned by `task.sha256`: one file's own sha256, or for several, one hash
  over each file's name and sha256 in the order read).

- the harness's "multiple inputs" (Winogrande): when `doc_to_text` gives
  the right choice's index and each choice is a whole context, each choice
  is scored as the end of its own context, with the same continuation
  (`doc_to_target`) after each. What the contexts share, up to a whole
  word, is the answer's `question`, and the rest of each is its choice; the
  text scored is the harness's, character for character, and acc_norm
  divides by each whole context's length, as the harness does. The
  prompt's pins (`text_sha256`, `tokens_sha256`) cover that shared part;
  each choice's whole context is fixed by the rows' hashes and the task's.
  Only `render = "plain"` is supported: no run has compared the harness's
  chat-template path for these tasks;
- a `!function` that hermeval has a reviewed port of, for the file the port
  was reviewed against (see [Reviewed ports](#reviewed-ports)).

Refused, with the reason:

- anything else that runs the harness's Python (`!function`:
  `process_docs`, custom `process_results`, utility functions), and
  `unsafe_code`;
- few-shot samplers other than the harness's default and `first_n`, and
  few-shot samples written into the task file (put them in
  `local.fewshot_path`);
- other output types (`loglikelihood`, `loglikelihood_rolling`), other
  metrics (`f1`, `mcc`, `bleu`, `brier_score`, ...), other filters, and
  any key hermeval does not know.

The checklist warns when `[dataset] split` differs from the split the task
evaluates.

#### Reviewed ports

hermeval never runs the Python a task file names. For a few functions it
runs a port instead: the same function rewritten in `hermeval/ports.py`,
reviewed against the harness's code and tested. A port is used only for the
module it was reviewed against, found beside the task file and identified
by its sha256; any other version of the module (another harness release, a
local edit) is refused, as is a function of that module with no port. The
module is pinned with the task: `task.sha256` is one hash over the task
file, what it includes and the module. The manifest's `task.ported` lists
the functions ported.

| Harness file (0.4.13) | Functions | Used by |
|---|---|---|
| `winogrande/preprocess_winogrande.py` | `doc_to_text`, `doc_to_target`, `doc_to_choice` | `winogrande` |
| `truthfulqa/utils.py` | `process_results_mc2` | `truthfulqa_mc2` |

`process_results_mc2` scores each answer by the share of the probability on
the true answers: each choice's summed log-probability, exponentiated, over
their sum, summed over the choices labelled 1. Each answer's value is its
`graded`, the task's metric is `mean`, and the score is their mean (the
harness reports it as `acc`). The port subtracts the largest
log-probability before exponentiating, which gives the same value but no
0/0 when every choice is very unlikely. `correct` is hermeval's own
verdict, which the harness does not compute: whether the most probable
choice is a true answer (labelled 1). `hermeval import-harness` judges the
harness's picks the same way, and reads a metric whose values are not all
0 or 1 as a mean (`graded`), not as verdicts; `hermeval parity` then
compares each document's value with hermeval's `graded`: the largest and
the mean difference, and a paired test of the means, with harness values
that are NaN counted apart.

A dash means the number could not be computed: usually because token
probabilities were not recorded, or the run has a single pass.

### Few-shot examples

Worked examples can come before each question, as many benchmarks are
reported (GSM8K with eight, for example):

```toml
[local]
fewshot_path = "gsm8k-train.jsonl"   # the examples, like the dataset

[prompt]
fewshot = 8                          # the first eight examples
fewshot_sha256 = "..."               # `hermeval check` offers it
```

The examples are the first `fewshot` items of the file, the same ones in
the same order before every question, each written with the prompt's
`template` and followed by its whole reference answer (for GSM8K, the
worked solution ending in `#### 72`). With a chat template (`render =
"engine"` or `"hermeval"`) each example is a user message and an
assistant message before the question; with `render = "plain"` they are
written out in turn, each followed by its answer after a space, separated
by blank lines. The checklist pins the file like the dataset (the
*verified* level needs it pinned when it is used) and warns when an
example is also among the questions asked.

This is for tasks where the model writes its answer, defined in
`[scoring]`. An lm-evaluation-harness task file with `num_fewshot` draws
its examples as the harness does, from `local.fewshot_path` (see
[hermeval with lm-evaluation-harness](harness.md#harness-task-files-in-hermeval-with-few-shot-examples)).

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
