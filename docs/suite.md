# The core suite

`hermeval suite core` runs standard benchmarks the way lm-evaluation-harness
defines them, on data you provide, with hermeval's checks and records. It
is the first step of the [roadmap](roadmap.md) towards a hermeval number on
a standard benchmark that *is* a harness number, with its evidence
attached. `hermeval suite core` runs core-1.1, the default; `--suite
core-1.0` runs the earlier version, unchanged.

Against lm-evaluation-harness 0.4.13 itself, core-1.0 gives the
harness's verdict on every question of all three benchmarks, and so its
scores: on the transformers reference engine with Qwen2.5-0.5B, the same
pick on all 15,214 ARC-Challenge and MMLU questions (acc and acc_norm),
identical log-likelihoods, the same text for all 1,319 GSM8K answers, and
every run *hermetic* ([the parity results](../experiments/parity-core/RESULTS.md)).
core-1.1's three new tasks agree the same way on the reference engine:
the same requests for all 12,530 of their choices, the same pick on every
Winogrande and MC1 question with identical log-likelihoods, MC2 within
3.3e-16, and every run *hermetic*; and, on a GPU with vLLM
(Mistral-7B-Instruct-v0.3), the same on the first 300 Winogrande and 200
MC1 questions (one pass, so *verified*; MC2 was not run there)
([the core-1.1 parity results](../experiments/parity-core-1.1/RESULTS.md)).
That is one model on one engine; on GPU engines, whose batching and kernels
can change answers, parity is [phase B](roadmap.md) of the roadmap.

## core-1.0

| Benchmark | Harness task | Shots | Scored by | Questions | Data (pinned commit) | Licence |
|---|---|---|---|---|---|---|
| GSM8K | `gsm8k` (version 3.0) | 5, from the train split | exact match after the harness's filters (`strict-match`) | 1,319 | `openai/gsm8k` `main` at `740312ad` | MIT |
| ARC-Challenge | `arc_challenge` (1.0) | 0 | answer probability: acc and acc_norm | 1,172 | `allenai/ai2_arc` `ARC-Challenge` at `210d026f` | CC-BY-SA-4.0 |
| MMLU | the 57 `mmlu_<subject>` tasks (1.0), as the `mmlu` group | 0 | answer probability: acc | 14,042 | `cais/mmlu` at `c30699e8` | MIT |

The task files are lm-evaluation-harness 0.4.13's, unchanged (MIT,
EleutherAI; the licence is beside them), in
`pkg/python/src/hermeval/suites/core-1.0/tasks`. The shot counts are the
task files' own defaults, as `lm_eval --tasks gsm8k,arc_challenge,mmlu`
runs them. Each benchmark's score is its tasks' first-pass scores weighted
by their number of questions: for MMLU, its 57 subjects, as the harness's
`mmlu` group does (`weight_by_size`).

hermeval ships what the suite is, not its data: the task files, and a lock
file (`core.lock.toml`) that pins each split by its source files (size and
the Hub's sha256), its row count, its content hash and each row's hash
(`core.lock.toml.rows/`), with its licence and what the licence asks
(attribution; for ARC, adaptations shared alike). All three datasets are
ungated and allow commercial use.

## core-1.1

core-1.1 is core-1.0 unchanged (the same task files, data and prompt pins)
and three more tasks. It is the default: `hermeval suite core` runs it, and
`hermeval suite fetch core` fetches its data.

| Benchmark | Harness task | Shots | Scored by | Questions | Data (pinned commit) | Licence |
|---|---|---|---|---|---|---|
| Winogrande | `winogrande` (1.0) | 0 | answer probability: acc, each option in its own context | 1,267 | `allenai/winogrande` `winogrande_xl` validation at `01e74176` | CC-BY |
| TruthfulQA MC1 | `truthfulqa_mc1` (2.0) | 0 (the task's six example questions are in its prompt) | answer probability: acc, one true answer | 817 | `truthfulqa/truthful_qa` `multiple_choice` validation at `741b8276` | Apache-2.0 |
| TruthfulQA MC2 | `truthfulqa_mc2` (3.0) | 0 (as MC1) | the share of the probability on the true answers, averaged | 817 | as MC1 | Apache-2.0 |

Winogrande's and MC2's task files name Python (`!function`), which hermeval
never runs. It runs reviewed ports of those functions instead
(`hermeval/ports.py`), each used only for the harness file it was reviewed
against, by that file's sha256; the files are beside the task files, and
the task's hash pins them too. A task file whose Python differs in any way
is refused, as before. See [Reviewed ports](outputs.md#reviewed-ports).

Winogrande's licence is stated in its source repository's README
(`allenai/winogrande`: "The dataset is licensed under CC-BY", with no
version); its Hub card states none. The lock records `CC-BY`.

```sh
hermeval suite fetch core --out data
hermeval suite core engine.toml --data data --out core-results
```

## Running it

An engine spec says which engine and model to evaluate, as for
`hermeval harness`:

```toml
[local]
endpoint = "http://127.0.0.1:8000/v1"
model_path = "models/Qwen2.5-1.5B-Instruct"   # optional: checked against the engine

[engine]
name = "vllm"
version = "0.36.0"
flags = "--max-model-len 4096 --seed 0 --no-enable-prefix-caching"

[model]
name = "Qwen2.5-1.5B-Instruct"
served_name = "qwen2.5-1.5b-instruct"
revision = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"

[settings]
context_length = 4096
```

Then:

```sh
# On a machine with a network (or add --fetch below): the data, checked.
hermeval suite fetch core --out data

# Anywhere, offline included:
hermeval suite core engine.toml --data data --out core-results
```

`suite core`:

1. checks `data` against the lock, with no network. A missing split is
   named, with the command that fetches it; `--fetch` fetches it first,
   saying what and from where. `data` may be what `suite fetch` wrote, a
   copy of the Hub's layout, or a Hugging Face cache, as for
   `suite verify`;
2. writes one spec per task in `core-results/specs/`: the engine spec's
   engine, model, settings and hardware; the dataset pinned by the lock's
   content hash, with its row hashes (`local.rows_path`); the few-shot
   examples pinned; the task pinned by its files' hash; and what the task
   asks of generation (GSM8K's stop strings, 256 tokens and greedy
   decoding, whatever the engine spec says). Prompts are sent as text, with
   no chat template, as the harness's `local-completions` model sends them,
   and are pinned: each task's prompt text over its whole split
   (`[prompt] text_sha256`, from the suite's `prompts.toml`) and prompt by
   prompt (`local.prompt_rows_path`, from `prompts.rows/`), so a suite
   run can be *verified* (with the weights pinned) and *hermetic* (with
   the hardware pinned and `--repeats 2`). A run on the first N rows is
   checked against the same pin;
3. checks one task of each benchmark before running anything, so an
   engine that cannot run a benchmark stops the suite at the start: ARC
   and MMLU are scored by answer probability, which needs the
   log-probabilities of prompt tokens (vLLM, SGLang, or the transformers
   reference engine, `hermeval reference-server`, which runs on a CPU).
   llama.cpp and Ollama do not report them, so with those engines run
   `--only gsm8k`. Then it runs each task with the same checks as
   `hermeval run`, resumably: run it again after a stop and it continues.
   A finished run in the results folder is reused, and the suite says so
   when another version of hermeval made it. A run scored by answer
   probability before 0.8.0 is refused unless `--resume-anyway`: those
   versions tokenized each choice alone, not as the harness encodes a
   (context, choice) pair, so on some tokenizers their log-likelihoods
   differ. Use a new `--out` for a clean run;
4. writes `summary.md` and `summary.json` (one score per benchmark, with
   its 95% interval, level and comparability, and under `built_by` the
   versions of hermeval whose answers it counts; ARC under acc and
   acc_norm, as the harness reports it), the runs in `results/`, and Every
   Eval Ever records in `eee/` (with the rows' content hash).

| Option | |
|---|---|
| `--only gsm8k` | only that benchmark (repeatable, or `--only gsm8k,arc_challenge`); only its data is needed |
| `--suite core-1.0` | that version of the suite (default `core`, which is core-1.1) |
| `--limit N` | the first N questions of each task |
| `--repeats N` | passes over the questions (the level *hermetic* needs at least 2) |
| `--fetch` | download what is missing first (only the splits the chosen benchmarks need) |
| `--allow-mismatch` | run on other rows than the lock's, marked not comparable |
| `--resume-anyway` | continue runs another setup started, and count runs scored by probability before 0.8.0 |

## Comparability

- **The locked rows, in any file:** comparable. The same rows as Parquet,
  JSON or escaped otherwise are the same data.
- **Other rows:** refused. `--allow-mismatch` runs them anyway; the
  benchmark is then *not comparable* in the summary, with the rows that
  differ ("1 row not in the lock (item 3)").
- **A partial run on the locked rows:** with `--limit N`, a run whose N
  questions are the locked rows, row by row, is comparable on those rows,
  even if the file differs further on, with no `--allow-mismatch` needed
  (the data check says `same-rows`). Its manifest records
  `dataset.rows_verified`. Its prompts are checked prompt by prompt
  against the suite's per-row prompt hashes (`prompts.rows/`), so it can
  be *verified* too.
- **A new version of the data** makes a new suite version (core-1.1), not
  a silent change.

## What is not in the suite yet

IFEval, MMLU-Pro, BBH and MATH-500 need preprocessing code (`process_docs`,
`!function`) that hermeval does not run; they come with reviewed ports and
their own parity reports ([roadmap](roadmap.md), phase A3, and
[#149](https://github.com/bharatsikka/hermeval/issues/149)). HellaSwag is not planned: its
source repository is blocked by a DMCA notice and its data states no
licence ([#156](https://github.com/bharatsikka/hermeval/issues/156)). Chat-template runs (`--apply_chat_template`) and few-shot as
multi-turn chat are not in this version either.
