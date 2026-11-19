Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| p4-vllm-bf16-b90abc471436 | 500 | 3 | 68.8% | 64.6% to 73.0% | 8.4 | 68.8% | 64.6 to 73.0 | 68.8 to 68.8 | 0.0 | hermetic |
| x-vllm-bf16-a230a658a940 | 500 | 2 | 67.8% | 63.8% to 71.8% | 8.0 | 67.8% | 63.8 to 71.8 | 67.8 to 67.8 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): x-vllm-bf16-a230a658a940. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p4-vllm-bf16-b90abc471436 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 281.3 | 0.0 | 3.8% | 0.0% |
| x-vllm-bf16-a230a658a940 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 282.7 | 0.0 | 4.0% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| p4-vllm-bf16-b90abc471436 | 1.24 | 2.13 | 0.023 | 0.024 | 4.3 | 227.4 | 230.9 | 227.4 |
| x-vllm-bf16-a230a658a940 | 2.05 | 3.49 | 0.038 | 0.045 | 7.1 | 137.9 | 140.0 | 137.9 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| p4-vllm-bf16-b90abc471436 | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |
| x-vllm-bf16-a230a658a940 | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |

Against p4-vllm-bf16-b90abc471436, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| x-vllm-bf16-a230a658a940 | -1.0 | -3.4 to 1.4 | no | 0.511 | 0.511 | 3.4 | yes | -3.0 to 1.0 | -1.0 | -3.4 to 1.4 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against p4-vllm-bf16-b90abc471436, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| x-vllm-bf16-a230a658a940 | 15.8% | 61.0% | 7.4% | 0.0% / 0.0% | yes | 92.6% | 0.83 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against p4-vllm-bf16-b90abc471436 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| x-vllm-bf16-a230a658a940 | 61.0% | 88.6 (78.9–98.6) | 0.571 | 0.0218 (0.0210–0.0226) | 0.981 | 1.4 | 18.6 | 78.4% | 0 items |

Largest gap between any two runs: 1.0 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.7 | 1.0 | 7.4% | 7.4% | 100.0% | 61.0% | 88.6 | 0.00192 | 13.2 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
