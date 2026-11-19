Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| o-vllm-file-order-ff612c0e1e36 | 500 | 2 | 68.8% | 64.8% to 72.8% | 8.0 | 68.2% | 64.3 to 72.1 | 67.6 to 68.8 | 0.8 | verified |
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 500 | 2 | 68.4% | 64.4% to 72.4% | 8.0 | 68.2% | 64.3 to 72.1 | 68.0 to 68.4 | 0.3 | verified |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 500 | 2 | 68.2% | 64.2% to 72.2% | 8.0 | 68.1% | 64.2 to 72.0 | 68.0 to 68.2 | 0.1 | verified |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| o-vllm-file-order-ff612c0e1e36 | 2 | 60.4% | 7.2% | 60.4% | 7.2% | 96.2 | 0.00176 | 282.2 | 12.4 | 3.2% | 0.0% |
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 2 | 58.4% | 8.0% | 58.4% | 8.0% | 92.0 | 0.00178 | 283.5 | 14.0 | 4.4% | 0.0% |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 2 | 58.4% | 8.2% | 58.4% | 8.2% | 92.1 | 0.00178 | 283.2 | 13.7 | 4.4% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| o-vllm-file-order-ff612c0e1e36 | 1.24 | 2.09 | 0.023 | 0.025 | 4.3 | 227.3 | 230.9 | 227.3 |
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 1.25 | 2.21 | 0.023 | 0.026 | 4.3 | 227.3 | 230.9 | 227.3 |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 1.25 | 2.21 | 0.023 | 0.025 | 4.3 | 227.4 | 230.9 | 227.4 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| o-vllm-file-order-ff612c0e1e36 | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |

Against o-vllm-file-order-ff612c0e1e36, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | -0.4 | -2.8 to 2.0 | no | 0.871 | 0.871 | 3.5 | yes | -2.4 to 1.6 | 0.0 | -1.8 to 1.8 |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | -0.6 | -3.0 to 1.8 | no | 0.749 | 0.871 | 3.5 | yes | -2.6 to 1.4 | -0.1 | -1.9 to 1.7 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against o-vllm-file-order-ff612c0e1e36, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 17.2% | 60.8% | 7.6% | 7.2% / 8.0% | yes | 92.4% | 0.82 |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 17.4% | 61.0% | 7.8% | 7.2% / 8.2% | yes | 92.2% | 0.82 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against o-vllm-file-order-ff612c0e1e36 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 60.8% | 92.1 (82.4–102.1) | 0.576 | 0.0213 (0.0206–0.0220) | 0.979 | 1.3 | 20.5 | 78.0% | 0 items |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 61.0% | 91.8 (82.0–101.7) | 0.574 | 0.0213 (0.0206–0.0220) | 0.979 | 1.0 | 20.8 | 77.8% | 0 items |

Largest gap between any two runs: 0.6 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.3 | 0.6 | 7.8% | 5.2% | 32.1% | 61.0% | 91.8 | 0.00158 | 12.0 |

Pass@k over the passes of each run:

| Run | pass@1 | pass@2 |
|---|---|---|
| o-vllm-file-order-ff612c0e1e36 | 68.2 | 71.8 |
| o-vllm-prefix-cache-shuffled-1-df4c646c2d9d | 68.2 | 72.2 |
| o-vllm-prefix-cache-shuffled-2-753afcdbe546 | 68.1 | 72.2 |

At temperature 0 (o-vllm-file-order-ff612c0e1e36, o-vllm-prefix-cache-shuffled-1-df4c646c2d9d, o-vllm-prefix-cache-shuffled-2-753afcdbe546), pass@k above 1 counts answers that change between passes: it measures nondeterminism, not ability.

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
