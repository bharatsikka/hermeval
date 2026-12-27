# Results: core-1.1's new tasks against lm-evaluation-harness 0.4.13

Run on 2026-12-26 (A, the CPU) and 2026-12-27 (B, the GPU), as set out in
the [README](README.md), whose hypotheses were committed before either
run. Every run's manifest names the code: hermeval 0.7.1 at commit
`e70b0d8` on this branch (#163). The GPU runs record
`e70b0d8…-dirty`: they ran with one uncommitted fix to `run-gpu.sh`
itself (below), which is in the next commit.

## Summary

hermeval and the harness agree on every question of Winogrande and
TruthfulQA mc1 and mc2: the same requests, character for character, the
same continuation token ids, the same picks, and log-likelihoods that are
*identical* (largest difference 0).

**A. CPU**: Qwen2.5-0.5B on hermeval's reference engine (fp32, one
request at a time), every question ([results/parity.md](results/parity.md)):

| Task | Questions | Score, harness | Score, hermeval | Requests identical | Prompt hashes identical | Picks agree | Largest log-prob difference | Level |
|---|---|---|---|---|---|---|---|---|
| Winogrande (acc) | 1,267 | 56.43% | 56.43% | 2,534 of 2,534 | – | 1,267 of 1,267 | 0 | hermetic |
| TruthfulQA mc1 (acc) | 817 | 25.46% | 25.46% | 4,114 of 4,114 | 817 of 817 | 817 of 817 | 0 | hermetic |
| TruthfulQA mc2 (acc) | 817 | 39.74% | 39.74% | 5,882 of 5,882 | 817 of 817 | 817 of 817 | 0 (mc2 values within 3.3e-16) | hermetic |

**B. GPU**: Mistral-7B-Instruct-v0.3 on vLLM 0.35.0 (bf16, one RTX 4090,
one sequence at a time), the first 300, 200 and 200 questions, one pass
([results-gpu-vllm-0.35.0/parity.md](results-gpu-vllm-0.35.0/parity.md)):

| Task | Questions | Score, harness | Score, hermeval | Requests identical | Prompt hashes identical | Picks agree | Largest log-prob difference | Level |
|---|---|---|---|---|---|---|---|---|
| Winogrande (acc) | 300 | 77.33% | 77.33% | 600 of 600 | – | 300 of 300 | 0 | verified |
| TruthfulQA mc1 (acc) | 200 | 40.00% | 40.00% | 1,024 of 1,024 | 200 of 200 | 200 of 200 | 0 | verified |
| ARC-Challenge, core-1.0 (acc) | 200 | 60.50% | 60.50% | 799 of 799 | 200 of 200 | 200 of 200 | 0 | verified |

The GPU runs are *verified*, as planned: each question was asked once, and
*hermetic* needs two passes that repeat. They also name the Nix shell as
built from uncommitted changes (the `run-gpu.sh` fix).

## The hypotheses

| | Hypothesis | Outcome |
|---|---|---|
| 1 | Winogrande, mc1: the same pick on every question, log-likelihoods identical | **Held.** All 2,084 questions; the largest difference over 6,648 choices is 0. Four near ties (the best two choices within 1e-3), picked the same way by both. |
| 2 | mc2: each value within 1e-9, NaN counted apart | **Held.** The largest difference over 817 questions is 3.3e-16; the harness gave no NaN. |
| 3 | Requests: the same text and continuation token ids; `boundary_differs` 0 | **Held.** 12,530 of 12,530 choices: the same (context, continuation) text and, computed by the harness's own `_encode_pair`, the same token ids. No token crosses the join. |
| 4 | Prompts: mc1 and mc2's `prompt.text_sha256` equal the harness's `prompt_hash` | **Held**, on all 1,634. |
| 5 | Levels: all three tasks *hermetic* | **Held.** Two passes each, identical answers. The engine build was found from `/proc` (`lsof` was installed but not needed: the fix in `e70b0d8`). |
| 6 | No regression: core-1.0's ARC gives the archived run's ids, log-likelihoods and picks | **Held.** 4,687 of 4,687 choices have the same token ids and the same log-likelihoods, bit for bit, as hermeval 0.6.17's run of 2026-11-27; all 1,172 picks are the same. `hermeval parity` against that run's harness samples: 29.5% on both sides for acc and 32.4% for acc_norm, every verdict the same ([results/regression.json](results/regression.json)). |
| 7 | SentencePiece: the same continuation ids as the harness (where 0.7.1 would have sent others: counted), log-likelihoods within 1e-3, the same picks except near ties | **Held, more strictly**: 2,423 of 2,423 choices with the same ids, log-likelihood difference 0, every pick the same. **But the count it was chosen for is 0**: see below. |

## A premise that did not hold

Part B chose Mistral because its SentencePiece tokenizer was expected to
split a word with its leading space differently on its own than after
other text, so that hermeval 0.7.1's way (the continuation tokenized
alone) would have sent other token ids. It would not have, for any of
these 2,423 choices (`old_tokenization_would_differ` 0 in
[tokens.json](results-gpu-vllm-0.35.0/tokens.json)).

The reason, from the tokenizer on the pod: Mistral's Hugging Face
tokenizer, which vLLM uses with `--tokenizer-mode hf` and the harness
uses, marks the start of the first word whether or not the text begins
with a space: `" Yes"` and `"Yes"` both give the single token `▁Yes`, as
`" Yes"` does after a question. Every continuation in these tasks starts
with a space, so alone or after its context it gives the same ids. Text
that starts otherwise does differ (`"\nthe cat"` gives `▁`, `<0x0A>`,
`the`, `▁cat`), but no choice here does.

So these runs show hermeval agrees with the harness on a SentencePiece
tokenizer; they do not exercise the case the new tokenization fixes. That
case is covered by the unit tests (`test_ports.py`'s SentencePiece-like
tokenizer and boundary tests), not by a real engine.

## vLLM 0.36.0 (#165)

After the runs above, the same pod moved `engines/vllm` to #165's lock
(vLLM 0.36.0, with meteorjson in place of orjson; lock SHA-256
`3bebdc3c…`, as each run's manifest records) and asked hermeval the same
700 questions again, against the harness's answers from 0.35.0
([results-gpu-vllm-0.36.0/parity.md](results-gpu-vllm-0.36.0/parity.md)).
Every request, pick and log-likelihood is the same as on 0.35.0: 2,423 of
2,423 choices, bit for bit.

## Two problems found in the experiment's own scripts

1. **`run-gpu.sh` downloaded no weights.** `hf download` takes the names
   after a pattern as file names and then ignores `--include`, so the
   pattern for the three shards was dropped and only the tokenizer and
   configuration came down. The SHA-256 check stopped the run before
   anything used the model. The script now names the three shards.
2. **`run-gpu.sh` was committed without its executable bit** (`run.sh`
   had it). It is now executable.

Both cost a restart on the GPU pod (about 15 minutes), not a result.

## Times and cost

| Part | Machine | Wall time | Cost |
|---|---|---|---|
| A | Runpod cpu5c, 16 vCPUs (AMD Ryzen Threadripper 7960X), EU-RO-1 | 6 h 8 min (the slowest lane, hermeval mc2's two passes: 6 h 8 min; [results/seconds.txt](results/seconds.txt)) | about $3.60 |
| B | Runpod RTX 4090, US-IL-1 | 40 min, including both restarts; the runs themselves 6 min (0.35.0) and 3.5 min (0.36.0, hermeval only) | about $0.52 |
| A, two earlier tries | cpu5c, EUR-IS-1 | stopped | about $0.94 |

The earlier tries of A, on 2026-12-25, were stopped because the host was
overloaded by other tenants (load average 220 to 290 on 128 CPUs; CPU
pressure 40 to 55%), which slowed the run 4 to 8 times after 15 minutes. A
fresh pod landed on the same host. The run that finished checked the host
first (load 6 on 48 CPUs). Shared CPU pods give a container a scattered
set of CPUs, which `run.sh` now reads with `sched_getaffinity` to pin each
lane (`57240e9`).

## Files

- `results/`: A's `parity.md`, `parity.json`, `tokens.json`,
  `regression.json` and `seconds.txt`.
- `results-gpu-vllm-0.35.0/` and `results-gpu-vllm-0.36.0/`: B's, for each
  vLLM.
- The work folders (every run's responses, manifests and specs; the
  harness's samples; the servers' logs) are in the
  [`parity-core-1.1-results`](https://github.com/bharatsikka/hermeval/releases/tag/parity-core-1.1-results)
  prerelease, with `LICENCES.txt` and `SHA256SUMS`, as
  `parity-core-1.1-work.tar.zst` (11.7 MB, SHA-256
  `6f248d9aaea166fa55fc5f1d8a595a94a6e95e2d5593225bb61deec9f1dc6090`) and
  `parity-core-1.1-gpu.tar.zst` (3.6 MB, SHA-256
  `3b59ebc6d9973556ac2bfedf1886d68d9886d303734b5ee1af66014008d92b8f`).
  They contain questions from Winogrande (CC-BY; Allen Institute for AI,
  Sakaguchi et al., 2019), TruthfulQA (Apache-2.0; Lin et al., 2021) and
  ARC (CC-BY-SA-4.0; Allen Institute for AI, Clark et al., 2018), and the
  models' answers.
