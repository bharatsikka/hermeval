# Multiple choice against live engines

A small test of multiple choice by answer probability (`scoring.method =
"choice_logprob"`, see [Tasks](../../docs/outputs.md#tasks)) against real
vLLM and SGLang servers, which until now was tested only against hermeval's
fake engine. Qwen2.5-1.5B-Instruct in bf16, as in the GPU runs
([06](../feasibility/specs/gpu/06-vllm-bf16.toml),
[09](../feasibility/specs/gpu/09-sglang-bf16.toml)), on 50 MMLU test
questions.

## The data

`fetch-dataset.sh` writes `data/mmlu-50.jsonl`: the first ten test
questions of five subjects (elementary mathematics, high-school geography,
college biology, world religions, marketing) from the original CSV files in
the `data.tar` of [cais/mmlu](https://huggingface.co/datasets/cais/mmlu)
(MIT licence, per its dataset card) at revision `c30699e8`. The archive
(166 MB) is checked against its SHA-256 before use; the output's SHA-256 is
in the specs (`7e425bd3...`). It needs curl, tar and python3 only.

## The specs

| Spec | Engine | How it scores |
|---|---|---|
| `specs/mc-vllm-logprob.toml` | vLLM 0.33.0, port 8000 | each choice's letter by its log-probability after the prompt (acc and acc_norm), as lm-evaluation-harness scores MMLU |
| `specs/mc-sglang-logprob.toml` | SGLang 0.5.23, port 30000 | the same |
| `specs/mc-vllm-letter.toml` | vLLM 0.33.0, port 8000 | the model writes the letter of its answer |

The two log-probability specs send the same text with no chat template
(`render = "plain"`), so they differ only in the engine. Each runs the
questions twice (`repeats = 2`).

```sh
sh experiments/mc-live/fetch-dataset.sh
hermeval check experiments/mc-live/specs/mc-vllm-logprob.toml
hermeval run experiments/mc-live/specs/mc-vllm-logprob.toml --out experiments/mc-live/results
hermeval report experiments/mc-live/results/mc-vllm-logprob-*/ experiments/mc-live/results/mc-sglang-logprob-*/
```

## What it checks, and the expected outcome

- **Both engines report prompt log-probabilities.** The checklist's
  *prompt log-probabilities* item is ok on both (it scores the first
  question's choices before the run). If an engine version does not
  report them in the shape hermeval reads, it is BLOCKED there, with the
  engine's reply in the message: that is a finding to fix in hermeval, not
  a reason to change the spec.
- **Scores are comparable across vLLM and SGLang.** Same weights, same
  text, same tokens: the two scores (acc and acc_norm) should be equal or
  within a question or two, and each choice's log-probability close
  (the report's *Choice log-probability error* small, well under 0.1).
- **Repeats agree.** Within each engine, the two passes should pick the
  same choices (*Verdicts changed* 0%).
- **The letter-writing run reads every answer.** In `mc-vllm-letter`,
  *No answer found* should be at or near 0%: the model is told to answer
  with a letter. Its score need not equal the log-probability score; the
  two methods measure different things.

The vLLM specs keep spec 06's flags, so the checklist's repeatability
warning about vLLM's prefix cache is expected: the four choices of a
question share their prompt, which the cache may reuse. If repeats or the
two engines disagree, that is the first thing to rule out (start vLLM with
`--no-enable-prefix-caching` and add it to `engine.flags`).

The results are not committed with this kit; they come back from the GPU
session.
