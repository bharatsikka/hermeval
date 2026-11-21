# The review's GPU runs: results

Fifty-seven specs on three RTX 4090 machines and two A40 machines (Runpod,
18 and 19 November 2026), answering the review's points W1–W6 and §5.5,
§5.7 and §7. [README.md](README.md) is the plan: the hypotheses and
decision rules were written down there before any run, and every change
made after the runs began is listed there with its reason. This page is
what came out. Every comparison's full report is in [reports/](reports/),
made by [make-reports.sh](make-reports.sh) with `hermeval report --margin 5`.

**On "equivalent".** Throughout this page, *equivalent* means the paired
90% interval of the score difference lies within ±5 points. The plan
chose 5 because a paired test on 500 questions can reliably detect about
6 points here; it is the margin these runs could meet, not a claim that 5
points is negligible. Read "equivalent" as "no difference detected;
differences up to about 5 points could not be ruled out". Two differences
called equivalent here are large for GSM8K: the doubled start token (+3.8)
and llama.cpp's fp16 against bf16 at 7B (+2.2, interval 0.2 to 4.4).

## In short

- **Every run repeated itself exactly** except those with work reused
  between requests (vLLM's prefix cache, llama.cpp's prompt cache), which
  the plan expected. Every run without reuse reached the *hermetic* level.
- **E1, engine or precision: both, and llama.cpp stands apart.** At 1.5B,
  every other setup differs from llama.cpp in fp16 on 12.6–13.0% of
  verdicts, whatever its format, including llama.cpp itself in bf16, so the
  rule written before the runs (precision explains most of it) does not
  hold. Among vLLM, SGLang and the reference, precision does: against fp32,
  fp16 changes 0.4–1.2% of verdicts and bf16 5.6–5.8%. Every score is
  equivalent within ±5 points.
- **vLLM applied a repetition penalty no other engine did.** It takes the
  sampling defaults in the model's `generation_config.json` (1.1 for
  Qwen2.5-1.5B, 1.05 for 7B) unless started with `--generation-config
  vllm`. hermeval's check did not notice. Found here, while reading the
  results; it also affected the first GPU runs' vLLM numbers. Repeated
  without it ([change 6](README.md#changes-after-the-runs-began)), vLLM
  scored 0.6–4.2 points higher and became as close to the reference as
  SGLang.
- **E2: SGLang and the reference engine agree; llama.cpp is the furthest
  from it.** Against transformers in fp32, SGLang in fp16 changed 1.0% of
  verdicts at 1.5B, the reference in fp16 1.2%, llama.cpp 13.0%. On the
  same prompt tokens, Mistral on llama.cpp changed 17.6% against the
  reference, vLLM 5.6%. Every score is equivalent to the reference within
  ±5 points except the penalised vLLM runs; greedy vLLM in fp16 differs
  from it on 0.4% of verdicts at 1.5B and none at 7B.
- **E4: the deterministic modes are batch-invariant.** vLLM's
  batch-invariant mode and SGLang's deterministic mode gave byte-identical
  answers at 1, 8 and 32 requests in flight.
- **E6: the deterministic setups give the same answers on another
  architecture.** The reference engine, vLLM's batch-invariant mode and
  SGLang's deterministic mode gave byte-identical answers on the A40
  (Ampere) and the RTX 4090 (Ada). The plan expected the reference to
  differ; it did not. llama.cpp, Ollama and vLLM in fp16 changed 1.2–1.4%
  of verdicts across the two; vLLM in bf16 7.4%. Every score is equivalent.
  vLLM in bf16 also changed 2.4% of verdicts between two A40 machines of
  the same kind, apparently with the size of its KV cache.
- **E3: the doubled start token is real, and `check` missed it.** llama.cpp
  and Ollama add their own start token to Mistral's and DeepSeek's prompts,
  which already have one: one extra token per question. hermeval recorded
  the count but did not flag it. Removing it moved Mistral's score up 3.8
  points and DeepSeek's 2.7, neither significant after correction.
- **E8: the prompt's wording moved more answers than the engine.** On one
  engine, changing the format changed 17.4–21.6% of verdicts; dropping
  "step by step" cost 5.0 and 8.4 points (significant). Changing the
  engine on one format changed 12.6–13.0%, with equivalent scores.
- **E9: hermeval and lm-evaluation-harness agree on every question.** On
  MMLU's 378 elementary mathematics questions against the same vLLM server,
  both picked the same choice on all 378 (100%; the target was 99%).
- **E7: `check` blocked or warned on every misconfiguration the engine
  reports** (wrong weights, short context, changed dataset, Ollama's
  penalty, vLLM's prefix cache); lm-evaluation-harness reported a score for
  each without a word, and on the wrong weights a *higher* one. `check`
  missed the doubled start token and vLLM's penalty.

## Setup

| | |
|---|---|
| GPUs | NVIDIA RTX 4090 24 GB (Ada) and A40 48 GB (Ampere), driver 595.112.07, CUDA 13.2, Runpod secure cloud. Most runs on one RTX 4090 (AMD EPYC 7352 host); E3 on a second RTX 4090 (AMD Ryzen 9 7950X host); E6 and the 7B reference on an A40 (Intel Xeon Gold 6342 host); the greedy vLLM runs on a third RTX 4090 and a second A40 |
| Models | Qwen2.5-1.5B-Instruct, Qwen2.5-7B-Instruct, Mistral-7B-Instruct-v0.3, DeepSeek-R1-Distill-Qwen-7B (all Apache-2.0 or MIT, not gated), pinned by revision and hash |
| Data | the first 500 questions of the GSM8K test set (MIT; 300 for DeepSeek, with up to 8,192 new tokens); MMLU elementary mathematics, 378 questions (MIT), for E9 |
| Engines | llama.cpp build 9190 and Ollama 0.32.3 (CUDA builds from nixpkgs); vLLM 0.33.0 and SGLang 0.5.23 (hash-locked); hermeval's transformers reference engine (0.4.1) |
| Decoding | temperature 0, seed 0, at most 512 new tokens; hermeval applies the chat template and sends finished text |
| Fixed everywhere | llama.cpp `cache_prompt = false`; Ollama `repeat_penalty 1.0`, model reloaded before each question; vLLM `VLLM_USE_FLASHINFER_SAMPLER=0`; prefix caches off, except where a run tests them |
| hermeval | 0.4.1, from commits `e163f07`, `26b20ec`, `b10bc98`, `e4f4cf4` and `21337ea` of this repository (each manifest records its commit) |

Every result folder's recorded spec equals a spec in [specs/](specs/),
except two A40 runs that asked once and were replaced by two-pass runs
(change 1; kept, not reported).

## Hypotheses: held or not

| | Hypothesis (README) | Result | Held? |
|---|---|---|---|
| E1 | Precision explains most of the engine difference: fp16 engines against llama.cpp fp16 differ on at most half as many verdicts as vLLM bf16; llama.cpp bf16 differs about as much as vLLM bf16 | Greedy: vLLM fp16 13.0%, SGLang fp16 12.8%, llama.cpp bf16 12.6%, vLLM bf16 12.6% (penalised vLLM: 21.2% and 19.4%) | **Not held** at 1.5B: llama.cpp's fp16 differs from every other setup by the same amount. Precision does explain the differences among the other engines (E2). At 7B every difference is 4.8–6.2% |
| E2 | Every engine in fp16 or bf16 is equivalent in score to the fp32 reference within ±5 points | Equivalent: every engine, both sizes, with vLLM greedy. Not shown: penalised vLLM at 1.5B (−4.6 and −2.0 points, intervals past −5) | **Held** |
| E3 | Mistral: an engine that adds its own start token shows one unexplained token per question, and hermeval reports it | llama.cpp and Ollama add one (45,344 prompt tokens against 44,844); hermeval recorded the count but reported 0 unexplained tokens and `check` passed | **Not held** for hermeval: a gap, fixed in hermeval 0.5.0 |
| E3 | Ollama's default repetition penalty lowers DeepSeek's score by 5 points or more, significant after correction | −3.7 points (95% interval −7.7 to +0.3), p 0.108 | **Not held** (smaller than reference 1's 11.7; 300 questions detect about 9) |
| E4 | The deterministic modes give byte-identical answers at 1, 8 and 32 in flight | 0 of 500 answers differ, both modes | **Held** |
| E5 | With reuse on, a shuffled order changes more than 1% of first-pass answers against the file order | vLLM prefix cache: 17.2% and 17.4% of answers, 7.6% and 7.8% of verdicts; llama.cpp prompt cache: 1.4% of answers | **Held**, but see below: the same order changes as much |
| E5 | With reuse off, a shuffled order changes none | 0 of 500, vLLM and llama.cpp | **Held** |
| E5 | Each shuffled order repeats itself exactly | Without reuse yes; with vLLM's prefix cache 58.4% of answers change between passes, with llama.cpp's prompt cache 2.8% | **Held without reuse; not with it** |
| E6 | llama.cpp and the reference engine give different answers on the A40; scores equivalent within ±5; deterministic modes repeat on the A40 | llama.cpp: 1.4% of verdicts differ; the reference: **none**; every score equivalent; both deterministic modes repeat and match the RTX 4090 exactly | **Held**, except the reference, which did not differ |
| E7 | hermeval stops or warns on every injected misconfiguration an engine exposes; other frameworks run through | Blocked the wrong weights, the short context and the changed dataset; warned on Ollama's penalty and vLLM's prefix cache; the harness ran through every one. Missed the doubled start token and vLLM's penalty, which the engines do not report through what `check` reads | **Held** for what the engines expose; two gaps |
| E8 | (no hypothesis: which matters more, prompt format or engine) | Format changed 17.4–21.6% of verdicts on one engine; the engine changed 12.6–13.0% on one format | – (the format, here) |
| E9 | hermeval and the harness pick the same choice on at least 99% of questions | 378 of 378 (100%) | **Held** |

## E1: engine or precision

Scores and verdicts against llama.cpp in fp16 (`p0`), first pass of each,
500 questions; adjusted p: Benjamini-Hochberg within the report.

| Size | Run | Score | Difference (95%) | Adjusted p | Equivalent ±5 | Texts differ | Verdicts differ |
|---|---|---|---|---|---|---|---|
| 1.5B | `p0` llama.cpp fp16 | 71.4% | – | – | – | – | – |
| 1.5B | `p3` llama.cpp bf16 | 71.2% | −0.2 (−3.4 to 2.8) | 1.000 | yes | 96.6% | 12.6% |
| 1.5B | `p2` SGLang fp16 | 71.0% | −0.4 (−3.6 to 2.8) | 1.000 | yes | 97.0% | 12.8% |
| 1.5B | `p5` Ollama fp16 | 71.4% | 0.0 | 1.000 | yes | 0.0% | 0.0% |
| 1.5B | `p1` vLLM fp16, penalty 1.1 | 66.2% | −5.2 (−9.2 to −1.2) | 0.074 | no | 100.0% | 21.2% |
| 1.5B | `p4` vLLM bf16, penalty 1.1 | 68.8% | −2.6 (−6.6 to 1.2) | 0.557 | no | 100.0% | 19.4% |
| 1.5B | `p1` vLLM fp16, greedy | 70.4% | −1.0 (−4.2 to 2.2) | 1.000 | yes | 96.8% | 13.0% |
| 1.5B | `p4` vLLM bf16, greedy | 72.4% | +1.0 (−2.2 to 4.2) | 1.000 | yes | 96.4% | 12.6% |
| 7B | `7b-p0` llama.cpp fp16 | 89.8% | – | – | – | – | – |
| 7B | `7b-p3` llama.cpp bf16 | 92.0% | +2.2 (0.2 to 4.4) | 0.246 | yes | 95.0% | 5.8% |
| 7B | `7b-p2` SGLang fp16 | 91.4% | +1.6 (−0.2 to 3.6) | 0.303 | yes | 95.4% | 4.8% |
| 7B | `7b-p1` vLLM fp16, penalty 1.05 | 90.6% | +0.8 (−1.2 to 2.8) | 0.722 | yes | 99.6% | 4.8% |
| 7B | `7b-p4` vLLM bf16, penalty 1.05 | 89.6% | −0.2 (−2.4 to 2.0) | 1.000 | yes | 100.0% | 6.2% |
| 7B | `7b-p1` vLLM fp16, greedy | 91.2% | +1.4 (−0.8 to 3.6) | 0.353 | yes | 95.2% | 5.8% |
| 7B | `7b-p4` vLLM bf16, greedy | 91.0% | +1.2 (−0.8 to 3.4) | 0.362 | yes | 95.8% | 6.0% |

Every run repeated itself exactly (0% of answers changed between repeats),
so every difference here is between setups, not noise. Ollama gave
byte-identical answers to llama.cpp on the same GGUF file: it runs
llama.cpp underneath. At 1.5B, changing only the number format in one
engine (`p3`) changes as many verdicts as changing the engine (`p2`), and
without the penalty every other engine, in either format, differs from
llama.cpp by the same 12.6–13.0%: llama.cpp's fp16 stands apart, not bf16.
E2 shows the other side: against the fp32 reference, the fp16 engines
(SGLang, vLLM, the reference's own fp16) differ on 0.4–1.2% of verdicts and
the bf16 ones (vLLM, the reference) on 5.6–5.8%. So precision does explain
the difference among vLLM, SGLang and the reference, as the plan
predicted, but llama.cpp differs from all of them by more than either
format does. The 7B model is about a third as sensitive throughout. The
greedy vLLM runs come from another RTX 4090 machine; the control below
shows that machine gave byte-identical answers.

## The repetition penalty vLLM applied

vLLM's log on every start of Qwen2.5: "Default vLLM sampling parameters
have been overridden by the model's `generation_config.json`:
`{'repetition_penalty': 1.1, 'temperature': 0.7, 'top_k': 20, 'top_p':
0.8}`". hermeval's requests set temperature 0 and top_p 1, which make the
other three irrelevant, but not the penalty. Every vLLM run of Qwen2.5,
here and in the [first GPU runs](../feasibility/GPU-RESULTS.md), decoded
with it. SGLang reads the same file but applies it to chat requests only
("Using default chat sampling params"), and hermeval sends finished text
to `/v1/completions`; its scores and its 1.0% verdict difference from the
reference show no penalty. Mistral's file sets no penalty and DeepSeek's
only temperature and top_p, so `m3` and `d4` are unaffected.

What it changed, with `p4-vllm-bf16` and `7b-x-vllm-bf16` run again
beside the greedy runs as controls:

| | Penalised (first run) | Penalised (control, new machine) | Greedy | Penalty's effect |
|---|---|---|---|---|
| 1.5B bf16, RTX 4090 | 68.8% | 68.8%, byte-identical answers | 72.4% | −3.6 points (−7.2 to 0.0, adjusted p 0.126); 16.8% of verdicts, every text |
| 1.5B fp16, RTX 4090 | 66.2% | – | 70.4% | −4.2 points |
| 7B bf16, A40 | 90.0% | 89.6%; 49.8% of texts, 2.4% of verdicts differ | 91.6% | −1.6 points (−3.8 to 0.6); 6.0% of verdicts |
| 7B fp16, A40 | 90.2% | – | 91.6% | −1.4 points |
| 7B fp16 / bf16, RTX 4090 | 90.6% / 89.6% | – | 91.2% / 91.0% | −0.6 / −1.4 points |

The penalty cost every vLLM run of Qwen2.5 between 0.6 and 4.2 points,
more at 1.5B (penalty 1.1) than at 7B (1.05), and changed every answer's
text. Without it, vLLM is as close to the reference as SGLang (E2).

The RTX 4090 control repeated the first run byte for byte on a different
machine (another host processor), so the 1.5B greedy runs differ from the
penalised ones by the penalty alone. The A40 control did not: on the same
GPU model, host processor, driver and versions, 2.4% of verdicts changed.
The one recorded difference is vLLM's KV cache, 29,184 blocks on the first
machine and 32,395 on the second (the memory left free differed); on the
two RTX 4090 machines it was 41,257 on both. The 7B comparison on the A40
therefore includes a machine effect of about this size, and vLLM's
answers in bf16 can depend on its cache size, which hermeval records but
does not compare.

What it does not change: E4, E5 and E6 compare vLLM with itself, and E9
scores prompts without generating, so their conclusions stand; their vLLM
scores are with the penalty.

`hermeval check` already warns about Ollama's default penalty. It did not
look at vLLM's. That is fixed in the next release (see
[What hermeval missed](#what-hermeval-missed)).

## E2: against the reference engine

Transformers in fp32 (hermeval's reference engine), against each engine on
the same GPU.

| Size | Run | Score | Difference (95%) | Equivalent ±5 | Texts differ | Verdicts differ |
|---|---|---|---|---|---|---|
| 1.5B | `r1` reference fp32 | 70.8% | – | – | – | – |
| 1.5B | `r2` reference fp16 | 70.8% | 0.0 (−1.0 to 1.0) | yes | 11.2% | 1.2% |
| 1.5B | `r2` reference bf16 | 71.8% | +1.0 (−1.2 to 3.2) | yes | 59.6% | 5.8% |
| 1.5B | `p2` SGLang fp16 | 71.0% | +0.2 (−0.6 to 1.0) | yes | 11.8% | 1.0% |
| 1.5B | `p0` llama.cpp fp16 | 71.4% | +0.6 (−2.6 to 3.8) | yes | 97.2% | 13.0% |
| 1.5B | `p5` Ollama fp16 | 71.4% | +0.6 (−2.6 to 3.8) | yes | 97.2% | 13.0% |
| 1.5B | `p1` vLLM fp16, penalty | 66.2% | −4.6 (−8.6 to −0.6) | no | 100.0% | 21.4% |
| 1.5B | `p4` vLLM bf16, penalty | 68.8% | −2.0 (−5.8 to 1.8) | no | 100.0% | 19.2% |
| 1.5B | `p1` vLLM fp16, greedy | 70.4% | −0.4 (−1.0 to 0.0) | yes | 11.4% | 0.4% |
| 1.5B | `p4` vLLM bf16, greedy | 72.4% | +1.6 (−0.4 to 3.8) | yes | 57.4% | 5.6% |
| 7B (A40) | `7b-r1` reference fp32 | 91.6% | – | – | – | – |
| 7B (A40) | `7b-x` vLLM fp16, penalty | 90.2% | −1.4 (−3.4 to 0.6) | yes | 98.6% | 5.4% |
| 7B (A40) | `7b-x` vLLM bf16, penalty | 90.0% | −1.6 (−3.8 to 0.6) | yes | 99.2% | 6.8% |
| 7B (A40) | `7b-x` vLLM fp16, greedy | 91.6% | 0.0 (0.0 to 0.0) | yes | 14.0% | 0.0% |
| 7B (A40) | `7b-x` vLLM bf16, greedy | 91.6% | 0.0 (−1.6 to 1.8) | yes | 63.4% | 3.6% |

fp16 keeps more of fp32's answers than bf16 does, in the reference engine
itself (1.2% against 5.8% of verdicts) and in vLLM (0.4% against 5.6%).
SGLang and greedy vLLM in fp16 are as close to the reference as the
reference's own fp16; at 7B, vLLM in fp16 gave the reference's verdict on
every question. llama.cpp's fp16 is not: its kernels
part from the reference's on almost every answer (97% of texts), though
its score is equivalent.

## E3: two more model families

**Mistral-7B-Instruct-v0.3**, 500 questions:

| Run | Prompt tokens | Score | Against `m1` | Verdicts differ |
|---|---|---|---|---|
| `m1` llama.cpp fp16 | 45,344 (one start token too many per question) | 55.8% | – | – |
| `m2` Ollama fp16 | 45,344 | 55.8% | 0.0 | 0.0% |
| `m5` llama.cpp fp16, one start token | 44,844 | 59.6% | +3.8 (0.0 to 7.6), adjusted p 0.246 | 18.6% |
| `m3` vLLM bf16 | 44,844 | 57.2% | +1.4 | 15.4% |
| `m4` reference bf16 | 44,844 | 56.4% | +0.6 | 15.8% |

On the same prompt tokens, against the reference (`m4`): vLLM differs on
5.6% of verdicts, llama.cpp on 17.6% (score +3.2, −0.4 to 6.8; not
equivalent within ±5, not significantly different).

**DeepSeek-R1-Distill-Qwen-7B**, 300 questions, up to 8,192 new tokens:

| Run | Prompt tokens | Score | Against `d1` | Verdicts differ |
|---|---|---|---|---|
| `d1` llama.cpp fp16 | 25,690 (one too many per question) | 86.0% | – | – |
| `d2` Ollama fp16, penalty 1.0 | 25,690 | 86.0% | 0.0 | 0.0% |
| `d5` llama.cpp fp16, one start token | 25,390 | 88.7% | +2.7 (−0.3 to 5.7), adjusted p 0.315 | 6.7% |
| `d4` vLLM bf16 | 25,390 | 88.0% | +2.0 | 5.3% |
| `d3` Ollama fp16, default penalty | 25,690 | 82.3% | −3.7 against `d2` (−7.7 to 0.3), p 0.108 | 13.0% against `d2` |

On the same prompt tokens, llama.cpp (`d5`) and vLLM (`d4`) differ on 2.7%
of verdicts, scores equivalent.

The doubled start token: the chat template, which hermeval applies, writes
`<s>` (Mistral) or `<｜begin▁of▁sentence｜>` (DeepSeek), and llama.cpp and
Ollama add their own when tokenizing finished text. llama.cpp's log warns
about it on every request. hermeval saw the larger count, and the specs
pinned it as the expected tokens, so `check` passed and the report shows 0
unexplained tokens. Its effect, +3.8 and +2.7 points from removing it, is
consistent in direction but not significant after correction (McNemar:
Mistral 56 questions newly right, 37 newly wrong; DeepSeek 14 against 6).
It should not be described as an effect until a larger run confirms it.

Reference 1 found Ollama adding a start token even in raw mode with Llama
3.1; Mistral, standing in for it under this project's licence rule,
confirms the mechanism.

## E4: batch invariance

| Mode | 1 vs 8 in flight | 1 vs 32 in flight | Score |
|---|---|---|---|
| vLLM `VLLM_BATCH_INVARIANT=1` (penalty 1.1) | 0 of 500 differ | 0 of 500 differ | 66.6% at all three |
| SGLang `--enable-deterministic-inference` | 0 of 500 differ | 0 of 500 differ | 70.6% at all three |

Each also repeated itself exactly, so each run reached *hermetic*. Without
these modes, the first GPU runs changed 79–91% of answers between repeats
at 32 in flight.

## E5: request order

| Engine and reuse | Order | Score | Against the file order: answers / verdicts differ | Answers changed between its own passes |
|---|---|---|---|---|
| vLLM, prefix cache on | file | 68.8% | – | 60.4% |
| vLLM, prefix cache on | shuffled 1 | 68.4% | 17.2% / 7.6% | 58.4% |
| vLLM, prefix cache on | shuffled 2 | 68.2% | 17.4% / 7.8% | 58.4% |
| vLLM, prefix cache off | file (`p4`) | 68.8% | – | 0.0% |
| vLLM, prefix cache off | shuffled 1 | 68.8% | 0.0% / 0.0% | 0.0% |
| llama.cpp, no cache | file (`p0`) | 71.4% | – | 0.0% |
| llama.cpp, no cache | shuffled 1 | 71.4% | 0.0% / 0.0% | 0.0% |
| llama.cpp, prompt cache | shuffled 1 | 71.0% | 1.4% / 1.2% (against `p0`) | 2.8% |

With reuse off, the order changes nothing. With vLLM's prefix cache on, a
shuffled order changes 17% of answers against the file order, but the file
order run against its own second pass changes even more (60%): what
changes the answers is which earlier requests are in the cache, and a
different order is one way of changing that. All scores are equivalent.

## E6: a second GPU architecture

Each setup on the RTX 4090 against the same setup on the A40.

| Setup | RTX 4090 | A40 | Texts differ | Verdicts differ | Equivalent ±5 |
|---|---|---|---|---|---|
| reference fp32 | 70.8% | 70.8% | 0.0% | 0.0% | yes |
| vLLM batch-invariant, 32 in flight | 66.6% | 66.6% | 0.0% | 0.0% | yes |
| SGLang deterministic, 32 in flight | 70.6% | 70.6% | 0.0% | 0.0% | yes |
| llama.cpp fp16 | 71.4% | 71.6% | 11.8% | 1.4% | yes |
| Ollama fp16 | 71.4% | 71.6% | 11.8% | 1.4% | yes |
| vLLM fp16 (penalty) | 66.2% | 66.6% | 12.6% | 1.2% | yes |
| vLLM bf16 (penalty) | 68.8% | 67.8% | 61.0% | 7.4% | yes |
| 7B vLLM fp16 (penalty) | 90.6% | 90.2% | 10.2% | 0.4% | yes |
| 7B vLLM bf16 (penalty) | 89.6% | 90.0% | 50.0% | 3.2% | yes |
| 7B vLLM fp16, greedy | 91.2% | 91.6% | 8.6% | 0.4% | yes |
| 7B vLLM bf16, greedy | 91.0% | 91.6% | 51.2% | 2.2% | yes |

The reference engine (`torch.use_deterministic_algorithms`) and both
deterministic modes are not only repeatable but the same across
architectures, on this driver and these versions. The plan did not expect
this of the reference. The others part on some answers; vLLM in bf16 on five to
eight times as many verdicts as in fp16, with or without the penalty. The
greedy 7B pairs ran on other machines of each kind than the penalised
ones, and gave the same picture. Since each spec pins its hardware, these
are separate specs, and the report does not call any of them *reproduced*
across the two GPUs; the [levels](../../docs/outputs.md) describe this.

Questions 4, 320, 356 and 409 flip between GPUs and between engines: they
sit on the edge for this model, and any small numerical change tips them.

## E7: misconfigurations caught

An honest spec checked against an engine started wrongly, as a user might.
For each, lm-evaluation-harness 0.4.13 ran its own GSM8K task (5-shot, first
250 questions) against the same server, to show what a framework that
does not check reports. Qwen2.5-1.5B fp16 on llama.cpp (`p0`) or Ollama
(`p5`), RTX 4090, except the vLLM cases (E5's machine).

| Misconfiguration | hermeval `check` | Harness: score (flexible / strict) |
|---|---|---|
| None: llama.cpp started as `p0` declares (control) | passes, level *hermetic* | 57.6% / 56.8% |
| Wrong weights: q8_0 GGUF where the spec says fp16 | **blocked** (*weights*: the loaded file's hash is not the declared one) | 60.8% / 58.0%, no mention |
| Context 2048 where the spec says 4096 | **blocked** (*context length*), and a warning that `-c 4096` in the flags does not match | 57.6% / 56.8%, no mention (GSM8K's prompts fit in 2048) |
| Ollama's default repetition penalty (no `repeat_penalty 1.0`) | warning (*hidden defaults*), level *verified* | 56.0% / **13.6%**, no mention |
| Dataset file with one number changed | **blocked** three times: the dataset's hash, and the prompts' text and token hashes | not run (the harness uses its own copy) |
| vLLM's prefix cache on, declared in the spec | warning (*repeatability*), level *verified* | ran through; no mention |
| vLLM's prefix cache on, spec says off | warning (*engine flags*: the spec says `--no-enable-prefix-caching`, vLLM reports `enable_prefix_caching = True`) and the same repeatability warning; level *verified* | ran through; no mention |
| A doubled start token (Mistral, DeepSeek on llama.cpp and Ollama) | **missed** (see E3) | not applicable: the harness does not render the chat template itself against an OpenAI-compatible server |
| vLLM's repetition penalty from `generation_config.json` | **missed** | not run |

`check` stopped or warned on every misconfiguration that the engine
reports, and the harness reported a score for each without a word. Two
were invisible in its score: the short context changed nothing on this
task, and the wrong weights *raised* it, by 3.2 points, so a score alone
would not have shown that anything was wrong. Ollama's penalty left the
flexible score almost unchanged but broke the answer format: 13.6% of
answers still matched the strict pattern, against 56.8%.

The harness's Ollama run sent the prompts as text and the others as token
ids, since Ollama accepts only text ([README](README.md#changes-after-the-runs-began),
change 7); the harness makes both from the same tokenizer, but the two are
not byte-for-byte the same request.

The plan expected the misdeclared flag to be blocked; `check` warns and
lowers the level instead, and still exits 0. Both behaviours keep a run
from claiming *hermetic*; from hermeval 0.5.0 a misdeclared flag blocks, as
the plan expected. The two misses are fixed in 0.5.0 too (below).

## E8: prompt format against engine

`p0`'s prompt puts two sentences in the system message: "Solve the problem
step by step." and "End with the final number alone on the last line."
Three formats change that on the same engine (llama.cpp fp16, 1.5B, RTX
4090), each keeping the last sentence so the answers are scored alike.
Against `p0`, 500 questions:

| Format | Prompt tokens | Score | Difference (95%) | Adjusted p | Equivalent ±5 | Verdicts differ |
|---|---|---|---|---|---|---|
| `p0`: both sentences in the system message | 46,328 | 71.4% | – | – | – | – |
| `f3`: both in the user message | 54,328 | 72.8% | +1.4 (−2.2 to 5.0) | 0.520 | yes | 17.4% |
| `f2`: system message, without "step by step" | 42,328 | 66.4% | −5.0 (−8.6 to −1.4) | 0.015 | no | 17.4% |
| `f4`: user message, without "step by step" | 50,328 | 63.0% | −8.4 (−12.4 to −4.4) | <0.001 | no | 21.6% |

The engine half is E1 and E2 on `p0`'s format: every other engine
differed from llama.cpp on 12.6–13.0% of verdicts, with equivalent scores.
A format change moved more verdicts than any engine change: 17.4% even
where the score stayed the same (`f3`). Dropping "step by step" lowered the
score significantly, by 5.0 points in the system message and 8.4 in the
user message; where the instructions sit made no significant difference
with it. Each format repeated itself exactly. One model and one task; it
shows the size of the effect, not a rule. The prompt is part of what
hermeval pins (`text_sha256`, `tokens_sha256`), and E7's changed dataset
shows `check` blocks a change to it.

## E9: parity with lm-evaluation-harness

MMLU elementary mathematics (the harness's own task files, 0.4.13), 378
questions, Qwen2.5-1.5B-Instruct on vLLM bf16, prefix cache off, one
request at a time, multiple choice by the probability of each answer.

| | Result |
|---|---|
| Score | harness 49.7%, hermeval 49.7% |
| Same choice | 378 of 378 (100%) |
| Verdicts agree | 100% (kappa 1.00; McNemar p 1.000) |
| hermeval's repeats | identical (*hermetic*) |

vLLM's penalty does not apply here: no tokens are generated.

## What hermeval missed

Each is fixed in hermeval 0.5.0, with a test:

1. **vLLM's sampling defaults from `generation_config.json`.** `check`
   should read the model directory's file and warn, for vLLM, when it sets
   a repetition penalty (or other sampling defaults the request does not
   override) and the flags do not include `--generation-config vllm`, as it
   already does for Ollama's `repeat_penalty`.
2. **A doubled start token.** `check` should compare the engine's token
   count for the first prompt with the tokenizer's own and flag one
   extra start token, before a run.
3. **Cross-GPU differences explained.** `check`'s hardware hint,
   `report`'s "different hardware" note and the docs should say what E6
   found: deterministic setups match across architectures; others part on
   about 1–7% of verdicts with equivalent scores.
4. **`hermeval parity`'s count of unmatched items** printed −1 for a run
   with two passes; a display error (all 378 questions matched).

## What it cost

From Runpod's billing, by day (UTC), all pods (GPU time and pod disk; no
storage volumes):

| Day | Runs | Cost |
|---|---|---|
| 15–17 November | the [first GPU runs](../feasibility/GPU-RESULTS.md) | $41.42 |
| 18 November | this review's runs | $34.71 |
| 19 November | this review's runs, ending with the greedy runs, E7 and E8 | $27.08 |
| **Total** | | **$103.21** (GPU $100.06, disk $3.15) |

The review's runs cost $61.79. About $1 of it was an RTX 4090 left idle
for an hour while a failed relaunch went unnoticed.

## The data

Each run's `manifest.json`, `summary.json` and `check` output are in
[results/](results/), with lm-evaluation-harness's scores. The answers
(each run's `responses.jsonl` and the harness's samples) and the engines'
and machines' logs are attached to the
[review-gpu-results release](https://github.com/bharatsikka/hermeval/releases/tag/review-gpu-results):

| File | Contents | SHA-256 |
|---|---|---|
| `review-gpu-answers.tar.zst` | 66 answer files, unpacked into this folder | `841f4a03c610b183bdf65fd9ad9b0323362d2500edcf09981dc58bb45e5097fd` |
| `review-gpu-logs.tar.zst` | `logs/`: each run's and engine's log, and each machine's scripts and queue logs | `7a02e05bed66288cf31fa014d626d0be811a97df15c2591f07fe719b34d9cb24` |

With the answers in place, `sh make-reports.sh` (from the repository
root, in `nix develop`) makes every report again.
