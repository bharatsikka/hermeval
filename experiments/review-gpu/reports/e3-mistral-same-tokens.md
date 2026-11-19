Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| m4-reference-bf16-67f2be2eb2c3 | 500 | 2 | 56.4% | 52.0% to 60.8% | 8.8 | 56.4% | 52.0 to 60.8 | 56.4 to 56.4 | 0.0 | hermetic |
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | 500 | 3 | 59.6% | 55.2% to 63.8% | 8.6 | 59.6% | 55.2 to 63.8 | 59.6 to 59.6 | 0.0 | hermetic |
| m3-vllm-bf16-d682bfa3108b | 500 | 3 | 57.2% | 52.8% to 61.4% | 8.6 | 57.2% | 52.8 to 61.4 | 57.2 to 57.2 | 0.0 | hermetic |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| m4-reference-bf16-67f2be2eb2c3 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 224.6 | 0.0 | 1.8% | 0.0% |
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 225.7 | 0.0 | 1.4% | 0.0% |
| m3-vllm-bf16-d682bfa3108b | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 226.9 | 0.0 | 1.4% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| m4-reference-bf16-67f2be2eb2c3 | 4.27 | 7.28 | 0.025 | 0.027 | 18.9 | 52.5 | 52.6 | 52.5 |
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | 3.58 | 6.32 | 0.039 | 0.053 | 15.8 | 63.0 | 63.4 | 63.0 |
| m3-vllm-bf16-d682bfa3108b | 3.64 | 6.11 | 0.033 | 0.035 | 15.9 | 62.4 | 62.7 | 62.4 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| m4-reference-bf16-67f2be2eb2c3 | 44844 | 0 items | – | – | – |
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | 44844 | 0 items | b9190-b64739e | mistral-7b-instruct-v0.3 | – |
| m3-vllm-bf16-d682bfa3108b | 44844 | 0 items | vllm-0.33.0-2e15a43b | mistral-7b-instruct-v0.3 | – |

Against m4-reference-bf16-67f2be2eb2c3, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | 3.2 | -0.4 to 6.8 | no | 0.109 | 0.219 | 5.3 | no | 0.2 to 6.2 | 3.2 | -0.4 to 6.8 |
| m3-vllm-bf16-d682bfa3108b | 0.8 | -1.2 to 2.8 | no | 0.572 | 0.572 | 3.0 | yes | -1.0 to 2.6 | 0.8 | -1.2 to 2.8 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against m4-reference-bf16-67f2be2eb2c3, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | 36.0% | 100.0% | 17.6% | 0.0% / 0.0% | yes | 82.4% | 0.64 |
| m3-vllm-bf16-d682bfa3108b | 17.2% | 100.0% | 5.6% | 0.0% / 0.0% | yes | 94.4% | 0.89 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against m4-reference-bf16-67f2be2eb2c3 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| m5-llamacpp-fp16-one-start-token-7242e156e6eb | – | – | – | – | – | 1.1 | 41.9 | 55.6% | 0 items |
| m3-vllm-bf16-d682bfa3108b | 100.0% | 0.0 (0.0–0.0) | 0.000 | – | – | 2.3 | 16.1 | 84.0% | 0 items |

Largest gap between any two runs: 3.2 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 1.7 | 3.2 | 20.8% | 13.9% | 100.0% | – | – | – | 27.7 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
