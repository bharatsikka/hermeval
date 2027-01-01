# Using hermeval

The quick start in full, the command line, the spec file and what a run writes. Back to the [README](../README.md); every key and field is in [the spec and what a run records](outputs.md).

## Features in detail

- **Declarative specs.** One TOML file describes an evaluation; its hash
  identifies the declared inputs. Write it by hand or in the browser UI,
  which can also run it (with stop and resume) and compare runs answer by
  answer.
- **Verification, not trust.** The weights file the engine reports it
  *loaded* is hashed (an order-independent hash for GGUF, so the same GGUF
  weights match across llama.cpp and Ollama), and checked with the dataset
  and prompt hashes before any question is sent.
- **Preflight checklist.** `hermeval check` reports every problem with its
  fix: an engine not running, a hash mismatch, a hidden engine default
  (Ollama's repetition penalty, vLLM's sampling defaults from the model's
  `generation_config.json`), a start token written twice, settings that
  make answers unrepeatable (including vLLM's prefix cache), and declared
  engine options that contradict what the engine reports about how it was
  started, which stop the run.
- **Prompt control.** The rendered prompt is hashed as tokens, or with
  `render = "hermeval"` the model's own chat template is applied by hermeval
  and finished text is sent, so no engine can wrap it differently.
- **Task types.** Answers scored by a number, exact match (with
  normalisation), a regular expression, token F1, ROUGE-L or BLEU; multiple
  choice where the model writes a letter; and multiple choice by answer
  probability (acc and acc_norm, as lm-evaluation-harness scores MMLU, ARC
  and HellaSwag) on vLLM, SGLang and the transformers reference engine
  (which runs on a CPU too), refused with the reason on engines
  that cannot report prompt probabilities. lm-evaluation-harness task files
  can define the task, pinned by hash, for the subset of their features
  hermeval supports. Each dataset's licence is recorded, with a warning
  when it does not allow commercial use.
- **Repeatability.** Repeats and seeds, prompt-cache and cold-start
  controls, batching as an explicit input, and the engines' deterministic
  modes.
- **Analysis.** Bootstrap confidence intervals (over every pass,
  resampling questions with their passes), paired tests (McNemar,
  Benjamini-Hochberg), the smallest difference a test could detect,
  equivalence tests within a margin, agreement and Cohen's kappa, each
  run's own noise beside its differences, pass@k, disagreement rate,
  token-level divergence, log-probability drift, length error, and the
  measures across runs of [2]; Markdown, JSON or CSV.
- **Timing.** Seconds per answer, time to first token and between tokens
  (streaming), throughput over wall-clock time.
- **Pinned environments.** A Nix flake fixes Python, llama.cpp, Ollama and
  uv; vLLM and SGLang install from hash-locked uv files. Every manifest
  records the environment's commit.
- **Engines.** llama.cpp, Ollama, vLLM, SGLang, hermeval's transformers
  reference engine and OpenAI-compatible hosted services.

## Quick start, in full

Open a hermeval shell: `nix develop github:bharatsikka/hermeval`, or
`nix develop` in a clone of the repository. Then get a small model and a
question set. Qwen2.5-0.5B-Instruct (about 490 MB, Apache-2.0) runs on a laptop's CPU, at a few tokens a
second; GSM8K's test set (1,319 school maths questions, MIT licence) is
already in the format hermeval reads:

```sh
curl -L -o model.gguf https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf
curl -L -o questions.jsonl https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl
```

Start an engine with the model, here llama.cpp:

```sh
llama-server -m "$PWD/model.gguf" --port 8080 -c 4096 -np 1 --alias my-model
```

Write the spec in the browser (it creates `run.toml`, starts with the first
20 questions, and fills in the hashes it observes), or start from the
[example below](#configuration), which is also
[examples/quickstart.toml](../examples/quickstart.toml) (`hermeval pin
run.toml` fills in its hashes):

```sh
hermeval ui
```

(or, without a shell, `nix run github:bharatsikka/hermeval#ui`; from a
clone, `nix run .#ui`).

Check it, run it, and compare runs. The example spec asks 20 questions
twice (two passes, so that hermeval can see whether every answer repeats,
which *hermetic* needs), without token probabilities; on a laptop's CPU
each answer takes under a minute, so the run takes about 10 to 20 minutes
(12.5 minutes on a 2019 Intel Mac), and less on Apple silicon or a GPU. Run
from `nix develop` with the hashes pinned, it can reach *hermetic*; with
pip it reaches *verified* ([pip or Nix?](install.md#pip-or-nix)):

```sh
hermeval check run.toml
hermeval run run.toml --out results
hermeval report results/<baseline> results/<other>
```

New to hermeval? `hermeval guide` (or the UI's **Start here** tab) explains
the steps, what *hermetic* means and how to read a comparison, in a few
minutes.

`hermeval check` prints a checklist and exits with status 1 when something
blocks the run; `hermeval run` goes through the same checklist first and
will not start until nothing is blocked. Each warning comes with the line
to add, and in the UI **Fill them in** adds the values hermeval observed
(**Apply the settings** adds the suggested settings, which change the
experiment):

```text
ok       dataset: the file matches the declared hash
ok       engine: llama.cpp answers at http://127.0.0.1:8080/v1
ok       engine version: the engine reports b9190-b64739e, as declared
ok       weights: the engine loaded the declared weights
warning  prompt: 20 prompts render to 1867 tokens; not pinned
         -> Add to [prompt]: tokens_sha256 = "9d2c621a..."
ok       repeatability: the settings ask for repeatable answers
ok       engine build: the engine runs from the Nix store (/nix/store/...)
warning  hardware: not pinned (this machine: no NVIDIA GPU; ...)
         -> Add to [hardware]: gpu_count = 0, cpu = "..."

level: declared (for verified: prompt)
```

The last line is the run's **level**, and what it needs for the next one:

| Level | Means |
|---|---|
| declared | the spec is complete and nothing blocks the run |
| verified | the dataset, the weights the engine reports it loaded, and the rendered prompt are pinned by hash and match |
| hermetic | also the hardware is pinned, the engine's build identified, hermeval's environment pinned (hermeval run from its Nix flake; see [pip or Nix?](install.md#pip-or-nix)), the settings ask for repeatable answers, a deterministic mode needed for batching is seen running, and the run's repeats (2 or more) gave identical answers |
| reproduced | `hermeval report` found the same spec, run hermetically by another installation of hermeval, with byte-identical answers; "on another machine" when the recorded hardware differs, "on another installation (same hardware type)" when it does not |

An item the checklist accepts on the spec's word, because the engine does
not report it, is marked *declared, not verified*. No level says the score
is right ([more](outputs.md#hermetic)).

## Command-line interface

| Command | Does | Options |
|---|---|---|
| `hermeval guide` | start here: the steps, what *hermetic* means and does not mean, why a run repeats its questions, and how to read a comparison | |
| `hermeval check SPEC` | checks everything the run depends on, without sending a question | `--json`, `--allow-mismatch` (as `run --allow-mismatch` would check) |
| `hermeval pin SPEC` | writes what the checklist observed into the spec (the dataset, weights and prompt hashes, the engine version, the context length the engine reports, the hardware), changing only those lines and keeping comments: the UI's **Fill them in** on the command line. Suggested settings (repeats, `cache_prompt`, the scoring method, concurrency, who applies the chat template) change the experiment and are only listed; a pin that no longer matches (a changed prompt, say) is only listed, not overwritten | `--dry-run`, `--settings` (also set the suggested settings), `--accept` (overwrite pins that no longer match, after reading what changed) |
| `hermeval run SPEC` | runs the spec after the same checks as `check`; resumes if interrupted, on the same setup (hermeval revision, environment, engine configuration, weights, GPUs); reuses a finished run, saying when another version of hermeval made it (one scored by answer probability before 0.8.0 only with `--resume-anyway`); prints the score and the results directory | `--out DIR` (default `results`), `--timeout SECONDS` per answer, `--allow-mismatch` (run on other rows than `content_sha256` pins, marked not comparable), `--resume-anyway` (continue a run another setup started, each difference recorded in its manifest; reuse a finished run scored by probability before 0.8.0) |
| `hermeval suite lock LOCK REPO` | adds a Hugging Face dataset at a commit to a lock file: its source files' sizes and hashes, its rows' content hash, its licence ([how](offline.md)) | `--revision`, `--split`, `--config`, `--name`, `--licence`, `--obligations` |
| `hermeval suite fetch LOCK` | (`core` for the core suite's lock) downloads every dataset of a lock file, checked, as JSON Lines, and copies the lock file into the folder | `--out DIR` |
| `hermeval suite verify LOCK` | checks, with no network, that a folder holds each dataset's pinned content (the folder `suite fetch` wrote, the Hub's layout, or a Hugging Face cache): `ok`, `same-content`, `mismatch` (with the rows that differ), `not-comparable`, `missing` or `unreadable` | `--data DIR`, `--allow-mismatch` |
| `hermeval suite core ENGINE` | runs the core suite (GSM8K, ARC-Challenge, MMLU, Winogrande, TruthfulQA; `--suite core-1.0` the first three) with lm-evaluation-harness's task files on data checked against the suite's lock, and gives one score per benchmark ([how](suite.md)) | `--data DIR`, `--out DIR`, `--suite`, `--only`, `--limit N`, `--repeats N`, `--fetch`, `--allow-mismatch`, `--resume-anyway` |
| `hermeval convert-dataset FILE` | writes a Parquet, JSON or CSV dataset as JSON Lines, with its content hash | `--out FILE` |
| `hermeval report RUN...` | compares result directories; the first is the baseline | `--format markdown\|json\|csv`, `--margin POINTS` (equivalence test), `--adjust bh\|none` |
| `hermeval ui [SPEC]` | edits, checks and runs a spec (default `run.toml`), and compares runs, in the browser | `--port` (default 8765), `--no-browser` |
| `hermeval weights PATH` | prints a model file's hash, and for GGUF its order-independent weights hash; for a model directory (vLLM, SGLang), the directory's hash | |
| `hermeval reference-server MODEL` | serves a model directory with Hugging Face transformers, one request at a time, as the reference engine (`engine.name = "transformers"`) | `--dtype` (default `float32`), `--device`, `--port` (default 8100), `--served-name` |
| `hermeval parity RUN SAMPLES` | compares a run with lm-evaluation-harness's `--log_samples` output for the same task, question by question ([how](parity.md)) | `--metric`, `--json` |
| `hermeval harness ENGINE -- lm_eval ...` | checks the engine an lm-evaluation-harness run will use, runs the harness if nothing blocks, and writes `hermeval-manifest.json` in its output folder ([how](harness.md)) | `--anyway` |
| `hermeval import-harness SAMPLES` | turns the harness's `--log_samples` file into a run `hermeval report` reads | `--out DIR`, `--metric`, `--filter`, `--results FILE` |
| `hermeval group RUN...` | one score for runs of a group's tasks, weighted by their size, with an interval | `--json` |
| `hermeval fetch-dataset REPO` | downloads a Hugging Face dataset split at a commit into a JSONL file and prints the lines that pin it | `--revision COMMIT`, `--split`, `--config`, `--out FILE` |
| `hermeval export-eee RUN` | writes a run in the Every Eval Ever schema | `--out DIR`, `--developer`, `--model-id` (the Hugging Face repository id) |
| `hermeval hash SPEC` | prints the spec's hash and what it leaves unpinned | |
| `hermeval --version` | prints the version | |
| `hermeval --offline COMMAND` | any network use other than the engine's is an error (also `HERMEVAL_OFFLINE=1` or `HF_HUB_OFFLINE=1`); `--offline` may come anywhere; `harness` then runs with the Hugging Face libraries offline | |

`hermeval --help` lists the commands with examples (and `hermeval` alone
shows the same, pointing new users to `hermeval guide`), and `hermeval COMMAND
--help` gives one command's options; with Nix and nothing installed,
`nix run github:bharatsikka/hermeval -- --help`. The UI is not in the default
package, to keep it small: start it with `nix run
github:bharatsikka/hermeval#ui`, which takes the same arguments as
`hermeval ui` after `--`.

The same functions are available from Python: `hermeval.run`,
`hermeval.load_spec`, `hermeval.preflight.preflight`,
`hermeval.report.analyse`.

## Configuration

A spec is a TOML file. Tables marked *required* must be present. This one
matches the quick start; copy it as `run.toml`, and `hermeval check` tells
you each hash to fill in. Empty hashes mean "not pinned yet".

```toml
[run]                          # a label; not part of the spec's hash
name = "qwen-llamacpp-q4"

[local]                        # required: paths on this machine; not part of the hash
endpoint = "http://127.0.0.1:8080/v1"
dataset_path = "questions.jsonl"
model_path = "model.gguf"      # optional: lets hermeval read the chat template

[engine]                       # required
name = "llama.cpp"             # llama.cpp, ollama, vllm, sglang or hosted
# version = "..."             # `hermeval pin` writes the version the engine reports
flags = "-c 4096 -np 1"        # how it was started

[model]                        # required
name = "my-model"              # requested under this name (served_name if it differs)
format = "gguf"
quantisation = "Q4_K_M"
weights_sha256 = ""            # from `hermeval check` or `hermeval weights model.gguf`

[dataset]                      # required: JSON Lines, one question per line
name = "gsm8k"
items = 20                     # optional: the first N; leave out for all
sha256 = ""                    # from `hermeval check`
licence = "MIT"                # the dataset's own licence, from its card

[prompt]                       # required
system = "Solve the problem step by step. End with the final number alone on the last line."
template = "{question}"
render = "engine"              # or "hermeval" (chat template applied here), or "plain"
# tokens_sha256 = ""           # optional: pins the rendered tokens

[settings]                     # required: sent with every request
temperature = 0.0
seed = 0
max_tokens = 512
cache_prompt = false           # llama.cpp: no reuse of work between requests
# logprobs = true              # token probabilities, for token-level comparison
# top_logprobs = 5             # (much slower on llama.cpp; turn on for a few questions)
stream = true                  # optional: time to first token and between tokens

[scoring]                      # optional; see "Other kinds of task" below
method = "gsm8k"               # or last_number, exact_match, regex, token_f1,
                               # rouge_l, bleu, multiple_choice, choice_logprob

[determinism]                  # optional
repeats = 2                    # twice: hermetic needs the answers to repeat
# seeds = [0, 1, 2]            # one pass per seed; at temperature 0 they add only time
cold_start = false             # Ollama: unload the model before each request

[batching]                     # optional
concurrency = 1                # requests in flight at once

[hardware]                     # optional: needed for the hermetic level
gpu_count = 0                  # or gpu = "RTX 4090" and gpu_count = 1
```

**Other kinds of task.** Multiple choice where the model writes a letter,
with the choices put into the prompt:

```toml
[prompt]
template = "{question}\n{choices}\nAnswer with the letter."

[scoring]
method = "multiple_choice"
choices_field = "choices"      # the field holding the list of choices
```

Multiple choice by probability (vLLM, SGLang, or on a CPU the
transformers reference engine), or an
lm-evaluation-harness task file as the task:

```toml
[local]
task_path = "mmlu_elementary_mathematics.yaml"  # from lm_eval/tasks/mmlu/; the dataset is still local

[prompt]
render = "plain"               # the prompt as text, without a chat template

[task]
source = "lm-evaluation-harness"
name = "mmlu_elementary_mathematics"
sha256 = ""                    # from `hermeval check`
```

[Tasks](outputs.md#tasks) describes every method and what is
supported from a harness task file.

Unknown tables and keys are refused, with the nearest known name
suggested. [The spec reference](outputs.md#the-spec) lists every key,
its type and meaning, and the [dataset format](outputs.md#the-dataset);
an annotated example is
[experiments/feasibility/specs/example.toml](../experiments/feasibility/specs/example.toml).

## Outputs

`hermeval run` writes one directory per run, named after the run and its
spec hash:

| File | Contents |
|---|---|
| `manifest.json` | the spec and its hash; the level; observed hashes; what the engine reports about itself (version, default settings, chat template, how it was started) and what its process shows; hardware, memory and storage; environment commit |
| `responses.jsonl` | one line per answer: the request, the full reply with token probabilities, the extracted value and verdict, token counts, timing, who answered |
| `summary.json` | scores, pass@k, lengths, timing, written when the run completes |

All three are plain JSON. [What a run records](outputs.md) documents
every field and every measure in the report.
