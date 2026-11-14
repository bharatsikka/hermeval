# What a run records, and what the report measures

Everything hermeval writes is plain JSON, so another program (or a paper's
appendix) can use it without hermeval. This page says what is in each file
and what each number in the report means.

The measures are the ones used by the studies hermeval builds on; the
numbers in square brackets are the [references in the README](../README.md#references).

## The files of a run

A run is a directory named after the run and the first twelve characters of
its spec hash, for example `results/my-first-run-1a2b3c4d5e6f/`:

| File | What it holds | Written |
|---|---|---|
| `manifest.json` | what was declared and what was observed about the environment | when the run starts |
| `responses.jsonl` | one line per answer, with the engine's full reply | as each answer arrives |
| `summary.json` | the run's scores, lengths and timing | when the run completes |

## manifest.json

| Field | Meaning |
|---|---|
| `spec`, `spec_hash` | the spec as run, and its hash; two runs with the same hash declared the same inputs |
| `hermetic`, `unpinned` | whether the dataset and weights were pinned and the weights verified; what was left unpinned |
| `model` | the hashes of the weights the engine loaded, and whether they match the spec |
| `dataset` | the dataset file's hash |
| `prompts` | the hash and number of tokens of all rendered prompts, where the engine can report them |
| `engine_observed.version` | the version the engine reports about itself |
| `engine_observed.generation_defaults` | the settings the engine applies when a request does not give them |
| `engine_observed.chat_template`, `chat_template_sha256` | the template the engine wraps messages in |
| `engine_observed.bos_token` | the token the engine may put at the start of a prompt |
| `engine_lock` | for vLLM and SGLang, the lock file they were installed from, with its hash |
| `host` | operating system, processor, Python version |
| `gpus`, `gpu_count`, `cuda` | each GPU's name, driver and memory; how many; the CUDA version |
| `repository`, `environment` | the commit and `flake.lock` hash of the repository the spec is in; the commit of hermeval's Nix environment |
| `started_at`, `hermeval_version` | when the run started, and with which hermeval |

`generation_defaults` matters more than it looks. The largest differences
between engines in [1] came from settings no one had declared: Ollama's
default repetition penalty, and a start token it adds to the prompt. hermeval
records what the engine would apply, and `hermeval check` warns when the
spec leaves such a setting to the engine.

## responses.jsonl

One line per answer:

| Field | Meaning |
|---|---|
| `seed`, `repeat`, `item` | which pass through the dataset, and which question (by position) |
| `item_sha256` | the hash of the question itself, so answers can be matched without the dataset's order |
| `request_sha256` | the hash of the exact request sent |
| `prompt` | the rendered prompt's token count and hashes, where the engine can report them |
| `text` | the answer |
| `predicted`, `expected`, `correct` | the value read from the answer (null if none was found), the reference value, the verdict |
| `finish_reason` | why the engine stopped; `length` means the answer was cut off |
| `prompt_tokens`, `completion_tokens` | the engine's own token counts |
| `seconds` | how long the request took |
| `raw` | the engine's whole reply, including token probabilities when asked for |

To record token probabilities, add to `[settings]`:

```toml
logprobs = true
top_logprobs = 5
```

Without them, runs can be compared by their text and verdicts but not token
by token. All four engines accept these two settings.

## Seeds, repeats and passes

A *pass* is one trip through the dataset. `repeats` runs the same pass
again with nothing changed, to see whether the answers repeat. `seeds`
runs the dataset once per seed, as [1] does with twelve:

```toml
[determinism]
repeats = 2
seeds = [0, 1, 2]
```

That is six passes: two for each seed.

## The report

```sh
hermeval report results/baseline results/other
```

The first run is the baseline. `--format json` and `--format csv` give the
same numbers for other programs.

### Each run

| Column | Meaning |
|---|---|
| Score | share of right answers in the first pass |
| 95% interval, Width | bootstrap interval for the score, and how wide it is |
| Score range, Spread | lowest and highest score over all passes, and their standard deviation ("Std@Acc" in [2]) |
| Answers changed | share of questions whose answer text differs between repeats of one seed |
| Verdicts changed | share whose right/wrong verdict differs between those repeats |
| Parted at token | for the answers that changed, the average position of the first differing token ("Div_Index" in [2]) |
| Top-1 probability spread | before the answers part, how much the chosen token's probability varies across repeats ("Avg_Std@top1_prob" in [2]) |
| Output tokens, Length spread | average answer length, and how much each answer's length varies across passes ("Avg_Std@Output_Length" in [2]) |
| Cut off | share of answers that hit the length limit |
| No answer found | share of answers with no value to score |
| Seconds per answer, 95th percentile, Tokens per second | timing as seen from hermeval |
| Unexplained prompt tokens | questions where the engine counted more or fewer prompt tokens than the rendered prompt has: a sign it added a token of its own |

### Each run against the baseline

| Column | Meaning |
|---|---|
| Difference, 95% interval | score minus the baseline's, with a paired bootstrap interval |
| McNemar p, Adjusted p | paired test of the verdicts; the second is corrected for making several comparisons at once (Benjamini-Hochberg, as in [3]) |
| Larger than the baseline interval's width | whether the difference exceeds the baseline's own uncertainty |
| Answers differ | share of questions where the two runs give a different answer value, right or wrong (the "disagreement rate" of [1]) |
| Verdicts differ, Severe | share where one is right and the other wrong; severe above 5% [3] |
| Kappa | agreement of the verdicts beyond chance (Cohen's kappa, as in [3]); 1 is full agreement |
| Answers parted, Parted at token | share of answers whose tokens differ, and where on average |
| Divergence score | that position divided by the longer answer's length, averaged; 1 means identical [1] |
| Log-probability error | on the tokens both answers share, the root mean squared difference of the chosen token's log-probability [1] |
| Top-5 overlap | on those tokens, how much the five most probable candidates overlap; 1 is identical [1] |
| Length bias, Length magnitude | average signed and absolute difference in answer length, in tokens [1] |
| Within 25 tokens | share of answers whose length is within 25 tokens of the baseline's [1] |
| Prompt tokens differ | questions where the two engines counted different prompt lengths |

A dash means the number could not be computed: usually because token
probabilities were not recorded, or the run has a single pass.

## Not recorded

- **Time to the first token and time between tokens.** Both need the answer
  to be streamed; hermeval asks for whole answers.
- **Hosted services and routers.** hermeval is for engines you run yourself.
  For a hosted model, [1] asks for the provider, the routing and the date,
  which hermeval does not collect.
