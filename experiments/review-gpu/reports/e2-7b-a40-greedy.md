Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-r1-reference-fp32-a50c98756e78 | 500 | 2 | 91.6% | 89.2% to 94.0% | 4.8 | 91.6% | 89.2 to 94.0 | 91.6 to 91.6 | 0.0 | hermetic |
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 500 | 2 | 91.6% | 89.2% to 94.0% | 4.8 | 91.6% | 89.2 to 94.0 | 91.6 to 91.6 | 0.0 | hermetic |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 500 | 2 | 91.6% | 89.2% to 94.0% | 4.8 | 91.6% | 89.2 to 94.0 | 91.6 to 91.6 | 0.0 | hermetic |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-r1-reference-fp32-a50c98756e78 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 268.5 | 0.0 | 1.6% | 0.0% |
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 269.9 | 0.0 | 1.6% | 0.0% |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 272.2 | 0.0 | 1.6% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-r1-reference-fp32-a50c98756e78 | 14.58 | 23.35 | 0.130 | 0.172 | 53.9 | 18.4 | 18.5 | 18.4 |
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 6.39 | 10.17 | 0.050 | 0.055 | 23.6 | 42.2 | 42.4 | 42.2 |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 6.45 | 10.34 | 0.049 | 0.054 | 23.6 | 42.2 | 42.4 | 42.2 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-r1-reference-fp32-a50c98756e78 | 46328 | 0 items | – | – | – |
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 46328 | 0 items | vllm-0.33.0-b7caf462 | qwen2.5-7b-instruct | – |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 46328 | 0 items | vllm-0.33.0-d15728f9 | qwen2.5-7b-instruct | – |

Against 7b-r1-reference-fp32-a50c98756e78, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 0.0 | 0.0 to 0.0 | no | 1.000 | 1.000 | – | yes | 0.0 to 0.0 | 0.0 | 0.0 to 0.0 |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 0.0 | -1.6 to 1.8 | no | 1.000 | 1.000 | 2.4 | yes | -1.4 to 1.4 | 0.0 | -1.6 to 1.8 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against 7b-r1-reference-fp32-a50c98756e78, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 0.4% | 14.0% | 0.0% | 0.0% / 0.0% | no | 100.0% | 1.00 |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 4.8% | 63.4% | 3.6% | 0.0% / 0.0% | no | 96.4% | 0.77 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-r1-reference-fp32-a50c98756e78 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-x-vllm-fp16-greedy-5a7344accd36 | 98.6% | 242.9 (233.8–252.0) | 0.912 | 0.0016 (0.0015–0.0016) | 0.994 | 1.4 | 2.8 | 97.4% | 0 items |
| 7b-x-vllm-bf16-greedy-eb3413b0cda6 | 99.6% | 140.5 (130.3–150.8) | 0.541 | 0.0141 (0.0134–0.0147) | 0.983 | 3.7 | 13.0 | 82.4% | 0 items |

Largest gap between any two runs: 0.0 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.0 | 0.0 | 3.6% | 2.4% | 100.0% | 99.6% | 140.4 | 0.00148 | 7.7 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
