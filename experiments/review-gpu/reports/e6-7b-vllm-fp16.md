Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-8fce3a804f69 | 500 | 3 | 90.6% | 88.0% to 93.0% | 5.0 | 90.6% | 88.0 to 93.0 | 90.6 to 90.6 | 0.0 | hermetic |
| 7b-x-vllm-fp16-bdaa8bbe112f | 500 | 2 | 90.2% | 87.6% to 92.6% | 5.0 | 90.2% | 87.6 to 92.6 | 90.2 to 90.2 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): 7b-x-vllm-fp16-bdaa8bbe112f. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-8fce3a804f69 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 270.2 | 0.0 | 1.0% | 0.0% |
| 7b-x-vllm-fp16-bdaa8bbe112f | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 270.7 | 0.0 | 1.2% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-8fce3a804f69 | 4.29 | 6.70 | 0.031 | 0.033 | 15.8 | 62.9 | 63.2 | 62.9 |
| 7b-x-vllm-fp16-bdaa8bbe112f | 7.65 | 11.81 | 0.054 | 0.061 | 28.2 | 35.4 | 35.5 | 35.4 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-8fce3a804f69 | 46328 | 0 items | vllm-0.33.0-811983c7 | qwen2.5-7b-instruct | – |
| 7b-x-vllm-fp16-bdaa8bbe112f | 46328 | 0 items | vllm-0.33.0-811983c7 | qwen2.5-7b-instruct | – |

Against 7b-p1-vllm-fp16-8fce3a804f69, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-x-vllm-fp16-bdaa8bbe112f | -0.4 | -1.0 to 0.0 | no | 0.500 | 0.500 | 0.8 | yes | -1.0 to 0.0 | -0.4 | -1.0 to 0.0 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against 7b-p1-vllm-fp16-8fce3a804f69, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-x-vllm-fp16-bdaa8bbe112f | 1.0% | 10.2% | 0.4% | 0.0% / 0.0% | no | 99.6% | 0.98 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-p1-vllm-fp16-8fce3a804f69 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-x-vllm-fp16-bdaa8bbe112f | 10.2% | 111.3 (87.0–137.3) | 0.936 | 0.0024 (0.0023–0.0025) | 0.998 | 0.5 | 2.1 | 97.6% | 0 items |

Largest gap between any two runs: 0.4 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.3 | 0.4 | 0.4% | 0.4% | 100.0% | 10.2% | 111.3 | 0.00023 | 1.5 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
