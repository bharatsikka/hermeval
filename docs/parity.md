# Parity with lm-evaluation-harness

hermeval scores multiple choice by probability "as lm-evaluation-harness
does" and reads the harness's task files. This page is how to check that
claim on a task you care about: run the same task, model and engine
through both tools, then compare them question by question with
`hermeval parity`.

It needs an engine that reports the probabilities of prompt tokens: vLLM
or SGLang on a GPU, or the transformers reference engine (on a CPU for
small models); the comparison itself runs anywhere. Three results are
recorded:

- core-1.0 of the core suite, every question of GSM8K, ARC-Challenge and
  MMLU, on the reference engine: the same verdict on every one, identical
  log-likelihoods and GSM8K texts ([the parity results](../experiments/parity-core/RESULTS.md),
  with the scripts that reproduce them);
- core-1.1's new tasks, every question of Winogrande and TruthfulQA MC1 and
  MC2, on the reference engine: the same requests and picks, identical
  log-likelihoods, and MC2's values within 3.3e-16; and on vLLM on a GPU
  (Mistral-7B-Instruct-v0.3), the same on the first 300 Winogrande and 200
  MC1 questions ([the core-1.1 parity results](../experiments/parity-core-1.1/RESULTS.md));
- 378 MMLU elementary mathematics questions against the same vLLM server:
  the same choice on every one
  ([the review's GPU results, E9](../experiments/review-gpu/RESULTS.md)).

## What is compared

`hermeval parity RUN SAMPLES` matches each document in the harness's
samples file to hermeval's answer to the same item, by the item's hash:
hermeval records `item_sha256`, the SHA-256 of each dataset row as
canonical JSON, and the harness records each row whole (`doc`), so the two
match when they are the same rows of the same dataset, in any order. It
then reports, on the matched questions:

| Line | Meaning |
|---|---|
| matched | how many questions were matched, and how many on each side were not |
| score | each tool's share right |
| difference | hermeval's score minus the harness's, with a paired 95% interval and McNemar's test |
| verdicts agree | the share of questions both call right or both wrong, and Cohen's kappa |
| choices agree | multiple choice by probability: the share where both picked the same choice (the harness's pick is the choice with the highest log-likelihood in its `resps`; for `acc_norm`, the highest per character of the choice, as the harness picks) |

The verdict on the harness's side is its metric: `acc`, `exact_match` or
`acc_norm`, whichever the samples have first, or the one named with
`--metric`. A value of 0.5 or more counts as right. hermeval's side is
the same metric: its `acc_norm` verdict and pick for `acc_norm` (a run
scored by answer probability records both).

## The procedure

1. **The same engine, started once.** Start vLLM (or SGLang) as for a
   hermeval run, with the settings the run needs to repeat itself
   (`--no-enable-prefix-caching`, one request at a time). Both tools then
   ask the same server.

2. **The same dataset rows.** (The example is MMLU's elementary
   mathematics questions, MIT-licensed, the harness's
   `mmlu_elementary_mathematics` task.) Save the task's split as JSON Lines with the
   `datasets` library, exactly as the harness loads it, and give that file
   to hermeval as `local.dataset_path`:

   ```python
   from datasets import load_dataset
   load_dataset("cais/mmlu", "elementary_mathematics", split="test").to_json("mmlu_elementary_mathematics-test.jsonl")
   ```

3. **hermeval**, with the harness's task file as the task (see
   [lm-evaluation-harness task files](outputs.md#lm-evaluation-harness-task-files)):

   ```sh
   hermeval check mmlu_elementary_mathematics.toml
   hermeval run mmlu_elementary_mathematics.toml --out results
   ```

4. **The harness**, against the same server, logging every sample. For a
   multiple-choice task, its OpenAI-compatible completions model scores
   choices by their log-probabilities. The exact options depend on the
   harness version: check `lm_eval --help` and its documentation for the
   version you have. For example:

   ```sh
   lm_eval --model local-completions \
     --model_args model=<served name>,base_url=http://127.0.0.1:8000/v1/completions,tokenizer=<model directory> \
     --tasks mmlu_elementary_mathematics --num_fewshot 0 --batch_size 1 \
     --log_samples --output_path harness-out
   ```

   Record the harness version and the command with the comparison.

5. **Compare**:

   ```sh
   hermeval parity results/mmlu-elementary-mathematics-<hash> harness-out/<model>/samples_mmlu_elementary_mathematics_<time>.jsonl
   ```

## Reading it

With the same engine, server, rows and prompt, the two should agree on
nearly every question; a difference beyond a question or two is a finding
about one of the tools. Common causes:

- **The prompt.** The harness's text, target delimiter and few-shot
  examples must be the same as hermeval's. With few-shot examples, give
  hermeval the harness's few-shot split as `local.fewshot_path`, in its
  order, and the same `num_fewshot` and seed (the harness's
  `--fewshot_random_seed`, 1234 by default).
- **The chat template.** Without `--apply_chat_template` the harness sends
  plain text, which is hermeval's `render = "plain"`.
- **Tokenization at the boundary.** Both tools tokenize the context, and
  the context and the continuation together, and score the tokens that
  follow the context's; a different tokenizer path (the harness's own
  tokenizer against the engine's `/tokenize`) can still split a word
  differently at the join. hermeval 0.7.1 and earlier tokenized the
  continuation alone, which differs for some SentencePiece tokenizers
  (Gemma 3's).
- **Order and batching.** Requests the harness sends in parallel are
  batched by the engine; with batching, answers can change (see the GPU
  results). Use one request at a time on both sides.

For generated answers (exact match), `exact_match` on the harness side and
hermeval's verdict use each tool's own answer extraction; differences in
how the answer is read show as verdicts that differ on identical text.
