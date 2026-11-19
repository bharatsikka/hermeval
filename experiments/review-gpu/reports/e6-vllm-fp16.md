Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| p1-vllm-fp16-fc84203a8490 | 500 | 3 | 66.2% | 62.0% to 70.4% | 8.4 | 66.2% | 62.0 to 70.4 | 66.2 to 66.2 | 0.0 | hermetic |
| x-vllm-fp16-c8a1652ab74b | 500 | 2 | 66.6% | 62.4% to 70.8% | 8.4 | 66.6% | 62.4 to 70.8 | 66.6 to 66.6 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): x-vllm-fp16-c8a1652ab74b. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p1-vllm-fp16-fc84203a8490 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 284.9 | 0.0 | 4.0% | 0.0% |
| x-vllm-fp16-c8a1652ab74b | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 285.5 | 0.0 | 3.8% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| p1-vllm-fp16-fc84203a8490 | 1.25 | 2.13 | 0.023 | 0.024 | 4.3 | 228.0 | 231.4 | 228.0 |
| x-vllm-fp16-c8a1652ab74b | 2.07 | 3.52 | 0.036 | 0.046 | 7.1 | 138.1 | 140.1 | 138.1 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| p1-vllm-fp16-fc84203a8490 | 46328 | 0 items | vllm-0.33.0-093de959 | qwen2.5-1.5b-instruct | – |
| x-vllm-fp16-c8a1652ab74b | 46328 | 0 items | vllm-0.33.0-093de959 | qwen2.5-1.5b-instruct | – |

Against p1-vllm-fp16-fc84203a8490, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| x-vllm-fp16-c8a1652ab74b | 0.4 | -0.6 to 1.4 | no | 0.688 | 0.688 | 1.4 | yes | -0.4 to 1.2 | 0.4 | -0.6 to 1.4 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against p1-vllm-fp16-fc84203a8490, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| x-vllm-fp16-c8a1652ab74b | 4.0% | 12.6% | 1.2% | 0.0% / 0.0% | no | 98.8% | 0.97 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against p1-vllm-fp16-fc84203a8490 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| x-vllm-fp16-c8a1652ab74b | 12.6% | 118.3 (93.0–146.1) | 0.920 | 0.0027 (0.0026–0.0028) | 0.997 | 0.6 | 2.7 | 96.6% | 0 items |

Largest gap between any two runs: 0.4 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.3 | 0.4 | 1.2% | 1.2% | 100.0% | 12.6% | 118.3 | 0.00025 | 1.9 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
