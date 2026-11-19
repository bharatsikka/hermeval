Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| r1-reference-fp32-b664a7219923 | 500 | 2 | 70.8% | 66.8% to 74.8% | 8.0 | 70.8% | 66.8 to 74.8 | 70.8 to 70.8 | 0.0 | hermetic |
| x-reference-fp32-46a091c89a83 | 500 | 2 | 70.8% | 66.8% to 74.8% | 8.0 | 70.8% | 66.8 to 74.8 | 70.8 to 70.8 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): x-reference-fp32-46a091c89a83. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r1-reference-fp32-b664a7219923 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 277.5 | 0.0 | 3.8% | 0.0% |
| x-reference-fp32-46a091c89a83 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 277.5 | 0.0 | 3.8% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| r1-reference-fp32-b664a7219923 | 7.10 | 11.97 | 0.044 | 0.046 | 25.7 | 38.6 | 38.7 | 38.6 |
| x-reference-fp32-46a091c89a83 | 6.31 | 10.43 | 0.038 | 0.046 | 22.4 | 44.3 | 44.3 | 44.3 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| r1-reference-fp32-b664a7219923 | 46328 | 0 items | – | – | – |
| x-reference-fp32-46a091c89a83 | 46328 | 0 items | – | – | – |

Against r1-reference-fp32-b664a7219923, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| x-reference-fp32-46a091c89a83 | 0.0 | 0.0 to 0.0 | no | 1.000 | 1.000 | – | yes | 0.0 to 0.0 | 0.0 | 0.0 to 0.0 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against r1-reference-fp32-b664a7219923, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| x-reference-fp32-46a091c89a83 | 0.0% | 0.0% | 0.0% | 0.0% / 0.0% | no | 100.0% | 1.00 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against r1-reference-fp32-b664a7219923 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| x-reference-fp32-46a091c89a83 | 0.0% | – | 1.000 | 0.0000 (0.0000–0.0000) | 1.000 | 0.0 | 0.0 | 100.0% | 0 items |

Largest gap between any two runs: 0.0 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.0 | 0.0 | 0.0% | 0.0% | – | 0.0% | – | 0.00000 | 0.0 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
