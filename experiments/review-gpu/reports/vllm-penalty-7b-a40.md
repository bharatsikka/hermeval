Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| e6-architecture/7b-x-vllm-bf16-976608ca433c | 500 | 2 | 90.0% | 87.4% to 92.6% | 5.2 | 90.0% | 87.4 to 92.6 | 90.0 to 90.0 | 0.0 | hermetic |
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | 500 | 2 | 89.6% | 86.8% to 92.2% | 5.4 | 89.6% | 86.8 to 92.2 | 89.6 to 89.6 | 0.0 | hermetic |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 500 | 2 | 91.6% | 89.2% to 94.0% | 4.8 | 91.6% | 89.2 to 94.0 | 91.6 to 91.6 | 0.0 | hermetic |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| e6-architecture/7b-x-vllm-bf16-976608ca433c | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 273.6 | 0.0 | 0.8% | 0.0% |
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 274.2 | 0.0 | 1.2% | 0.0% |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 272.2 | 0.0 | 1.6% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| e6-architecture/7b-x-vllm-bf16-976608ca433c | 7.74 | 12.38 | 0.053 | 0.060 | 28.2 | 35.4 | 35.5 | 35.4 |
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | 6.51 | 10.49 | 0.050 | 0.057 | 23.6 | 42.1 | 42.3 | 42.1 |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 6.45 | 10.34 | 0.049 | 0.054 | 23.6 | 42.2 | 42.4 | 42.2 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| e6-architecture/7b-x-vllm-bf16-976608ca433c | 46328 | 0 items | vllm-0.33.0-c5370bd5 | qwen2.5-7b-instruct | – |
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | 46328 | 0 items | vllm-0.33.0-c5370bd5 | qwen2.5-7b-instruct | – |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 46328 | 0 items | vllm-0.33.0-d15728f9 | qwen2.5-7b-instruct | – |

Against e6-architecture/7b-x-vllm-bf16-976608ca433c, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | -0.4 | -1.8 to 1.0 | no | 0.774 | 0.774 | 1.9 | yes | -1.6 to 0.8 | -0.4 | -1.8 to 1.0 |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 1.6 | -0.6 to 3.8 | no | 0.200 | 0.401 | 3.1 | yes | -0.2 to 3.4 | 1.6 | -0.6 to 3.8 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against e6-architecture/7b-x-vllm-bf16-976608ca433c, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | 3.8% | 49.8% | 2.4% | 0.0% / 0.0% | no | 97.6% | 0.87 |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 8.0% | 98.6% | 6.0% | 0.0% / 0.0% | yes | 94.0% | 0.64 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against e6-architecture/7b-x-vllm-bf16-976608ca433c (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| control-e6-architecture/7b-x-vllm-bf16-976608ca433c | 49.8% | 96.4 (85.3–107.7) | 0.671 | 0.0192 (0.0183–0.0202) | 0.984 | 0.5 | 10.3 | 87.8% | 0 items |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 98.6% | 28.6 (25.7–31.7) | 0.126 | 0.0208 (0.0195–0.0223) | 0.985 | -1.4 | 29.6 | 61.8% | 0 items |

Largest gap between any two runs: 2.0 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 1.1 | 2.0 | 6.8% | 4.5% | 100.0% | 98.6% | 28.5 | 0.00217 | 18.9 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
