# Roadmap

hermeval is used today **alongside** lm-evaluation-harness: it checks the
engine, records how a number was produced, and compares setups question by
question. The aim of the next releases is that a hermeval number on the
standard benchmarks **is** a harness number, with that evidence attached,
so that hermeval can be the tool reached for first. This plan follows a
review of hermeval from the point of view of an evaluation practitioner who
relies on the harness, and that review's comments on a first draft of this
page (reviews by an AI model; see [About the
reviews](background.md#about-the-reviews)).

## Principles

- **The data stays the user's.** hermeval does not ship datasets, and a run
  never downloads one. A run reads files the user provides, checked
  against pinned hashes. Downloading is a separate step the user chooses
  (`hermeval fetch-dataset`, or `--fetch` on the suite commands), which
  says what it downloads and from where. Each dataset's licence stays with
  its source, rather than hermeval redistributing it. (The experiments'
  archived answers, kept as evidence beside their results pages, contain
  rows of the datasets they ran on, with those licences; see
  [Licences](licences.md#data-and-models-used-in-the-experiments).)
- **Pin the content, not only the file.** A file's hash changes when a
  dataset is uploaded again, split into other shards or stored in another
  format. Two GSM8K test files with identical rows were found to hash
  differently, only because one escaped non-ASCII characters. Each file
  therefore gets two hashes:
  - a **source hash** (the Hub's file id), for provenance;
  - a **content hash** over the rows (canonical JSON per row, in order),
    which decides whether runs are comparable, whatever the format
    (Parquet, JSON or JSON Lines).
- **Comparability is decided, never left to a warning.** For a suite run,
  the same content in a different file is accepted, with a note.
  Different content is refused, and the report shows which items differ.
  `--allow-mismatch` runs it anyway, but marks it *not comparable*: it is
  left out of the suite score and makes no parity claim. A real change of
  content makes a new suite version.
- **Offline is a first-class use.** Fetch on one machine, verify on
  another, and run with no network.
- **Refuse what cannot be reproduced.** Harness features hermeval does not
  implement stay refused, with the reason, as today.

## Phase A1: the foundations, and a first wave

Items 1, 2, 3, 5 and 7 are in hermeval 0.6.5 (content hashes, lock files,
local formats, `suite fetch` and `suite verify`, `--offline`, the offline
guide). Items 4 and 6 are in 0.6.8: `hermeval suite core` and core-1.0
([The core suite](suite.md)). Phase A2, parity on a CPU, is done (below).

1. **Content hashes and a suite lock file.** The lock file records, for
   each file: the repository, commit, files with their size and source
   hash, content hash, row count, licence and its obligations, and the
   harness version the task definitions come from. Suites are versioned
   (core-1.0, core-1.1).
2. **Local datasets in more formats.** Parquet, JSON and JSON Lines read
   from a local path directly. CSV only for users' own specs, or with a
   declared schema.
3. **Fetch and verify.** `hermeval suite fetch --out DIR` on a connected
   machine. `hermeval suite verify --data DIR` offline. `--data` accepts
   the Hub's repository layout, a flat folder, or a Hugging Face cache
   snapshot. Parquet is converted to JSON Lines at fetch time, so an
   offline machine never needs pyarrow.
4. **`hermeval suite core --engine ENGINE --data DIR`:**
   - lists missing files and prints the one command that fetches them
     (`--fetch` fetches and runs in one go);
   - checks each file's content hash and the engine;
   - runs every task resumably, including partial runs;
   - gives a group score per benchmark;
   - writes one report and Every Eval Ever records.
5. **`--offline`:** any network access other than the engine's is an
   error.
6. **The first wave:** GSM8K, ARC-Challenge and MMLU, with licences checked
   (ungated, commercial-friendly only).
7. **Documentation for air-gapped use:** carrying the Nix closure, the
   weights and, for parity runs, the harness's tokenizer files.

## Phase A2: parity for the first wave

8. **Parity reports on a CPU:** each first-wave benchmark through both
   tools, with the transformers reference engine and a small ungated
   model. The target was item-for-item agreement on log-probability tasks
   and within one point on generative ones, with every difference
   explained. **Done, and exceeded:** on every question of GSM8K,
   ARC-Challenge and MMLU, the two tools agree on every verdict and pick,
   their log-likelihoods are identical, and so are GSM8K's answers
   ([the parity results](../experiments/parity-core/RESULTS.md)).
   Planned, not yet done: CI re-checking a small subset on a schedule.

## Phase A3: the rest of the core suite

9. **IFEval, MMLU-Pro, BBH, MATH-500, Winogrande and TruthfulQA (MC),**
   each with its parity report, in new suite versions
   ([#149](https://github.com/bharatsikka/hermeval/issues/149)). Started:
   core-1.1, the default, has Winogrande and TruthfulQA (MC1 and MC2),
   with their [parity report](../experiments/parity-core-1.1/RESULTS.md).
   The rest need:
   - a reviewed, pinned set of their preprocessing functions
     (`process_docs`, `!function`), ported with tests rather than running
     arbitrary code (`hermeval/ports.py`: Winogrande's and TruthfulQA mc2's,
     so far);
   - few-shot examples as multi-turn chat, and the harness's chat-template
     and system-instruction behaviour;
   - few-shot samples written in the task file;
   - IFEval's rule-based metrics.

   HellaSwag was on this list but is no longer planned: its source
   repository is blocked by a DMCA notice and its data states no licence
   ([#156](https://github.com/bharatsikka/hermeval/issues/156)). GPQA
   (gated), PIQA and OpenBookQA (data licence unknown) are left out for
   the same kind of reason; each has an issue saying what would change it.

## Phase B: GPU evidence, next

10. **Parity on GPU engines** (vLLM, SGLang) for the suite, refreshed with
    each release.
11. **Published numbers reproduced:** two or three model-card figures for
    ungated models, within their stated tolerance.
12. **More evidence for the earlier findings,** at lower priority: all
    1,319 GSM8K questions, a benchmark with long answers, a Hopper GPU.

13. **Hermetic without Nix, if it can be made sound:** a pip install
    reaches *verified* at most today, because only Nix pins hermeval's own
    environment. A locked pip environment (installed from a lock file with
    hashes, checked at run time against what is installed) could count:
    the same *hermetic*, with its basis (Nix or the lock) recorded in the
    manifest and the checklist, as the engine's build already is; the
    interpreter and system libraries are outside the lock, but they can
    hardly change what hermeval itself computes. A known limitation of the
    first public release.

## Phase C: speed, stability, and what only hermeval does (towards 1.0)

14. **A documented fast path,** after parity: batched runs on engines shown
    to give the same answers whatever else is in the batch. The checklist
    says what repeatability that path gives up, and the paired comparison
    shows whether a fast run differs from a careful one.
15. **1.0:** a written compatibility policy (the spec format, output
    files and command line stay compatible within 1.x, with deprecation
    warnings for at least one minor release, and results from any 1.x
    release read by every later one), JSON Schemas for the spec and the
    output files checked in CI, task definitions versioned separately from
    the tool (as core-1.0 already is), phase B's GPU parity, and some
    months of public use without a breaking change being needed. PyPI and
    a DOI come before it, with the first public release.
16. **Reports only hermeval can give:**
    - which questions changed between two model versions;
    - engine and quantisation audits;
    - a verifiable record of each run's level and the evidence for it.
