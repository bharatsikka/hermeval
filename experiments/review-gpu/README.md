# The experiments the review asked for: plan and costs

A review of hermeval against the literature found that the first GPU runs
([GPU results](../feasibility/GPU-RESULTS.md)) could not support general
claims. Every engine comparison also changed the number format. There was
no reference engine. Only one model family, whose template has no start
token, was tested. Batch invariance and request order were never varied.
Only one GPU architecture was used.

This page plans the runs that answer those points. It states what each run
should show **before** it is made, and what it costs. Nothing has been run
or rented: the owner approves the spending separately.

The specs are in [specs/](specs/), one folder per experiment, written by
[make-specs.py](make-specs.py). Hashes left empty are filled in on the
machine, as for the first runs.

## What is asked

| | Question | Review point | Where |
|---|---|---|---|
| E1 | Is the 15–21% of verdicts that differ between llama.cpp and vLLM/SGLang the engine, or bf16 against fp16? | W1 | RTX 4090 |
| E2 | Which engine is closest to plain transformers in fp32, the reference of references 1 and 3? | W2 | RTX 4090 (1.5B), A40 (7B) |
| E3 | Do the findings hold for a model whose prompts start with a start token (Mistral-7B-Instruct-v0.3), and for a reasoning model with long answers (DeepSeek-R1-Distill-Qwen-7B)? Does *unexplained prompt tokens* catch a doubled start token? | W3 | RTX 4090 |
| E4 | Are the deterministic modes batch-invariant: the same answers at 1, 8 and 32 requests in flight? | W5, C11 | RTX 4090 |
| E5 | Does the order of the questions change the answers when work is reused, and only then? | W6, C10 | RTX 4090 |
| E6 | Do the setups give the same answers on another GPU architecture (Ampere instead of Ada)? | §5.5, W3 | A40 48 GB (Ampere) |
| E7 | Does hermeval catch realistic misconfigurations that other frameworks run through? | §7 (workshop) | CPU, then RTX 4090 for the GPU-only cases |
| E8 | How large are engine effects next to prompt-format effects? | §5.10 | CPU |
| E9 | Does hermeval's multiple choice by probability agree with lm-evaluation-harness question by question? | §5.7 | RTX 4090 |

## Hypotheses and decision rules

These are written down before any run. They follow the review's statistics:
paired intervals, the detectable difference, and an equivalence test with a
5-point margin. With 500 questions and about 20% of verdicts differing, a
paired test detects about 6 points, so a tighter margin could not be met.
Benjamini-Hochberg corrections are made within each experiment.

- **E1.** If precision explains most of the difference between engines:
  - vLLM fp16 (`p1`) and SGLang fp16 (`p2`) against llama.cpp fp16 (`p0`)
    differ on at most half as many verdicts as vLLM bf16 (`p4`) does, at
    1.5B;
  - and llama.cpp bf16 (`p3`) against `p0` differs about as much as `p4`
    does.

  Otherwise the engine matters beyond precision. Each comparison is read
  against the runs' own variation between repeats (*within-run verdict
  changes*), which should be 0 for these settings.
- **E2.** Every engine in fp16 or bf16 is equivalent in score to the fp32
  reference within ±5 points. The verdicts that differ are reported, not
  tested, since no threshold for them is established. If an engine is not
  equivalent, its difference is a finding about that engine.
- **E3, start token.** For Mistral-7B-Instruct-v0.3, whose template writes
  the start token `<s>` and whose tokenizer adds one too, an engine that
  adds its own start token to finished text shows one unexplained prompt
  token per question, and hermeval reports it. Reference 1 found Ollama
  does this even in raw mode (with Llama 3.1), so Ollama is expected to
  (`m2`). llama.cpp may as well, depending on how it tokenizes finished
  text. Either outcome is recorded. Reference 1 used Llama 3.1 8B, which is
  gated behind Meta's licence; this project uses only models that are not
  gated and are licensed for commercial use, so Mistral stands in. The
  mechanism is the same, but the size of reference 1's Llama result (1.7
  points from the repetition penalty) is not directly comparable.
- **E3, reasoning model.** Ollama's default repetition penalty (`d3`)
  lowers DeepSeek-R1-Distill-Qwen-7B's GSM8K score by 5 points or more
  against the penalty set to 1.0 (`d2`), significant after correction.
  Reference 1 measured 11.7 points; 300 questions detect about 9.
- **E4.** If the modes are batch-invariant, each engine's answers are
  byte-identical at 1, 8 and 32 in flight. Any difference means the mode
  gives run-to-run determinism but not batch invariance, on this GPU and
  version.
- **E5.**
  - With reuse on (vLLM's prefix cache, llama.cpp's prompt cache), a
    shuffled order changes the first pass's answers on more than 1% of
    questions against the file order.
  - With reuse off, it changes none.
  - Each shuffled order repeats itself exactly.
- **E6.**
  - llama.cpp and the reference engine are expected to give different
    answers on the A40 than on the RTX 4090 (other kernels, other
    rounding).
  - The rate is reported, and the scores are tested for equivalence within
    ±5 points.
  - The deterministic modes repeat themselves on the A40 too.
  - *Reproduced* is not expected across architectures. Each spec pins its
    hardware, so a run on the other architecture is a different spec by
    design.
- **E7.** hermeval stops or warns on every injected misconfiguration that
  an engine exposes. The other frameworks are expected to run through
  them, since they record their own setup but do not query the engine.
  This is checked by running them, not assumed. What is reported: the
  detection matrix (misconfiguration × tool), and for each the score
  change it caused.
- **E8.** Four prompt formats (system message or none; "step by step" or
  not) on one engine against the four engines on one format. Verdict
  disagreement and score range are reported side by side. There is no
  hypothesis about which is larger.
- **E9.** On MMLU's elementary mathematics questions (MIT; the harness's
  `mmlu_elementary_mathematics`), hermeval and lm-evaluation-harness against the same
  vLLM server pick the same choice on at least 99% of questions. A lower
  rate is a finding to explain (see [parity](../../docs/parity.md)).

## The runs

| Experiment | Specs | Machine | Hours (estimate) |
|---|---|---|---|
| E1 precision, 1.5B and 7B | 11: `p0`–`p4` at each size, 3 repeats; `p5` Ollama at 1.5B, 2 repeats | RTX 4090 | 8 |
| E2 reference, 1.5B | 3: fp32, bf16, fp16, 2 repeats each | RTX 4090 | 6 |
| E2 reference, 7B fp32 | 1 (2 repeats) | A40 | 5 |
| E3 Mistral-7B-Instruct-v0.3 | 5 (llama.cpp ×3, llama.cpp with one start token ×3, Ollama ×2, vLLM ×3, reference bf16 ×2) | RTX 4090 | 6 |
| E3 DeepSeek-R1-Distill-Qwen-7B | 5 (300 questions, up to 8,192 tokens, one with one start token), 2 repeats each | RTX 4090 | 14 |
| E4 batch invariance | 6: two modes × 3 concurrencies, 2 repeats | RTX 4090 | 4 |
| E5 order | 6, 2 repeats each | RTX 4090 | 4 |
| E6 architecture | 7 at 1.5B and vLLM fp16 and bf16 at 7B, 2 repeats each | A40 | 11 |
| E7 errors caught, GPU cases | vLLM prefix cache (`specs/e7-errors`, [run-e7-e9.sh](run-e7-e9.sh)); a doubled start token (from `m1`, `d1`) | RTX 4090 | 0.5 |
| Greedy vLLM (change 6) | 4 on the RTX 4090 (`p1`, `p4` at 1.5B and 7B), 2 on the A40 (7B), 2 repeats each | RTX 4090, A40 | 2 + 1.5, with 1 + 1 setup |
| E7 remaining cases, E8 (change 7) | 3 E8 specs (llama.cpp, 2 repeats); E7: 4 misconfigured engines, `check` and the harness ([run-e7-e8.sh](run-e7-e8.sh)) | RTX 4090 | 1.5 |
| E9 parity | 1: MMLU elementary mathematics through hermeval and the harness (`specs/e9-parity`, [run-e7-e9.sh](run-e7-e9.sh)) | RTX 4090 | 1 |
| Setup | Nix, engines, downloads, conversions, on each machine | both | 3 + 2 |

Every spec asks each question at least twice (`make-specs.py` refuses
fewer), so every run can show whether its answers repeat and can reach the
hermetic level. See [changes after the runs began](#changes-after-the-runs-began).

The estimates come from the first runs' timings (`reports/`): about 1.7
seconds per answer for llama.cpp at 1.5B, 4.8 for vLLM one at a time, 21
for Ollama reloaded before each question. Two figures are assumptions, not
measurements: transformers at about a third of vLLM's single-stream speed,
and about 1,000 tokens per answer for the reasoning model.

E7's CPU cases and E8 were to run on a laptop with Qwen2.5-0.5B, as the
first CPU runs did; they ran on the RTX 4090 instead (change 7).

## Changes after the runs began

The runs started on 18 November 2026 from commit `e163f07`, with the
hypotheses and decision rules above. These changes were made on the same
day, while the runs were going. None changes a hypothesis, a threshold or
the equivalence margin. Runs already finished are kept and reported as
they are, beside their replacements.

1. **Every spec asks each question at least twice.** Fourteen specs asked
   once, to save time on slow setups, so their runs could reach *verified*
   at most and could not show whether their answers repeat. They now ask
   twice. Two A40 runs had finished with one pass (`x-ollama-fp16`,
   `x-reference-fp32`); they run again with two. Prompted by the levels
   `check` reported, not by any score.
2. **`p5-ollama-fp16`**: Ollama on the RTX 4090. The A40's Ollama run had
   no RTX 4090 partner, so E6 could not compare it.
3. **`m5` and `d5`: llama.cpp with one start token.** In the live check
   before the runs, llama.cpp's log showed two start tokens on every
   Mistral and DeepSeek prompt: the chat template, which hermeval applies,
   writes one, and llama.cpp adds its own. The E3 hypothesis allowed for
   this. Without a control, though, `m1` and `d1` against vLLM would mix
   the engine with the doubled token. `m5` and `d5` repeat them with
   llama.cpp's own start token turned off
   (`--override-kv tokenizer.ggml.add_bos_token=bool:false`). Their prompts
   then have the same token counts as vLLM's (44,844 and 25,390), and for
   DeepSeek the same tokens. `hermeval check` reported the doubled prompts'
   token counts but did not flag the doubling; that is a gap in `check`,
   recorded for the results.
4. **`7b-x-vllm-fp16` and `7b-x-vllm-bf16`: vLLM at 7B on the A40.** The
   7B fp32 reference runs on the A40, since it does not fit the RTX 4090,
   so comparing it with the RTX 4090's 7B engines would also compare GPUs.
   These two runs give E2 a same-GPU comparison at 7B, and E6 a 7B pair.
5. **E7's GPU case and E9 written down as specs** (19 November, before
   either ran). The plan named them; their specs and script were written
   once the other runs were nearly done:
   - `specs/e9-parity/mmlu-vllm-bf16.toml`: MMLU elementary mathematics
     from the harness's own task files (lm-evaluation-harness 0.4.13, in
     `tasks/`), multiple choice by probability, Qwen2.5-1.5B-Instruct on
     vLLM in bf16, prefix cache off, one request at a time, 2 repeats. The
     dataset is `cais/mmlu` at revision `c30699e8`, saved with `datasets`
     as the harness loads it (378 questions).
   - `specs/e7-errors/vllm-prefix-cache-on.toml`: the same with vLLM's
     prefix cache on, its default, stated honestly in the spec.
   - [run-e7-e9.sh](run-e7-e9.sh) runs hermeval and the harness against
     the same server, then `hermeval parity`; then, with the server
     restarted with the prefix cache on, `check` on the E9 spec (which
     says the cache is off: a misdeclared flag), `check` on the E7 spec,
     and the harness again. The prompt's tokens hash is taken from
     `check` on the machine, as for the other specs.
   - E7's other GPU case, the doubled start token, needs no new run: `check`
     on `m1` and `d1` already shows whether it was caught (it was not; see
     3). The harness is not run on it, since the doubling comes from
     hermeval rendering the chat template itself, which the harness does
     not do against an OpenAI-compatible server.
6. **Greedy vLLM** (19 November, after every run had finished). vLLM
   replaces its own sampling defaults with those in the model's
   `generation_config.json`, unless started with `--generation-config
   vllm`. Its log says so on every start ("Default vLLM sampling parameters
   have been overridden by the model's `generation_config.json`").
   Qwen2.5's files set a repetition penalty: 1.1 at 1.5B, 1.05 at 7B.
   hermeval's requests send temperature 0 and top_p 1, which override the
   rest, but not the penalty. So every vLLM run of Qwen2.5, here and in the
   first GPU runs, decoded with a repetition penalty. llama.cpp, Ollama
   (`repeat_penalty 1.0`), the reference engine and SGLang (whose log says
   it applies the model's defaults to chat requests only; hermeval sends
   finished text to `/v1/completions`) did not. E1's and E2's comparisons
   with vLLM therefore mix the engine with the penalty. Found while reading
   the results, when vLLM scored below every other engine at 1.5B.
   - Six specs repeat those runs with `--generation-config vllm`, 2
     repeats each: `p1-vllm-fp16-greedy`, `p4-vllm-bf16-greedy` and their
     7B partners on the RTX 4090, and `7b-x-vllm-fp16-greedy`,
     `7b-x-vllm-bf16-greedy` on the A40 beside the 7B reference.
   - Not affected: Mistral (`m3`; its file sets no penalty) and DeepSeek
     (`d4`; its file sets only temperature and top_p, which the request
     overrides). E4, E5 and E6 compare vLLM with itself, and E9 scores
     prompts without generating, so their conclusions stand; their vLLM
     scores are with the penalty.
   - `p4-vllm-bf16` (RTX 4090) and `7b-x-vllm-bf16` (A40) run again on
     the new machines as controls: identical answers would show that the
     new machine is not part of the comparison.
   - The original runs are kept and reported beside the greedy ones.
     `hermeval check` did not notice the penalty; that is a gap in `check`,
     recorded for the results, as for Ollama's default penalty, which it
     does check.
7. **E8 and E7's remaining cases on the RTX 4090** (19 November, after the
   other runs, before these). They were planned for a laptop with
   Qwen2.5-0.5B and had no specs yet. On the RTX 4090 with
   Qwen2.5-1.5B they share the model, machine and engines of E1 and E2, so
   E8's engine half is E1's and E2's runs on `p0`'s prompt format, and
   only the format half needs new runs.
   - E8: `specs/e8-format/`, three llama.cpp fp16 runs with `p0`'s
     instruction moved out of the system message, the "step by step"
     sentence dropped, or both. Every format keeps "End with the final
     number alone on the last line.", so the answers are scored alike.
     The prompts' hashes are taken from `check` on the machine.
   - E7: [run-e7-e8.sh](run-e7-e8.sh) checks the honest spec (`p0`, or
     `p5` for Ollama) against an engine started wrongly: the wrong weights
     file (q8_0 where the spec says fp16), a context of 2048 where it says
     4096, Ollama's default repetition penalty, and a dataset file that
     differs from the declared one. lm-evaluation-harness 0.4.13 runs its
     own GSM8K task (first 250 questions) against each misconfigured engine,
     and against the correctly started one as the control. Together with
     the GPU cases (vLLM's prefix cache, its repetition penalty, a doubled
     start token) this is the detection matrix the plan describes.
   - In the run, the harness's Ollama case failed at once: the harness
     sent each prompt as a list of token ids, and Ollama's
     `/v1/completions` accepts only text. It was run again on the same
     machine with `tokenized_requests=False`, which sends the text and is
     what [run-e7-e8.sh](run-e7-e8.sh) now does for Ollama. The other
     cases sent token ids; the harness makes them from the same tokenizer
     and text, so the prompts are meant to be the same.

## Cost

Runpod's prices, read on 17 November 2026 (on-demand, per GPU-hour):

| GPU | Community | Secure | Stock then |
|---|---|---|---|
| RTX 4090 (24 GB, Ada) | $0.34 | $0.89 | none in either cloud at that moment |
| A100 SXM (80 GB, Ampere) | $1.39 | $2.19 | low, secure cloud |
| L40S (48 GB, Ada) | $0.79 | $1.09 | low, secure cloud |
| H100 SXM (80 GB, Hopper) | $2.69 | $4.39 | low, secure cloud |

| Machine | Hours | Secure | Community |
|---|---|---|---|
| RTX 4090 | about 30.5 | $27 | $10 |
| A100 SXM | about 9 | $20 | $13 |
| **Total** | | **about $47** | **about $23** |

A margin of a third for engines that will not start, as in the first runs,
brings the secure total to **about $62**. The first runs cost $39, and the
reproduction $3.87.

**Change made on 18 November 2026, before any run:** the second
architecture is an **A40** (Ampere, 48 GB) instead of the A100. It is the
same architecture, it was in stock (the A100 often was not), it costs
$0.59 an hour on secure cloud instead of $2.19, and its 48 GB hold the 7B
model in fp32 (about 30 GB). It is slower than an A100, so its runs are
estimated at about 15 hours instead of 9: about $9 instead of $20. With
the RTX 4090's $27, the plan comes to about $36, or $48 with a third added
for setup trouble. vLLM's batch-invariant mode needs compute capability 8.0
or more; the A40 has 8.6. SGLang tested its deterministic mode on Hopper
GPUs, so whether it runs on Ampere is part of what E6 finds out.

Notes on the choice of machines:
- The A100 is the second architecture because it is Ampere, the
  architecture furthest from the RTX 4090's Ada with stock at hand, and it
  holds the 7B model in fp32.
- An H100 (Hopper, where SGLang tested its deterministic mode) would cost
  twice as much per hour. It can replace the A100 if the owner prefers.
- An L40S is Ada like the RTX 4090, so it would not be a second
  architecture.

## Before the runs

- **E9's dataset**: `data/mmlu_elementary_mathematics-test.jsonl`, saved
  with `datasets` from `cais/mmlu` at revision `c30699e8`
  (`load_dataset("cais/mmlu", "elementary_mathematics", split="test",
  revision="c30699e8356da336a370243923dbaf21066bb9fe").to_json(...)`) and
  pinned by its hash in the spec.
- **The dataset**: the specs read `data/gsm8k-test.jsonl` in this folder,
  the same file as the first runs (made by
  [../feasibility/fetch-dataset.sh](../feasibility/fetch-dataset.sh),
  pinned by the same hash). Models go in `models/` here.
- **Models and data are not gated and are licensed for commercial use**
  (this project's rule; see [CONTRIBUTING](../../CONTRIBUTING.md)). Each
  was checked on its Hugging Face card on 18 November 2026:

  | Model or dataset | Licence | Gated | Source |
  |---|---|---|---|
  | Qwen2.5-1.5B-Instruct, Qwen2.5-7B-Instruct (and their GGUF repositories) | Apache-2.0 | no | Qwen |
  | Mistral-7B-Instruct-v0.3 | Apache-2.0 | no | Mistral AI, revision `c170c708` |
  | DeepSeek-R1-Distill-Qwen-7B | MIT (its card: fine-tuned from Qwen2.5-Math-7B, Apache-2.0) | no | DeepSeek, revision `916b56a4` |
  | GSM8K (`openai/gsm8k`) | MIT | no | OpenAI |
  | MMLU (`cais/mmlu`) | MIT | no | Hendrycks et al. |

  ARC (`allenai/ai2_arc`) was the first choice for E9, but it is
  CC-BY-SA-4.0: commercial use is allowed, but share-alike applies to
  derived data, so MMLU replaces it.
- **Mistral's repository holds its weights twice**: as three shards
  (`model-0000x-of-00003.safetensors`) and as one `consolidated.safetensors`.
  Download the shards, `config.json`, `generation_config.json`, the
  tokenizer files and `model.safetensors.index.json`, not the consolidated
  file, so the model directory is what vLLM, SGLang and the converter read.
  Check each weights file against the SHA-256 Mistral publishes for it at
  revision `c170c708` (in `make-specs.py`, `MISTRAL_FILES`) before
  converting or serving it:

  | File | SHA-256 |
  |---|---|
  | `model-00001-of-00003.safetensors` | `ce6fb6f6f4d0183f4813cbf4ece24109da629a08d4210da46f77e1d8b0bd5c19` |
  | `model-00002-of-00003.safetensors` | `8c0e72f148366b6a3709e002a98706a33d31aec8515090c856c95b2044f92ae0` |
  | `model-00003-of-00003.safetensors` | `905dd405363e43d95779c1c1155a2dbfd36155914ae95dbd934e12e490cfb4ca` |
  | `tokenizer.model` | `37f00374dea48658ee8f5d0f21895b9bc55cb0103939607c8185bfd1c6ca1f89` |

  The model directory's own hash, which the specs pin, is filled in on the
  machine from those files, as for the other models.
- **GGUF files for Mistral and DeepSeek are converted on the machine** from the
  safetensors, with llama.cpp's `convert_hf_to_gguf.py` at build 9190,
  and their hashes are pinned there. The bf16 GGUF files for E1 are made
  the same way.
- **Ollama models** are made from the Modelfiles in [ollama/](ollama/),
  like those in [../feasibility/ollama](../feasibility/ollama):
  `repeat_penalty 1.0`, and a default-penalty variant for `d3`.
- **[run.sh](run.sh) runs the specs**: for each, it starts the engine the
  spec names with the spec's flags, runs `hermeval check` (kept beside
  the results), then `hermeval run`, and stops the engine. SGLang's specs
  run inside `nix develop .#sglang`, the others inside
  `nix develop .#gpu`. `run.sh --check-only` starts each engine and runs
  only `check`: the live test below.
- **The reference engine** needs `pip install "hermeval[reference]"` in a
  pinned environment. A lock file for it (`engines/transformers/uv.lock`)
  is created at the start of the session and committed, so the *engine
  build* check can identify it.
- **To verify on the first pod, before any experiment.** The checks added
  in 0.4.0 that read the engine's process have run only against fakes.
  With each engine started, `hermeval check` must show:
  - *engine build* finding the process on the endpoint's port with `lsof`
    (installed on the pod if missing), and naming its Nix store path
    (llama.cpp, Ollama) or the `.venv` beside the uv lock (vLLM, SGLang,
    the reference engine);
  - *deterministic mode* verified for vLLM from `VLLM_BATCH_INVARIANT=1`
    in `/proc/<pid>/environ` (engine started by the same user), and for
    SGLang from `/server_info`;
  - *precision* read from the model files and, for SGLang and the
    reference engine, from the engine;
  - an installation id in the manifest (`machine`), the same for every
    run on the pod.

  Each is recorded in the results page as worked or not, with the
  checklist output. If one fails, it is fixed before the runs that depend
  on it.

## Reporting

As for the first runs:
- a results page with every comparison's report (`hermeval report` with
  `--margin 5`);
- manifests and summaries in git, and answers attached to a release;
- the hypotheses above marked held, not held, or not testable, with the
  numbers.

Any change to this plan after a run, and why, goes in that page.
