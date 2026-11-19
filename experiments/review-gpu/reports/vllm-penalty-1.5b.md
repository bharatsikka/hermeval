Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| e1-precision/p4-vllm-bf16-b90abc471436 | 500 | 3 | 68.8% | 64.6% to 73.0% | 8.4 | 68.8% | 64.6 to 73.0 | 68.8 to 68.8 | 0.0 | reproduced |
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 500 | 3 | 68.8% | 64.6% to 73.0% | 8.4 | 68.8% | 64.6 to 73.0 | 68.8 to 68.8 | 0.0 | reproduced |
| p4-vllm-bf16-greedy-1146f5980db9 | 500 | 2 | 72.4% | 68.4% to 76.2% | 7.8 | 72.4% | 68.4 to 76.2 | 72.4 to 72.4 | 0.0 | hermetic |

e1-precision/p4-vllm-bf16-b90abc471436 is reproduced: the same spec on another machine (control-e1-precision/p4-vllm-bf16-b90abc471436) gave byte-identical answers. Hardware: NVIDIA GeForce RTX 4090 driver 595.112.07; AMD EPYC 7352 24-Core Processor; 252 GiB; control-e1-precision/p4-vllm-bf16-b90abc471436: NVIDIA GeForce RTX 4090 driver 595.112.07; AMD EPYC 7452 32-Core Processor; 1008 GiB.

control-e1-precision/p4-vllm-bf16-b90abc471436 is reproduced: the same spec on another machine (e1-precision/p4-vllm-bf16-b90abc471436) gave byte-identical answers. Hardware: NVIDIA GeForce RTX 4090 driver 595.112.07; AMD EPYC 7452 32-Core Processor; 1008 GiB; e1-precision/p4-vllm-bf16-b90abc471436: NVIDIA GeForce RTX 4090 driver 595.112.07; AMD EPYC 7352 24-Core Processor; 252 GiB.

Different hardware from the baseline (GPU, driver or processor): control-e1-precision/p4-vllm-bf16-b90abc471436, p4-vllm-bf16-greedy-1146f5980db9. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| e1-precision/p4-vllm-bf16-b90abc471436 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 281.3 | 0.0 | 3.8% | 0.0% |
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 281.3 | 0.0 | 3.8% | 0.0% |
| p4-vllm-bf16-greedy-1146f5980db9 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 275.7 | 0.0 | 2.8% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| e1-precision/p4-vllm-bf16-b90abc471436 | 1.24 | 2.13 | 0.023 | 0.024 | 4.3 | 227.4 | 230.9 | 227.4 |
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 1.22 | 2.11 | 0.027 | 0.031 | 4.3 | 230.9 | 235.2 | 230.9 |
| p4-vllm-bf16-greedy-1146f5980db9 | 1.19 | 2.04 | 0.025 | 0.029 | 4.2 | 232.4 | 236.7 | 232.4 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| e1-precision/p4-vllm-bf16-b90abc471436 | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 46328 | 0 items | vllm-0.33.0-7cacf8fc | qwen2.5-1.5b-instruct | – |
| p4-vllm-bf16-greedy-1146f5980db9 | 46328 | 0 items | vllm-0.33.0-89994c5f | qwen2.5-1.5b-instruct | – |

Against e1-precision/p4-vllm-bf16-b90abc471436, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 0.0 | 0.0 to 0.0 | no | 1.000 | 1.000 | – | yes | 0.0 to 0.0 | 0.0 | 0.0 to 0.0 |
| p4-vllm-bf16-greedy-1146f5980db9 | 3.6 | 0.0 to 7.2 | no | 0.063 | 0.126 | 5.1 | no | 0.6 to 6.6 | 3.6 | 0.0 to 7.2 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against e1-precision/p4-vllm-bf16-b90abc471436, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 0.0% | 0.0% | 0.0% | 0.0% / 0.0% | no | 100.0% | 1.00 |
| p4-vllm-bf16-greedy-1146f5980db9 | 30.6% | 100.0% | 16.8% | 0.0% / 0.0% | yes | 83.2% | 0.60 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against e1-precision/p4-vllm-bf16-b90abc471436 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| control-e1-precision/p4-vllm-bf16-b90abc471436 | 0.0% | – | 1.000 | 0.0000 (0.0000–0.0000) | 1.000 | 0.0 | 0.0 | 100.0% | 0 items |
| p4-vllm-bf16-greedy-1146f5980db9 | 100.0% | 13.4 (12.2–14.5) | 0.050 | 0.0000 (0.0000–0.0000) | 1.000 | -5.7 | 56.0 | 36.8% | 0 items |

Largest gap between any two runs: 3.6 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 2.1 | 3.6 | 16.8% | 11.2% | 100.0% | 100.0% | 13.4 | 0.00000 | 32.3 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
