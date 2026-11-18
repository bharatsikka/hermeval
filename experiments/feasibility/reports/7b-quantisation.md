Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8% | 87.0 to 92.4 | 89.8 to 89.8 | 0.0 | inputs verified (0.3) |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 500 | 1 | 90.4% | 87.8% to 93.0% | 5.2 | 90.4% | 87.8 to 93.0 | 90.4 to 90.4 | – | inputs verified (0.3) |
| 7b-03-llamacpp-q4-836bbba84eb6 | 500 | 1 | 89.0% | 86.2% to 91.6% | 5.4 | 89.0% | 86.2 to 91.6 | 89.0 to 89.0 | – | inputs verified (0.3) |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | – | – | – | – | – | – | – | 263.9 | – | 1.0% | 0.0% |
| 7b-03-llamacpp-q4-836bbba84eb6 | – | – | – | – | – | – | – | 270.0 | – | 1.8% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 4.80 | 7.47 | 0.123 | 0.209 | 17.5 | 55.8 | 57.0 | – |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 3.00 | 4.78 | 0.151 | 0.207 | 10.8 | 88.0 | 92.3 | – |
| 7b-03-llamacpp-q4-836bbba84eb6 | 2.19 | 3.44 | 0.152 | 0.187 | 7.6 | 123.4 | 132.1 | – |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-03-llamacpp-q4-836bbba84eb6 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |

Against 7b-01-llamacpp-fp16-4ddefc8d150f, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 0.6 | -0.6 to 1.8 | no | 0.508 | 0.597 | 1.7 | 0.6 | -0.6 to 1.8 |
| 7b-03-llamacpp-q4-836bbba84eb6 | -0.8 | -3.0 to 1.4 | no | 0.597 | 0.597 | 3.2 | -0.8 | -3.0 to 1.4 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; `--margin` tests equivalence.

Against 7b-01-llamacpp-fp16-4ddefc8d150f, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 3.2% | 46.8% | 1.8% | 0.0% / – | no | 98.2% | 0.90 |
| 7b-03-llamacpp-q4-836bbba84eb6 | 9.0% | 96.6% | 6.4% | 0.0% / – | yes | 93.6% | 0.66 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-01-llamacpp-fp16-4ddefc8d150f (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-02-llamacpp-q8-f6f3a3ec9909 | – | – | – | – | – | -1.9 | 9.7 | 88.2% | 0 items |
| 7b-03-llamacpp-q4-836bbba84eb6 | – | – | – | – | – | 4.2 | 29.3 | 62.6% | 0 items |

Largest gap between any two runs: 1.4 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.7 | 1.4 | 7.0% | 4.7% | 100.0% | – | – | – | 18.8 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
