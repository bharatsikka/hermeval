# Results: `suite core` against lm-evaluation-harness 0.4.13

Run on 2026-11-27/28 with hermeval 0.6.17 (commit `247cc04`, which every
run's manifest names), as set out in the [README](README.md). Every
question of all three benchmarks was asked by both tools, and compared one
by one. `247cc04` was the pull request's last commit (#116; on GitHub it
stays at `refs/pull/116/head`); the squash merge, `15f5d02` on `main`, has
the same `pkg/`, `engines/`, `flake.nix` and `flake.lock`, so the code
that ran is on `main`.

Here "the harness" is lm-evaluation-harness's `local-completions` model:
the OpenAI-compatible completions API with token requests, one request at
a time, against the same reference server hermeval asks.

## Summary

Both tools agree on every question, and sent the same prompt for every
one: hermeval's `prompt.text_sha256` equals the harness's own
`prompt_hash` on all 16,533.

| Benchmark | Questions | Score, harness | Score, hermeval | Prompts identical | Verdicts agree | Picks agree | Largest log-prob difference | Texts identical | Level |
|---|---|---|---|---|---|---|---|---|---|
| ARC-Challenge (acc) | 1,172 | 29.52% | 29.52% | 1,172 of 1,172 | 1,172 of 1,172 | 1,172 of 1,172 | 0 | – | hermetic |
| ARC-Challenge (acc_norm) | 1,172 | 32.42% | 32.42% | 1,172 of 1,172 | 1,172 of 1,172 | 1,172 of 1,172 | 0 | – | hermetic |
| GSM8K (exact_match, strict-match) | 1,319 | 34.65% | 34.65% | 1,319 of 1,319 | 1,319 of 1,319 | – | – | 1,319 of 1,319 | hermetic |
| MMLU (acc, 57 subjects) | 14,042 | 47.74% | 47.74% | 14,042 of 14,042 | 14,042 of 14,042 | 14,042 of 14,042 | 0 | – | hermetic |

The table is [results/parity.md](results/parity.md); every task's numbers
(scores, paired difference, kappa, matched and unmatched counts) are in
[results/parity.json](results/parity.json). Questions were matched by the
SHA-256 of each dataset row as canonical JSON; none was left unmatched on
either side.

## The hypotheses

| | Hypothesis | Outcome |
|---|---|---|
| 1 | Multiple choice: the same pick on every question, log-likelihoods within 1e-3 | **Held, and more strictly.** The same pick on all 15,214 ARC and MMLU questions, for acc and for acc_norm. The log-likelihoods of all 60,855 choices are *identical*, not merely within 1e-3: the largest difference is 0. |
| 2 | Generation: the same text and the same verdict for every GSM8K question | **Held.** All 1,319 answers are the same text, character for character, and get the same strict-match verdict. |
| 3 | The same score on each benchmark, to the question | **Held** (the table above). |
| 4 | Every task reaches *hermetic* | **Held.** All 59 runs (GSM8K, ARC, the 57 MMLU subjects) are *hermetic*: two full passes gave identical answers, with data, weights, prompts, hardware and environment pinned. |

On hypothesis 1: identical, not close, is what the same fp32 computation
on the same tokens should give. For ARC both tools asked the same server;
for MMLU they asked copies of it on other cores of the same machine, and
those copies gave bit-identical log-likelihoods too.

## Two problems found, neither in what was measured

1. **hermeval's `parity` command compares `acc_norm` with the wrong
   verdict** (a bug in hermeval 0.6.17, fixed in 0.7.0). Asked for
   `acc_norm`, `hermeval parity` sets the harness's `acc_norm` verdict
   against hermeval's plain `acc` verdict and pick (`correct`,
   `predicted`) instead of its `acc_norm` ones (`correct_norm`,
   `predicted_norm`), which every run records. On ARC that reported 912 of
   1,172 verdicts agreeing (77.8%) and hermeval's score as 29.52%. Scoring
   is not affected: hermeval's runs record the right `acc_norm` verdicts
   and the suite summary reports them. `compare.py` therefore compares the
   `acc_norm` verdicts itself (`norm_checks`), and recomputes the harness's
   `acc_norm` pick from its logged log-likelihoods, as lm-eval 0.4.13
   does: the largest log-likelihood per character of the choice text. The
   fixed `hermeval parity --metric acc_norm` gives the same, 1,172 of 1,172
   (kappa 1.00), and `norm_checks` stays as an independent check of it.
2. **A bug in this experiment's own `compare.py`**, found on the run: it
   split the harness's sample files with Python's `splitlines()`, which also
   splits on Unicode line separators (U+2028 and others) inside a JSON
   string, so on the pod it stopped after ARC, at the GSM8K samples. It
   now splits on newlines only, as JSONL is defined. (hermeval's own
   readers already did; this was fixed there in 0.6.8.)

And one found while setting up: `engines/transformers/uv.lock` still named
hermeval 0.4.1, so `uv sync --locked` refused it. It was re-locked for the
run; from 0.7.0 the release script keeps it in step, and the flake's
consistency check fails on a stale one.

## The machine and what it took

| | |
|---|---|
| Machine | Runpod CPU pod, `cpu5c`, 16 vCPU AMD EPYC 4564P (AVX-512), 32 GB, EUR-IS-1, no GPU. The manifests record what the container sees, the host's 32 logical CPUs and 125 GB; each server was pinned to 4 of the pod's cores |
| Setup | Nix from `tools/install-nix.sh`, the repository from a git bundle of this branch, both locked environments (`uv sync --locked`) |
| Engine | four reference servers, 4 cores each (`taskset`, 4 OpenMP threads); fp32 computation of the model's bf16 weights |
| Wall time | 25 h 33 min, 09:04 UTC on 2026-11-27 to 10:37 UTC on 2026-11-28 |
| Cost | $15.35 (CPU $15.20, disk $0.15, Runpod billing), the pod deleted when done |

| Lane | Work | Finished after |
|---|---|---|
| 0 | hermeval GSM8K (2 passes) | 21 h 31 min |
| 1 | hermeval MMLU (2 passes) | 25 h 32 min |
| 2 | harness GSM8K; ARC, both tools; harness MMLU humanities | 24 h 02 min |
| 3 | harness MMLU STEM, social sciences, other | 13 h 20 min |

Per request the two tools take about the same time: the model on the
server does the work, and hermeval's own process stayed below 1% of a
core. hermeval took longer in total because it asks every question twice
(the second pass is what *hermetic* requires), and because its MMLU ran in
one lane while the harness's ran in two. A rerun would give hermeval's
MMLU two lanes as well, and finish a few hours sooner.

## What it shows, and what it does not

It shows that `suite core` asks the same prompts as lm-evaluation-harness
0.4.13, scores them the same way and reports the same numbers, on every
question of GSM8K, ARC-Challenge and MMLU, with one base model on the CPU
reference engine, through the harness's `local-completions` path. It does
not show:

- the harness's in-process back-ends, `--model hf` and `--model vllm`,
  which most harness users run: they tokenize, batch and pad themselves;
- GPU engines (vLLM, SGLang), where batching and kernels can change
  answers between runs ([phase B](../../docs/roadmap.md) of the roadmap);
- chat templates (`--apply_chat_template`), instruct models, or few-shot
  ARC and MMLU (both are 0-shot in core-1.0; GSM8K is 5-shot);
- the rest of the core suite (phase A3), each of which gets its own parity
  report.

## The files

- `results/parity.md`, `results/parity.json`: the comparison.
- Rerun at a later release, the recipe needs v0.7.0 or later: at v0.6.17
  the reference engine's lock still named hermeval 0.4.1, and `run.sh`
  now writes the reference server's version into each lane's engine spec.
- The work folder (hermeval's runs with manifests, the harness's logged
  samples, the four lanes' and servers' logs, the setup log; 1.2 GB) is
  archived outside git, as the `parity-core-results` prerelease's
  `parity-core-work.tar.zst` with its SHA256SUMS. `compare.py` remakes
  `results/` from it:

  ```sh
  python3 compare.py work results
  ```
