# hermeval with lm-evaluation-harness

lm-evaluation-harness has the catalogue: hundreds of tasks, groups,
few-shot samplers, and numbers comparable to papers and leaderboards.
hermeval has the checks: what the engine loaded, how it was started, its
hidden defaults, its build, and statistics that compare runs question by
question. They work together. This page is how.

| You want to | Use |
|---|---|
| Run the harness, with hermeval checking the engine first and recording what it found | `hermeval harness ENGINE.toml -- lm_eval ...` |
| Compare harness runs, or a harness run with a hermeval run, question by question | `hermeval import-harness SAMPLES` then `hermeval report` |
| Run a harness task file inside hermeval, few-shot included | `[task]` in a spec ([Tasks](outputs.md#tasks)) |
| One score for a group of tasks (MMLU's 57 subjects) | `hermeval group RUN...` |
| A Hugging Face dataset as a pinned file | `hermeval fetch-dataset REPO --revision COMMIT` |
| Check that hermeval and the harness agree | `hermeval parity` ([Parity](parity.md)) |
| Share a result in a common format | `hermeval export-eee RUN` |

## Checking the engine before the harness runs

The harness talks to a server with `--model local-completions` (or
`local-chat-completions`) and cannot see what the server loaded. Write an
engine spec, only what describes the engine:

```toml
[local]
endpoint = "http://127.0.0.1:8000/v1"

[engine]
name = "vllm"
version = "0.33.0"
flags = "--generation-config vllm --dtype bfloat16"

[model]
name = "Qwen/Qwen2.5-1.5B-Instruct"
sha256 = "..."              # `hermeval weights DIRECTORY`

[hardware]
gpu = "RTX 4090"
gpu_count = 1
```

then put `hermeval harness ENGINE.toml --` before the harness's command:

```sh
hermeval harness engine.toml -- lm_eval --model local-completions \
  --model_args base_url=http://127.0.0.1:8000/v1/completions,model=Qwen/Qwen2.5-1.5B-Instruct \
  --tasks gsm8k --output_path out --log_samples
```

hermeval runs the engine's part of its checklist (the weights the engine
reports it loaded against `[model]`, its version and start-up options
against `[engine]`, the sampling defaults it would apply to requests that
leave them out, its build, the hardware and hermeval's environment) and
does not start the harness if an item blocks (`--anyway` starts it
regardless). After the harness finishes, `out/hermeval-manifest.json`
holds the checklist, what the engine reported, the machine, the command,
its exit status, and the hash of every file the harness wrote.

The sampling defaults matter most here. The harness sends only what its
task asks for (temperature, the token limit, stop sequences), so an engine
applies its own defaults for the rest: vLLM, for one, applies the
repetition penalty in a model's `generation_config.json` unless it is
started with `--generation-config vllm`, which cost Qwen2.5 up to 4.2
points in hermeval's GPU runs. The engine checklist warns about it.

## Comparing harness runs question by question

```sh
hermeval import-harness out/<model>/samples_gsm8k_<date>.jsonl --results out/<model>/results_<date>.json
hermeval report results/harness-gsm8k-<hash> results/harness-gsm8k-<other>
```

`import-harness` writes the samples file as a hermeval run directory:
each document becomes an item in `doc_id` order, matched to any other run
on the same rows by the document's hash; its verdict comes from the task's
metric (`acc`, `exact_match`; `acc_norm` is kept beside it; `f1` and ROUGE
become the graded score). A task with several filter pipelines (GSM8K's
strict and flexible match) writes one line per filter: `--filter` chooses
one. `hermeval report` then gives the paired tests, intervals, agreement
and answer-by-answer comparison, between harness runs or against a
hermeval run of the same rows. An imported run's level is *imported*:
hermeval did not run or check it.

## Harness task files in hermeval, with few-shot examples

A spec can take a harness task file as its task (see
[Tasks](outputs.md#tasks) for what is supported). With `num_fewshot`
(the file's, or `[task] num_fewshot`), the examples come from
`local.fewshot_path`, the harness's few-shot split as a JSONL file in its
order, and are drawn as the harness draws them: its default sampler,
`random.Random(1234)` (`[task] fewshot_seed` to change it), one draw per
question in the order of the questions, one more when the examples come
from the split being evaluated (the question itself is then dropped), or
`first_n`. Each example is written as `doc_to_text`, the target delimiter,
its target and the few-shot delimiter, after the task's description. The
checklist pins the examples file (`prompt.fewshot_sha256`).

This follows the harness's code for plain-text prompts; run
[`hermeval parity`](parity.md) on a task you rely on to confirm the two
agree. With a chat template (`render = "hermeval"` or `"engine"`) the
whole context goes in one user message, as the harness's
`--apply_chat_template` does without `--fewshot_as_multiturn`.

## Groups of tasks

```sh
hermeval group results/mmlu_abstract_algebra-* results/mmlu_anatomy-* ...
```

combines one run per task into one score, each task weighted by its
number of questions (the harness's `weight_by_size`, MMLU's default), with
a 95% interval from a bootstrap that resamples questions within each task,
and the plain mean of the task scores beside it. Run each task's spec
first (a shell loop over task files), then group the result directories.

## Hugging Face datasets at a pinned commit

```sh
hermeval fetch-dataset openai/gsm8k --revision <commit> --config main --split test --out gsm8k-test.jsonl
```

downloads the split's files from the repository at that commit (a commit,
not a branch or tag, which can move) into one JSONL file and prints the
`[dataset]` lines that pin it: its hash and its source
(`hf://openai/gsm8k@<commit>`). Splits stored as Parquet need pyarrow
(`pip install "hermeval[hub]"`). Read the dataset's licence on its card:
hermeval records it, it does not decide it.

## Every Eval Ever

```sh
hermeval export-eee results/<run> --out eee
```

writes the run in the Every Eval Ever schema (version 0.3.0) [11]: an
aggregate record (`data/<benchmark>/<developer>/<model>/<uuid>.json`) and
its per-question samples beside it. The score, its interval and method,
the engine and its version, the settings sent and the dataset's hash go
into the schema's fields; what it has no field for (the level, the spec
hash, the weights hash, the hardware) into its `additional_details`.
Validate the files with the Every Eval Ever package before submitting
them to its datastore.
