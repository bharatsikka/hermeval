# Parity of core-1.1 with lm-evaluation-harness

core-1.1 adds Winogrande and TruthfulQA (mc1, mc2) to the core suite, through
reviewed ports of the harness's Python, and changes how every multiple-choice
task tokenizes a choice (after its context, as the harness encodes a pair).
This experiment checks, on every question of the new tasks, that hermeval
measures what lm-evaluation-harness 0.4.13 measures, as
[parity-core](../parity-core/README.md) did for core-1.0, and that core-1.0's
numbers did not move. Its results decide whether `suite core` moves to
core-1.1 by default. They will be in RESULTS.md.

## What is run

**A. On a CPU** (as parity-core), every question:

| | |
|---|---|
| Model | Qwen2.5-0.5B (base), commit `060db649`, Apache-2.0, ungated; model directory sha256 `344a7f46…` |
| Engine | hermeval's reference engine (transformers, fp32, CPU, one request at a time), from `engines/transformers/uv.lock` |
| hermeval | `hermeval suite core --suite core-1.1 --only winogrande,truthfulqa_mc1,truthfulqa_mc2 --repeats 2` |
| Harness | lm-evaluation-harness 0.4.13 (`../parity-core/harness/uv.lock`), `--model local-completions` with token requests, batch size 1, every sample logged |
| Data | core-1.1's lock: Winogrande (winogrande_xl) validation, 1,267; TruthfulQA multiple_choice validation, 817 (mc1 and mc2) |
| Regression | core-1.0's ARC-Challenge (1,172), asked once with this code, against the archived parity run (`parity-core-results` prerelease) |

**B. On a GPU**, a sample, for a SentencePiece tokenizer (whose choices
the old tokenization scored differently):

| | |
|---|---|
| Model | Mistral-7B-Instruct-v0.3, revision `c170c708`, Apache-2.0, ungated; each shard and `tokenizer.model` checked against Mistral's published SHA-256 (as in [review-gpu](../review-gpu/README.md)) |
| Engine | vLLM, from `engines/vllm/uv.lock`, bf16, the Hugging Face tokenizer (`--tokenizer-mode hf`), no prefix cache, one sequence at a time, `VLLM_USE_FLASHINFER_SAMPLER=0` |
| Questions | Winogrande's first 300, TruthfulQA mc1's first 200, core-1.0's ARC-Challenge's first 200; one pass |
| Harness | as in A, against the same server, with `add_bos_token=True`: Mistral's prompts start with `<s>`, which hermeval sends and the harness's API models leave out by default |

Both tools send plain text (no chat template) and the tasks' own shot
counts (0 for Winogrande, TruthfulQA's 6-question prompt in its template).

## Hypotheses, set before the runs

On the CPU (A):

1. **Winogrande, mc1:** the same pick on every question, and the
   log-likelihoods of every choice *identical* (largest difference 0), as in
   core-1.0.
2. **mc2:** each question's value the same on both sides to within 1e-9
   (from identical log-likelihoods; the harness's NumPy and hermeval's Python
   sum in different orders), and the harness's NaN values counted apart.
3. **Requests:** every choice's (context, continuation) the same text on
   both sides, character for character (for Winogrande, each choice's own
   context), and the same continuation token ids, computed by the harness's
   own `_encode_pair`. No choice has a token across the join
   (`boundary_differs` 0: Qwen's tokenizer is byte-level BPE).
4. **Prompts:** for mc1 and mc2, hermeval's `prompt.text_sha256` equals the
   harness's `prompt_hash` on every question.
5. **Levels:** all three tasks are *hermetic*.
6. **No regression:** core-1.0's ARC asked again gives the archived run's
   token ids, log-likelihoods and picks, every one, and `hermeval parity`
   against the archived harness samples agrees on every verdict.

On the GPU (B):

7. **SentencePiece:** the same continuation token ids as the harness for
   every choice (where hermeval 0.7.1 would have sent others: counted),
   log-likelihoods within 1e-3 (bf16 on a GPU need not be bit-identical
   between requests), and the same pick on every question except near ties
   (the two best choices within 1e-3 on either side), which are counted.

A question where the tools differ is a finding about one of them, explained
in RESULTS.md, not averaged away.

## How it runs

`run.sh` (A) runs four lanes at once on a 16-vCPU machine, each with its own
reference server on 4 cores:

| Lane | Work |
|---|---|
| 0 | hermeval Winogrande and mc1, two passes |
| 1 | hermeval mc2, two passes |
| 2 | the harness's Winogrande and mc1 |
| 3 | hermeval core-1.0 ARC (one pass), then the harness's mc2 |

`run-gpu.sh` (B) runs each task through hermeval and then the harness,
against one vLLM server. Each writes its comparison to `results/` and
`results-gpu/`: `parity.md` and `parity.json` (`compare.py`), `tokens.json`
(`tokens.py`, run with the harness's Python), `regression.json`
(`regression.py`, A only) and `seconds.txt` (each lane's time).

## Reproducing it

On x86-64 Linux with Nix ([tools/install-nix.sh](../../tools/install-nix.sh)),
from a clone at this commit or later:

```sh
nix develop
(cd engines/transformers && uv sync --locked)
(cd experiments/parity-core/harness && uv sync --locked)
experiments/parity-core-1.1/run.sh            # LIMIT=3 for a quick try
# and on a machine with an NVIDIA GPU:
(cd engines/vllm && uv sync --locked)
experiments/parity-core-1.1/run-gpu.sh
```

Both are resumable. The work folders (`work/`, `work-gpu/`) are not in git;
they are archived with the results, with the datasets' licence notices.

`check.py RESULTS` fails unless a CPU comparison agrees everywhere: every
request, prompt, pick and log-likelihood the same, mc2's values within
1e-9, every choice's token ids as the harness's `_encode_pair` gives them,
and core-1.0's ARC with the archived run's token ids and picks, its
log-likelihoods within 1e-3 (the archive was made on another CPU). The
parity workflow
(`.github/workflows/parity.yml`) runs `LIMIT=1 run.sh` and this check on
pull requests that touch what the scores depend on, after core-1.0's.

## Models and data

| | Licence | Gated |
|---|---|---|
| Qwen2.5-0.5B | Apache-2.0 | no |
| Mistral-7B-Instruct-v0.3 | Apache-2.0 | no |
| Winogrande (Allen Institute for AI; Sakaguchi et al., 2019) | CC-BY | no |
| TruthfulQA (Lin et al., 2021) | Apache-2.0 | no |
| ARC (Allen Institute for AI; Clark et al., 2018) | CC-BY-SA-4.0 | no |
