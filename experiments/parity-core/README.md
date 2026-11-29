# Parity of `suite core` with lm-evaluation-harness

hermeval's core suite (core-1.0) runs GSM8K, ARC-Challenge and MMLU with
lm-evaluation-harness 0.4.13's own task files. This experiment checks, on
every question of all three, that it measures what the harness measures:
the same model, served by the same engine, asked by both tools, and
compared question by question with `hermeval parity`. It is phase A2 of the
[roadmap](../../docs/roadmap.md). The results are in [RESULTS.md](RESULTS.md).

## What is run

| | |
|---|---|
| Model | Qwen2.5-0.5B (base), commit `060db649`, Apache-2.0, ungated; model directory sha256 `344a7f46…` |
| Engine | hermeval's reference engine (`hermeval reference-server`): transformers, fp32, CPU, one request at a time, greedy; installed from `engines/transformers/uv.lock` (torch 2.14.0, transformers 5.20.2) |
| hermeval | `hermeval suite core`, `--repeats 2`, from this repository's Nix shell |
| Harness | lm-evaluation-harness 0.4.13 (`harness/uv.lock`, the same torch and transformers), `--model local-completions` with token requests, batch size 1, every sample logged |
| Data | the suite's lock (`core.lock.toml`): GSM8K test (1,319) with its train split for the 5 shots, ARC-Challenge test (1,172), MMLU test (14,042, 57 subjects) |

Both tools send the prompt as text, with no chat template (the harness
without `--apply_chat_template`, hermeval's `render = "plain"`), and the
task files' own shot counts: GSM8K 5-shot, ARC and MMLU 0-shot.

## Hypotheses, set before the runs

1. **Multiple choice (ARC, MMLU):** both tools pick the same choice on
   every question, and their log-likelihoods of each choice agree to
   within 1e-3 (fp32 on one CPU, the same tokens).
2. **Generation (GSM8K):** both tools get the same text for every
   question, and the same verdict (`exact_match`, `strict-match`).
3. **Scores:** therefore the same score on each benchmark, to the
   question.
4. **hermeval's levels:** every task reaches *hermetic* (pinned data,
   weights, prompts, hardware and environment; two passes with identical
   answers).

A question where the tools differ is a finding about one of them, to be
explained in RESULTS.md, not averaged away.

## How it runs

The work is split into four lanes, each with its own reference server
(the same build, weights and settings, on its own CPU cores), so that it
fits in a working day on one machine:

| Lane | Work |
|---|---|
| 0 | hermeval GSM8K |
| 1 | hermeval MMLU |
| 2 | the harness's GSM8K, ARC (both tools) and MMLU humanities |
| 3 | the harness's other MMLU groups (STEM, social sciences, other) |

So for ARC both tools ask the same server; for GSM8K and MMLU they ask
servers that are copies of each other (ports 9100-9103: the machine image
used kept 8001 for its own proxy to 8000, which hermeval's engine check
reported as "the engine runs /usr/sbin/nginx" in the first try). The log-likelihood comparison
(hypothesis 1) and hermeval's own repeats (hypothesis 4) show whether two
copies answer alike.

## Reproducing it

On an x86-64 Linux machine (it was run on a Runpod CPU pod, see
RESULTS.md), from a clone at v0.7.0 or later (at v0.6.17 the reference
engine's lock was stale), with Nix
([tools/install-nix.sh](../../tools/install-nix.sh)):

```sh
nix develop
(cd engines/transformers && uv sync --locked)
(cd experiments/parity-core/harness && uv sync --locked)
experiments/parity-core/run.sh            # LIMIT=3 for a quick try
```

`run.sh` downloads the model at its commit and the suite's data (checked
against the lock), starts the servers, runs the lanes and writes the
comparison to `results/` (`parity.md`, `parity.json`). Run it again after
a stop and it continues. `compare.py` makes the comparison from the work
folder alone, so the tables can be remade from the archived runs.
