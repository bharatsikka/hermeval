Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| d2-ollama-fp16-e9324364f88e | 300 | 2 | 86.0% | 82.0% to 90.0% | 8.0 | 86.0% | 82.0 to 90.0 | 86.0 to 86.0 | 0.0 | hermetic |
| d3-ollama-fp16-default-penalty-2319361dd2d7 | 300 | 2 | 82.3% | 78.0% to 86.7% | 8.7 | 82.3% | 78.0 to 86.7 | 82.3 to 82.3 | 0.0 | verified |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| d2-ollama-fp16-e9324364f88e | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 466.1 | 0.0 | 0.0% | 0.0% |
| d3-ollama-fp16-default-penalty-2319361dd2d7 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 486.7 | 0.0 | 0.0% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| d2-ollama-fp16-e9324364f88e | 12.60 | 16.84 | 4.488 | 6.923 | 16.3 | 38.6 | 61.2 | 38.6 |
| d3-ollama-fp16-default-penalty-2319361dd2d7 | 12.05 | 16.46 | 4.123 | 4.394 | 16.6 | 40.0 | 60.3 | 40.0 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| d2-ollama-fp16-e9324364f88e | 25690 | – | – | deepseek-r1-distill-qwen-7b | – |
| d3-ollama-fp16-default-penalty-2319361dd2d7 | 25690 | – | – | deepseek-r1-distill-qwen-7b-default-penalty | – |

Against d2-ollama-fp16-e9324364f88e, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| d3-ollama-fp16-default-penalty-2319361dd2d7 | -3.7 | -7.7 to 0.3 | no | 0.108 | 0.108 | 5.8 | no | -7.0 to -0.3 | -3.7 | -7.7 to 0.3 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against d2-ollama-fp16-e9324364f88e, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| d3-ollama-fp16-default-penalty-2319361dd2d7 | 17.0% | 100.0% | 13.0% | 0.0% / 0.0% | yes | 87.0% | 0.51 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against d2-ollama-fp16-e9324364f88e (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| d3-ollama-fp16-default-penalty-2319361dd2d7 | 100.0% | 12.1 (11.2–13.1) | 0.026 | 0.0000 (0.0000–0.0000) | 1.000 | 20.6 | 66.5 | 31.7% | 0 items |

Largest gap between any two runs: 3.7 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 2.6 | 3.7 | 13.0% | 13.0% | 100.0% | 100.0% | 12.1 | 0.00000 | 47.0 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
