Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | 50 | 1 | 90.0% | 82.0% to 98.0% | 16.0 | 90.0% | 82.0 to 98.0 | 90.0 to 90.0 | – | inputs verified (0.3) |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 50 | 1 | 84.0% | 74.0% to 94.0% | 20.0 | 84.0% | 74.0 to 94.0 | 84.0 to 84.0 | – | inputs verified (0.3) |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | – | – | – | – | – | – | – | 279.9 | – | 0.0% | 0.0% |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | – | – | – | – | – | – | – | 295.3 | – | 2.0% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | 37.10 | 52.97 | 0.307 | 0.409 | 131.9 | 7.5 | 7.6 | – |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 5.08 | 7.58 | 0.172 | 0.167 | 16.8 | 58.1 | 60.5 | – |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | 4586 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 4586 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |

Against 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | -6.0 | -14.0 to 0.0 | no | 0.250 | 0.250 | 9.7 | -6.0 | -14.0 to 0.0 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; `--margin` tests equivalence.

Against 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 8.0% | 100.0% | 6.0% | – / – | yes | 94.0% | 0.74 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 100.0% | 22.9 (15.1–32.0) | 0.093 | 0.0687 (0.0571–0.0808) | 0.910 | 15.4 | 41.1 | 46.0% | 0 items |

Largest gap between any two runs: 6.0 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 4.2 | 6.0 | 6.0% | 6.0% | 100.0% | 100.0% | 22.9 | 0.01068 | 29.0 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
