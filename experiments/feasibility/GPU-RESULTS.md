# GPU runs: results

Thirty runs on one rented NVIDIA RTX 4090, on 15 and 16 November 2026, with
four engines, two model sizes, three weight precisions and two
deterministic modes. [GPU-PLAN.md](GPU-PLAN.md) is the plan and runbook,
including what had to be found out on the machine to get each engine
running. This page is what came out.

> **Notice (21 November 2026): every vLLM run here decoded with a
> repetition penalty.** vLLM applied the penalty in Qwen2.5's
> `generation_config.json` (1.1 at 1.5B, 1.05 at 7B), which these specs
> did not override; the second round found it
> ([the review's results](../review-gpu/RESULTS.md#the-repetition-penalty-vllm-applied)).
> Run again without it, vLLM scored 3.6 to 4.2 points higher at 1.5B and
> 0.6 to 1.6 points higher at 7B. So the vLLM *scores* and *verdict
> differences against other engines* on this page (runs 06, 06c, 07 and
> 08, marked † below) measure vLLM with a penalty, not vLLM. Its
> *repeatability* results (vLLM against itself: batching, the prefix
> cache, the batch-invariant mode) are unaffected, since every repeat had
> the same penalty. Ollama's penalty (finding 3) is a separate default,
> found here. From hermeval 0.5.0 the checklist warns about vLLM's
> generation config, and from 0.6.0 every request sends every sampling
> setting the engine accepts.

Every run passed hermeval's checklist and was recorded as hermetic in the
sense of hermeval 0.2 and 0.3: the dataset and the weights verified. That
is not the *hermetic* level of 0.4.0
([levels](../../docs/outputs.md#hermetic)); the report shows these runs as
*inputs verified (0.3)*. By 0.4.0's levels they would be *declared*: none
pinned its prompt, which *verified* needs. In detail: the weights file each
engine reported loading, the dataset and the engine's version were checked
against the spec before the first question,
and the settings were sent with every request. The rendered prompts were
hashed and recorded but not pinned in these specs (each checklist lists
the prompt as open); their hashes were compared afterwards and matched on
every engine (below). The GPU
type, driver, compute precision and the deterministic modes (vLLM's is an
environment variable) were recorded or declared, not checked.

These specs predate `[dataset] licence`, so their checklists list it as
open. They are left unchanged on purpose: adding the key would change
their spec hashes, which the results directories and the reproduction
depend on. GSM8K is MIT-licensed.

## Setup

| | |
|---|---|
| GPU | NVIDIA GeForce RTX 4090, 24 GB, driver 595.91.07, CUDA 13.2 (Runpod, AMD EPYC 7C13 host) |
| Models | Qwen2.5-1.5B-Instruct and Qwen2.5-7B-Instruct (Apache-2.0), as published by their authors: GGUF fp16, q8_0 and q4_k_m for llama.cpp and Ollama; safetensors bf16 for vLLM and SGLang |
| Dataset | the first 500 questions of the GSM8K test set (MIT), `sha256 3730d312…`; 50 questions for the token-probability runs |
| Engines | llama.cpp build 9190 and Ollama 0.32.3 (CUDA builds from nixpkgs); vLLM 0.33.0 and SGLang 0.5.23 (hash-locked) |
| Decoding | temperature 0, seed 0, at most 512 new tokens; hermeval applied the model's own chat template (`render = "hermeval"`) and sent finished text to every engine |
| Settings fixed in every main run | llama.cpp `cache_prompt = false`; Ollama `repeat_penalty 1.0` and the model reloaded before each question (`cold_start`); vLLM `VLLM_USE_FLASHINFER_SAMPLER=0` |
| Repeats | 3 for the baselines, 10 for the batching runs, 1 for single comparisons |

The prompt each engine received was the same: 46,328 prompt tokens over
the 500 questions on every engine, with no unexplained tokens, and the same
rendered-text hash (`5251c0c1…`) whether the chat template came from the
GGUF file or from the safetensors directory.

## All runs

Score is the first pass's; *changed* is the share of answers (text) and
verdicts (right or wrong) that differed between repeats of the same spec.

| Size | Run | Engine | In flight | Questions | Passes | Score | 95% interval | Answers changed | Verdicts changed |
|---|---|---|---|---|---|---|---|---|---|
| 1.5B | 01 fp16 | llama.cpp | 1 | 500 | 3 | 71.4% | 67.4–75.2 | 0.0% | 0.0% |
| 1.5B | 01b fp16, token probabilities | llama.cpp | 1 | 50 | 1 | 62.0% | 48.0–76.0 | – | – |
| 1.5B | 01c fp16, prompt cache on | llama.cpp | 1 | 500 | 3 | 71.0% | 67.2–74.8 | 2.8% | 0.6% |
| 1.5B | 02 q8_0 | llama.cpp | 1 | 500 | 1 | 70.8% | 66.8–74.8 | – | – |
| 1.5B | 03 q4_k_m | llama.cpp | 1 | 500 | 1 | 70.4% | 66.4–74.4 | – | – |
| 1.5B | 04 fp16, 8 at once | llama.cpp | 8 | 500 | 3 | 71.2% | 67.2–75.0 | 5.0% | 0.2% |
| 1.5B | 05 fp16, cold start | Ollama | 1 | 500 | 1 | 71.4% | 67.4–75.2 | – | – |
| 1.5B | 05b fp16, kept loaded | Ollama | 1 | 500 | 3 | 71.0% | 67.2–74.8 | 2.8% | 0.6% |
| 1.5B | 05c fp16, default repetition penalty | Ollama | 1 | 500 | 1 | 68.4% | 64.4–72.4 | – | – |
| 1.5B | 06 bf16 | vLLM† | 1 | 500 | 3 | 68.8% | 64.8–72.8 | 60.4% | 7.2% |
| 1.5B | 06b bf16, token probabilities | vLLM† | 1 | 50 | 1 | 58.0% | 44.0–72.0 | – | – |
| 1.5B | 06c bf16, prefix cache off | vLLM† | 1 | 500 | 3 | 68.8% | 64.6–73.0 | 0.0% | 0.0% |
| 1.5B | 07 bf16, 32 at once | vLLM† | 32 | 500 | 10 | 68.4% | 64.2–72.4 | 90.8% | 20.0% |
| 1.5B | 08 bf16, 32 at once, batch-invariant | vLLM† | 32 | 500 | 10 | 66.6% | 62.4–70.6 | 0.0% | 0.0% |
| 1.5B | 09 bf16 | SGLang | 1 | 500 | 1 | 71.6% | 67.6–75.6 | – | – |
| 1.5B | 10 bf16, 32 at once | SGLang | 32 | 500 | 10 | 72.4% | 68.4–76.2 | 79.6% | 11.4% |
| 1.5B | 11 bf16, 32 at once, deterministic | SGLang | 32 | 500 | 10 | 70.6% | 66.6–74.6 | 0.0% | 0.0% |
| 7B | 01 fp16 | llama.cpp | 1 | 500 | 3 | 89.8% | 87.0–92.4 | 0.0% | 0.0% |
| 7B | 01b fp16, token probabilities | llama.cpp | 1 | 50 | 1 | 90.0% | 82.0–98.0 | – | – |
| 7B | 02 q8_0 | llama.cpp | 1 | 500 | 1 | 90.4% | 87.8–93.0 | – | – |
| 7B | 03 q4_k_m | llama.cpp | 1 | 500 | 1 | 89.0% | 86.2–91.6 | – | – |
| 7B | 04 fp16, 8 at once | llama.cpp | 8 | 500 | 3 | 90.2% | 87.4–92.8 | 3.8% | 0.2% |
| 7B | 05 fp16, cold start | Ollama | 1 | 500 | 1 | 89.8% | 87.0–92.4 | – | – |
| 7B | 06 bf16 | vLLM† | 1 | 500 | 3 | 89.4% | 86.6–92.0 | 0.0% | 0.0% |
| 7B | 06b bf16, token probabilities | vLLM† | 1 | 50 | 1 | 84.0% | 74.0–94.0 | – | – |
| 7B | 07 bf16, 32 at once | vLLM† | 32 | 500 | 10 | 90.2% | 87.6–92.8 | 84.2% | 6.0% |
| 7B | 08 bf16, 32 at once, batch-invariant | vLLM† | 32 | 500 | 10 | 88.8% | 86.0–91.4 | 0.0% | 0.0% |
| 7B | 09 bf16 | SGLang | 1 | 500 | 1 | 90.2% | 87.6–92.8 | – | – |
| 7B | 10 bf16, 32 at once | SGLang | 32 | 500 | 10 | 90.4% | 87.8–93.0 | 78.4% | 6.8% |
| 7B | 11 bf16, 32 at once, deterministic | SGLang | 32 | 500 | 10 | 90.8% | 88.2–93.2 | 0.0% | 0.0% |

† decoded with the repetition penalty in Qwen2.5's generation config (see
the notice at the top); the scores are vLLM's with that penalty.

The full reports, with timing, answer length, paired tests and token-level
measures, are in [reports/](reports/), one per comparison; they are made by
[make-gpu-reports.sh](make-gpu-reports.sh) from the stored results. They
were made again with hermeval 0.4.0 (18 November 2026), from the same
answers, so they show 0.4.0's columns (among them *Interval excludes 0*,
*Detectable difference*, the score over all passes, and *Texts differ*
beside *Extracted answers differ*). Every score, interval and repeat
measure is the same as in the 0.3 reports. Their level column reads
*inputs verified (0.3)*: the runs were judged by 0.3's checklist, which
had no levels. Each
run's manifest and summary are in `results/rtx4090/` (1.5B) and
`results/rtx4090-7b/` (7B).

## Findings

### 1. Batching makes answers unrepeatable; the deterministic modes make repeats identical

With 32 questions in flight, repeats of the same spec gave different text
for most questions and different verdicts for up to one in five:

| | 1.5B answers / verdicts changed | 7B answers / verdicts changed |
|---|---|---|
| vLLM, 32 at once (07) | 90.8% / 20.0% | 84.2% / 6.0% |
| vLLM, batch-invariant (08) | 0 / 0 | 0 / 0 |
| SGLang, 32 at once (10) | 79.6% / 11.4% | 78.4% / 6.8% |
| SGLang, deterministic (11) | 0 / 0 | 0 / 0 |
| llama.cpp, 8 at once (04) | 5.0% / 0.2% | 3.8% / 0.2% |

*Changed* counts a question if its answer differs in any of the repeats,
so it grows with the number of repeats: the vLLM and SGLang rows had ten
repeats with 32 questions in flight, the llama.cpp row three repeats with
8 in flight. The rows show the size of the effect on each engine; they are
not a like-for-like comparison of engines.

Over ten repeats, run 07's score moved between 66.2% and 69.2% at 1.5B.
Both deterministic modes made all ten repeats byte-identical. That is
run-to-run determinism under one pattern of requests (the same questions,
in the same order, 32 at a time). It does not show batch invariance, that
an answer is the same whatever else is in the batch: no run compared a
deterministic mode at another concurrency, and the single-stream vLLM run
(06c) did not use the batch-invariant kernels, so it cannot serve as the
comparison. They give *a* repeatable answer, not necessarily *the*
unbatched one: at 1.5B the batch-invariant vLLM scored 66.6%† and
deterministic SGLang 70.6%, and each differs from llama.cpp on 21%† and 14%
of verdicts († with vLLM's hidden penalty; see the notice at the top).

Seconds per answer were about the same with and without the modes at 1.5B
(10.1 against 10.2 for vLLM), but not at 7B: batch-invariant vLLM took
11.3 seconds against 10.2 (11% more), deterministic SGLang 15.2 against
14.1 (8% more). These are the latencies of each answer with 32 in flight,
not throughput, measured on one machine. SGLang reports
an average slowdown of 34% for its deterministic mode on H100 GPUs, and
vLLM's documentation says batch invariance may cost performance
(references 7 and 8 of the [README](../../docs/background.md#references)); these runs
do not show otherwise.

### 2. Caches decide whether a single stream repeats itself

| | Answers / verdicts changed between repeats |
|---|---|
| llama.cpp, prompt cache off (01) | 0 / 0 |
| llama.cpp, prompt cache on, its default (01c) | 2.8% / 0.6% |
| Ollama, reloaded before each question (05 against 01: identical) | 0 / 0 |
| Ollama, kept loaded (05b) | 2.8% / 0.6% |
| vLLM 1.5B, prefix cache on, its default (06) | 60.4% / 7.2% |
| vLLM 1.5B, prefix cache off (06c) | 0 / 0 |
| vLLM 7B, prefix cache on (06) | 0 / 0 |

With one question at a time, the only thing that made answers change was
reused work. Kept loaded, Ollama behaved exactly like llama.cpp with its
prompt cache on (the same 2.8% and 0.6%). The cache also changes the first
pass: vLLM with and without its prefix cache, first pass against first
pass, gave different text for 54.6% of questions (*answers parted*), a
different extracted answer for 14.2% and a different verdict for 6.8%,
with the same score. What is reused depends on which questions
came before, so the order of requests is probably an input to an
evaluation too; these runs kept the file order throughout and did not test
another.

At 7B, vLLM repeated itself with the prefix cache on; the cache is a risk,
not a certainty, and hermeval warns about it either way.

Turning the caches off cost nothing measurable for llama.cpp (1.70 against
1.72 seconds per answer) or vLLM (4.79 against 4.74). Reloading Ollama
before each question did: 20.9 against 5.7 seconds per answer, almost all
of it loading.

### 3. Ollama's hidden repetition penalty changes the most answers

On the same weights as llama.cpp (the same `weights_sha256`):

| Ollama | Score | Answers differ from llama.cpp | Verdicts differ | Agreement (kappa) |
|---|---|---|---|---|
| `repeat_penalty 1.0`, cold start (05) | 71.4% | 0% | 0% | 1.00 |
| its default penalty (05c) | 68.4% | 32.8% | 19.4% | 0.54 |

With the penalty aligned and nothing reused, Ollama gave llama.cpp's
answers byte for byte at both sizes (71.4% and 89.8%). With its default
left on, a third of the answers and a fifth of the verdicts changed, the
largest share of any single setting at 1.5B (vLLM bf16 against llama.cpp
fp16 is close: 33.4% and 20.6%). The score fell by 3.0 points (paired 95%
interval −6.8 to +0.8; McNemar p = 0.155, 0.31 adjusted), which 500
questions cannot tell from chance.

This reproduces the direction and the mechanism of the largest effect in
reference 1 of the [README](../../docs/background.md#references), not its size: there,
setting the penalty to 1.0 recovered 11.7 points on DeepSeek-R1-Distill-Qwen-7B,
a reasoning model with much longer answers, and 1.7 on Llama 3.1 8B.

### 4. Engines and precision: scores agree, answers do not

Against llama.cpp fp16, first pass against first pass:

| | 1.5B score difference | Verdicts differ | 7B score difference | Verdicts differ |
|---|---|---|---|---|
| llama.cpp q8_0 (02) | −0.6 | 7.4% | +0.6 | 1.8% |
| llama.cpp q4_k_m (03) | −1.0 | 16.6% | −0.8 | 6.4% |
| vLLM bf16 (06)† | −2.6 | 20.6% | −0.4 | 5.2% |
| SGLang bf16 (09) | +0.2 | 15.4% | +0.4 | 6.4% |

† vLLM decoded with the penalty in Qwen2.5's generation config (notice at
the top). Without it, in the second round, vLLM bf16 at 1.5B differed from
llama.cpp fp16 on 13.0% of verdicts, not 20.6%.

No difference in this table can be told from chance (every adjusted
McNemar p ≥ 0.15). One comparison elsewhere can, before correction:
batch-invariant vLLM (08)† against llama.cpp at 1.5B is −4.8 points, paired
95% interval −8.8 to −0.8, McNemar p = 0.025, adjusted 0.150 over the seven
runs of `reports/1.5b-batching.md`. The penalty alone cost vLLM 3.6 to 4.2
points at 1.5B in the second round, so this difference is very probably
the penalty, not the batch-invariant mode. Adjusted p-values depend on which runs
share a report (Benjamini-Hochberg over that report's comparisons): vLLM
06 against llama.cpp has 0.711 in `1.5b-engines.md` and 0.474 in
`1.5b-batching.md`. That is not the same as the scores being equal: the paired 95%
intervals are as wide as −6.6 to +1.4 points (vLLM at 1.5B), and with
about a hundred questions answered differently, a test on 500 questions
needs a net difference of about 4 points to reach significance, and about
6 to find one reliably (80% power). Yet the engines get
different questions right: at 1.5B, a fifth of verdicts differ between
llama.cpp and vLLM. Part of that is vLLM's own variation (its prefix cache
changed 7.2% of its verdicts between its own repeats), the rest is the
difference between the setups. Across all seven 1.5B batching-set runs, the
scores spanned 5.8 points and 34.8% of questions got a different verdict
from at least one of the seven (a share that grows with the number of
runs). The smaller model is more sensitive at every step.

The vLLM and SGLang comparisons change the weight format and precision
with the engine (bf16 safetensors against fp16 GGUF). Reference 2 of the
README finds bf16 much less stable than fp16 under greedy decoding, so
these rows cannot say how much of the difference is the engine and how
much the precision. The confound is recorded, not removed; separating them
needs vLLM and SGLang run in fp16, or llama.cpp in bf16.

### 5. Where the engines part, token by token

On the first 50 questions with token probabilities recorded, llama.cpp and
vLLM gave different text for every question, parting on average at token
11.4 at 1.5B and token 22.9 at 7B. The probabilities themselves agree
closely (log-probability error, the mean over answers of each answer's
root mean squared difference, 0.117 at 1.5B and 0.069 at 7B;
top-5 overlap 0.89 and 0.91): the engines differ by rounding that flips
near-ties, after which the answers continue differently. The
token-probability runs gave the same text as the full runs on the same
questions, so recording probabilities does not change the answers.

### 6. The checks work on real engines

- Two deliberate mismatches were refused before any question was sent: a
  spec declaring the wrong weights hash (*the engine loaded weights_sha256
  28f5b919…, the spec declares 0000…*) and one declaring the wrong prompt
  hash, with the fix to apply. The two specs were made on the pod and not
  kept; what `hermeval run` printed for each, from the pod's log, is in
  [mismatches/](mismatches/).
- Ollama's copy of the 7B model has a different file hash from the merged
  GGUF file, and dropped three metadata keys, with all 339 tensors
  identical. hermeval refused it as a mismatch; since PR 35 the weights
  hash leaves those keys out.
- Real SGLang did not report what it loaded where hermeval looked, so its
  weights were not verified; PR 34 reads them from `/get_model_info`, and
  the SGLang runs above are verified.
- A run resumed with a different hermeval commit produced a mixed
  manifest (SGLang 1.5B run 09, set aside and redone); since PR 35, `run`
  refuses to resume across commits unless told to.

## Reproduction on a second machine

Six of the 1.5B runs were made again on 17 November 2026, from the v0.3.0
tag, on a fresh pod: another RTX 4090 in another data center (US-CA-2),
with a different driver (595.112.07 instead of 595.91.07) and CPU (AMD
EPYC 9254 instead of 7C13). The specs were the same files, unchanged, so
each run has the same spec hash as its original. Every run was hermetic in
0.3's sense (dataset and weights verified).
In hermeval 0.4.0's words this is a reproduction *on another machine*: the
recorded driver and processor differ. Its manifests predate the
installation id, so `hermeval report` does not award the level itself.

| Run | Answers | Byte-identical to the original | Same verdict | Score, original → again | Changed between passes, original → again |
|---|---|---|---|---|---|
| 01 llama.cpp fp16 | 1,500 | **100%** | 100% | 71.4 → 71.4 | 0 → 0 |
| 05 Ollama fp16, cold start | 500 | **100%** | 100% | 71.4 → 71.4 | (one pass) |
| 06 vLLM bf16, prefix cache on | 1,500 | **100%** | 100% | 68.8 → 68.8 | 60.4% → 60.4% |
| 07 vLLM bf16, 32 at once | 5,000 | 36.5% | 91.8% | 68.4 → 66.2 | 90.8% → 91.4% |
| 08 vLLM bf16, 32 at once, batch-invariant | 5,000 | **100%** | 100% | 66.6 → 66.6 | 0 → 0 |
| 11 SGLang bf16, 32 at once, deterministic | 5,000 | **100%** | 100% | 70.6 → 70.6 | 0 → 0 |

- **Five of the six setups reproduced byte for byte**: all 13,500 of
  their answers, including Ollama's on the same GGUF weights and both
  deterministic batching modes.
- **vLLM with its prefix cache on (06) reproduced exactly too, including
  its changes between passes.** With one question at a time and the
  questions in the same order, the cache changes the same answers in the
  same way every time: its effect is decided by the order of requests,
  not by chance.
- **Only batching without a deterministic mode (07) did not reproduce
  answer for answer**, as expected: 36.5% of answers and 91.8% of
  verdicts were the same, and it changed answers between passes at the
  same rate on both machines (90.8% and 91.4%). Its score was 66.2% here,
  the lowest of the original's ten passes (66.2% to 69.2%).
- **Speed is not reproducible across machines, answers are.** Reloading
  Ollama before each question made each answer take 20.9 seconds on the
  first pod and 4.4 on this one (the first token: 17.2 and 3.0 seconds), which had 188 GB of memory (keeping the model
  file cached) and local NVMe storage; the answers were the same. The
  manifests of these runs do not record a machine's memory or storage;
  hermeval 0.4.0 records both.

The reproduction's manifests and summaries are in `results/rtx4090-repro/`;
its answers and logs are attached to the
[v0.3.0 release](https://github.com/bharatsikka/hermeval/releases/tag/v0.3.0)
(`gpu-results-rtx4090-repro.tar.zst`, `gpu-pod-logs-repro.tar.zst`,
`SHA256SUMS-repro`). It cost $3.87.

Their manifests, like the originals', record `repository.dirty: true` for
every run after the first. That flag counted untracked files, including
each earlier run's own results; no tracked file had changed (hermeval
0.3.2 fixes the flag). The commit each manifest records is the tagged one.

## What the runs do not show

- **One GPU type and one model family.** The reproduction used a second
  RTX 4090, not a second type of GPU; a different GPU type and a second
  model family would separate hardware and model effects from these;
  reference 2 covers hardware. Qwen2.5's template has no start token, so
  the start token Ollama adds (reference 1) never came up, and the
  *unexplained prompt tokens* check was never seen to fire on real engines.
- **Engine and precision together.** Every comparison of vLLM or SGLang
  with llama.cpp or Ollama also compares bf16 with fp16 (finding 4).
- **No reference engine.** References 1 and 3 compare every engine with
  Hugging Face transformers; these runs have no such reference, so they
  show where engines differ, not which is right.
- **Short answers, one way of scoring.** About 275 tokens per answer,
  2.4–3.6% cut off at 512; GSM8K scored zero-shot by the last number, not
  by the usual few-shot protocol, so the scores are not comparable with
  published ones. Reasoning models, with much longer answers, diverge more
  (reference 2).
- **Batch invariance and request order untested** (findings 1 and 2).

The runs that address these points were planned, with their hypotheses
and costs, in [the next GPU experiments](../review-gpu/README.md), and run
on 18 and 19 November 2026: see [their results](../review-gpu/RESULTS.md).
- **One benchmark.** GSM8K's numeric answers; multiple-choice scoring is
  hermeval 0.3.0's, and a first run of it on vLLM and SGLang (50 MMLU
  questions, same GPU and model) is in [mc-live](../mc-live/README.md).
- **Not one commit.** The runs were made over two days while hermeval was
  being fixed; each manifest records its commit (`hermeval_revision`). The
  runs before PR 35 lack the manifest's `engine_configuration` field and
  record the older weights hash; none of the fixes changes how answers are
  requested or scored, and the reproduction from the 0.3.0 tag gave the
  same answers. Making every report again with hermeval 0.3.0 gave the same
  numbers.
- **Token level on 50 questions.** Runs 01b and 06b cover the first 50
  questions only.
- **Single passes** for the precision and single-engine comparisons; their
  differences are between first passes of deterministic setups (except
  vLLM 1.5B with its prefix cache on).

## Getting the answers

The answers themselves (`responses.jsonl`, 6.3 GB in all) are not in git.
They are attached to the [v0.2.0 release](https://github.com/bharatsikka/hermeval/releases/tag/v0.2.0),
with the engines' logs from the machine (`gpu-pod-logs.tar.zst`) and a
`SHA256SUMS` file. Unpack them over this directory
and the reports can be made again:

```bash
zstd -dc gpu-results-rtx4090-1.5b.tar.zst | tar -xf - -C experiments/feasibility/results
```

```bash
zstd -dc gpu-results-rtx4090-7b.tar.zst | tar -xf - -C experiments/feasibility/results
```

```bash
nix shell .#default -c sh experiments/feasibility/make-gpu-reports.sh
```

## Cost

About 40 US dollars of Runpod time ($39.09 billed) for one RTX 4090 over
the two days, including the time spent getting vLLM and SGLang to start.
