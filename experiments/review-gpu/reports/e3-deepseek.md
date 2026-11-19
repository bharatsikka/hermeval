Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| d1-llamacpp-fp16-13555cf6b3c9 | 300 | 2 | 86.0% | 82.0% to 90.0% | 8.0 | 86.0% | 82.0 to 90.0 | 86.0 to 86.0 | 0.0 | hermetic |
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | 300 | 2 | 88.7% | 85.0% to 92.3% | 7.3 | 88.7% | 85.0 to 92.3 | 88.7 to 88.7 | 0.0 | hermetic |
| d2-ollama-fp16-e9324364f88e | 300 | 2 | 86.0% | 82.0% to 90.0% | 8.0 | 86.0% | 82.0 to 90.0 | 86.0 to 86.0 | 0.0 | hermetic |
| d4-vllm-bf16-541415e52f43 | 300 | 2 | 88.0% | 84.3% to 91.7% | 7.3 | 88.0% | 84.3 to 91.7 | 88.0 to 88.0 | 0.0 | hermetic |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| d1-llamacpp-fp16-13555cf6b3c9 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 466.1 | 0.0 | 0.0% | 0.0% |
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 495.8 | 0.0 | 0.0% | 0.0% |
| d2-ollama-fp16-e9324364f88e | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 466.1 | 0.0 | 0.0% | 0.0% |
| d4-vllm-bf16-541415e52f43 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 527.5 | 0.0 | 0.7% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| d1-llamacpp-fp16-13555cf6b3c9 | 7.33 | 11.22 | 0.037 | 0.044 | 15.7 | 63.6 | 63.8 | 63.6 |
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | 7.82 | 11.20 | 0.037 | 0.044 | 15.7 | 63.4 | 63.7 | 63.4 |
| d2-ollama-fp16-e9324364f88e | 12.60 | 16.84 | 4.488 | 6.923 | 16.3 | 38.6 | 61.2 | 38.6 |
| d4-vllm-bf16-541415e52f43 | 8.39 | 11.75 | 0.031 | 0.033 | 15.9 | 62.9 | 63.1 | 62.9 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| d1-llamacpp-fp16-13555cf6b3c9 | 25690 | 0 items | b9190-b64739e | deepseek-r1-distill-qwen-7b | – |
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | 25390 | 0 items | b9190-b64739e | deepseek-r1-distill-qwen-7b | – |
| d2-ollama-fp16-e9324364f88e | 25690 | – | – | deepseek-r1-distill-qwen-7b | – |
| d4-vllm-bf16-541415e52f43 | 25390 | 0 items | vllm-0.33.0-8b799ace | deepseek-r1-distill-qwen-7b | – |

Against d1-llamacpp-fp16-13555cf6b3c9, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | 2.7 | -0.3 to 5.7 | no | 0.115 | 0.315 | 4.2 | no | 0.3 to 5.0 | 2.7 | -0.3 to 5.7 |
| d2-ollama-fp16-e9324364f88e | 0.0 | 0.0 to 0.0 | no | 1.000 | 1.000 | – | yes | 0.0 to 0.0 | 0.0 | 0.0 to 0.0 |
| d4-vllm-bf16-541415e52f43 | 2.0 | -0.7 to 4.7 | no | 0.210 | 0.315 | 3.7 | yes | -0.3 to 4.0 | 2.0 | -0.7 to 4.7 |

Adjusted p: Benjamini-Hochberg over the 3 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against d1-llamacpp-fp16-13555cf6b3c9, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | 9.7% | 93.0% | 6.7% | 0.0% / 0.0% | yes | 93.3% | 0.70 |
| d2-ollama-fp16-e9324364f88e | 0.0% | 0.0% | 0.0% | 0.0% / 0.0% | no | 100.0% | 1.00 |
| d4-vllm-bf16-541415e52f43 | 9.0% | 94.7% | 5.3% | 0.0% / 0.0% | yes | 94.7% | 0.76 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against d1-llamacpp-fp16-13555cf6b3c9 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| d5-llamacpp-fp16-one-start-token-7d3334f2f391 | – | – | – | – | – | 29.8 | 74.3 | 47.3% | 300 items |
| d2-ollama-fp16-e9324364f88e | – | – | – | – | – | 0.0 | 0.0 | 100.0% | 0 items |
| d4-vllm-bf16-541415e52f43 | – | – | – | – | – | 61.4 | 111.5 | 44.3% | 300 items |

Largest gap between any two runs: 2.7 points.

Across all 4 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 1.4 | 2.7 | 7.3% | 4.4% | 100.0% | – | – | – | 64.2 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
