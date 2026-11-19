Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 500 | 3 | 71.4% | 67.4% to 75.2% | 7.8 | 71.4% | 67.4 to 75.2 | 71.4 to 71.4 | 0.0 | hermetic |
| f2-system-no-step-d5fe3d045987 | 500 | 2 | 66.4% | 62.2% to 70.4% | 8.2 | 66.4% | 62.2 to 70.4 | 66.4 to 66.4 | 0.0 | hermetic |
| f3-user-step-84187d6fd60d | 500 | 2 | 72.8% | 69.0% to 76.6% | 7.6 | 72.8% | 69.0 to 76.6 | 72.8 to 72.8 | 0.0 | hermetic |
| f4-user-no-step-548abfcffec2 | 500 | 2 | 63.0% | 58.8% to 67.2% | 8.4 | 63.0% | 58.8 to 67.2 | 63.0 to 63.0 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): f2-system-no-step-d5fe3d045987, f3-user-step-84187d6fd60d, f4-user-no-step-548abfcffec2. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 275.5 | 0.0 | 2.4% | 0.0% |
| f2-system-no-step-d5fe3d045987 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 242.3 | 0.0 | 1.6% | 0.0% |
| f3-user-step-84187d6fd60d | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 278.2 | 0.0 | 2.6% | 0.0% |
| f4-user-no-step-548abfcffec2 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 225.6 | 0.0 | 1.4% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 1.19 | 1.90 | 0.016 | 0.023 | 4.3 | 231.8 | 234.2 | 231.8 |
| f2-system-no-step-d5fe3d045987 | 1.03 | 1.83 | 0.018 | 0.026 | 4.2 | 234.7 | 236.7 | 234.7 |
| f3-user-step-84187d6fd60d | 1.19 | 1.97 | 0.022 | 0.030 | 4.2 | 234.3 | 237.9 | 234.3 |
| f4-user-no-step-548abfcffec2 | 0.97 | 1.76 | 0.020 | 0.028 | 4.2 | 233.8 | 236.5 | 233.8 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 46328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |
| f2-system-no-step-d5fe3d045987 | 42328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |
| f3-user-step-84187d6fd60d | 54328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |
| f4-user-no-step-548abfcffec2 | 50328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |

Against p0-llamacpp-fp16-addb019503a2, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| f2-system-no-step-d5fe3d045987 | -5.0 | -8.6 to -1.4 | yes | 0.010 | 0.015 | 5.2 | no | -8.0 to -2.0 | -5.0 | -8.6 to -1.4 |
| f3-user-step-84187d6fd60d | 1.4 | -2.2 to 5.0 | no | 0.520 | 0.520 | 5.2 | yes | -1.6 to 4.4 | 1.4 | -2.2 to 5.0 |
| f4-user-no-step-548abfcffec2 | -8.4 | -12.4 to -4.4 | yes | 0.000 | 0.000 | 5.8 | no | -11.8 to -5.0 | -8.4 | -12.4 to -4.4 |

Adjusted p: Benjamini-Hochberg over the 3 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against p0-llamacpp-fp16-addb019503a2, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| f2-system-no-step-d5fe3d045987 | 30.6% | 98.4% | 17.4% | 0.0% / 0.0% | yes | 82.6% | 0.60 |
| f3-user-step-84187d6fd60d | 28.2% | 98.6% | 17.4% | 0.0% / 0.0% | yes | 82.6% | 0.57 |
| f4-user-no-step-548abfcffec2 | 34.8% | 99.0% | 21.6% | 0.0% / 0.0% | yes | 78.4% | 0.51 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against p0-llamacpp-fp16-addb019503a2 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| f2-system-no-step-d5fe3d045987 | – | – | – | – | – | -33.2 | 71.0 | 33.4% | 500 items |
| f3-user-step-84187d6fd60d | – | – | – | – | – | 2.7 | 56.0 | 37.0% | 500 items |
| f4-user-no-step-548abfcffec2 | – | – | – | – | – | -49.9 | 87.9 | 29.0% | 500 items |

Largest gap between any two runs: 9.8 points.

Across all 4 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 4.5 | 9.8 | 36.4% | 20.1% | 100.0% | – | – | – | 63.3 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
