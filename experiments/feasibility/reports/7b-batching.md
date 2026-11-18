Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8% | 87.0 to 92.4 | 89.8 to 89.8 | 0.0 | inputs verified (0.3) |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 500 | 3 | 90.2% | 87.4% to 92.8% | 5.4 | 90.3% | 87.7 to 92.8 | 90.2 to 90.4 | 0.1 | inputs verified (0.3) |
| 7b-06-vllm-bf16-a74829767935 | 500 | 3 | 89.4% | 86.6% to 92.0% | 5.4 | 89.4% | 86.6 to 92.0 | 89.4 to 89.4 | 0.0 | inputs verified (0.3) |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 500 | 10 | 90.2% | 87.6% to 92.8% | 5.2 | 89.9% | 87.4 to 92.3 | 89.2 to 90.8 | 0.6 | inputs verified (0.3) |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 500 | 10 | 88.8% | 86.0% to 91.4% | 5.4 | 88.8% | 86.0 to 91.4 | 88.8 to 88.8 | 0.0 | inputs verified (0.3) |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 500 | 10 | 90.4% | 87.8% to 93.0% | 5.2 | 90.9% | 88.5 to 93.2 | 90.0 to 91.4 | 0.5 | inputs verified (0.3) |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 500 | 10 | 90.8% | 88.2% to 93.2% | 5.0 | 90.8% | 88.2 to 93.2 | 90.8 to 90.8 | 0.0 | inputs verified (0.3) |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 3 | 3.8% | 0.2% | 2.5% | 0.1% | – | – | 265.6 | 0.7 | 1.0% | 0.0% |
| 7b-06-vllm-bf16-a74829767935 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 272.5 | 0.0 | 0.8% | 0.0% |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 10 | 84.2% | 6.0% | 53.0% | 2.3% | 65.1 | 0.00287 | 271.7 | 11.1 | 1.0% | 0.0% |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 10 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 271.9 | 0.0 | 1.2% | 0.0% |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 10 | 78.4% | 6.8% | 45.8% | 2.5% | 78.1 | 0.00226 | 272.0 | 9.0 | 1.4% | 0.0% |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 10 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 270.4 | 0.0 | 1.2% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 4.80 | 7.47 | 0.123 | 0.209 | 17.5 | 55.8 | 57.0 | – |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 9.71 | 15.65 | 0.215 | 0.340 | 34.6 | 28.3 | 29.0 | – |
| 7b-06-vllm-bf16-a74829767935 | 4.68 | 7.40 | 0.140 | 0.157 | 16.7 | 58.1 | 59.8 | – |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 10.15 | 15.48 | 2.380 | 5.036 | 256.7 | 26.4 | 34.1 | – |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 11.28 | 17.39 | 1.193 | 1.900 | 106.2 | 24.0 | 26.8 | – |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 14.06 | 22.56 | 0.348 | 0.601 | 52.4 | 18.7 | 19.3 | – |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 15.19 | 24.44 | 0.408 | 0.708 | 54.4 | 17.9 | 18.5 | – |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-06-vllm-bf16-a74829767935 | 46328 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 46328 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 46328 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 46328 | – | – | qwen2.5-7b-instruct | – |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 46328 | – | – | qwen2.5-7b-instruct | – |

Against 7b-01-llamacpp-fp16-4ddefc8d150f, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 0.4 | 0.0 to 1.0 | no | 0.500 | 0.845 | 0.8 | 0.5 | 0.0 to 1.2 |
| 7b-06-vllm-bf16-a74829767935 | -0.4 | -2.4 to 1.6 | no | 0.845 | 0.845 | 2.9 | -0.4 | -2.4 to 1.6 |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 0.4 | -1.6 to 2.4 | no | 0.839 | 0.845 | 2.7 | 0.1 | -1.7 to 2.0 |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | -1.0 | -3.0 to 1.0 | no | 0.442 | 0.845 | 2.9 | -1.0 | -3.0 to 1.0 |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 0.6 | -1.6 to 2.8 | no | 0.736 | 0.845 | 3.3 | 1.1 | -0.8 to 3.0 |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 1.0 | -1.0 to 3.0 | no | 0.424 | 0.845 | 2.8 | 1.0 | -1.0 to 3.0 |

Adjusted p: Benjamini-Hochberg over the 6 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; `--margin` tests equivalence.

Against 7b-01-llamacpp-fp16-4ddefc8d150f, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 0.8% | 10.0% | 0.4% | 0.0% / 0.1% | no | 99.6% | 0.98 |
| 7b-06-vllm-bf16-a74829767935 | 8.0% | 99.8% | 5.2% | 0.0% / 0.0% | yes | 94.8% | 0.72 |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 7.8% | 99.6% | 4.8% | 0.0% / 2.3% | no | 95.2% | 0.73 |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 8.6% | 99.8% | 5.4% | 0.0% / 0.0% | yes | 94.6% | 0.72 |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 9.2% | 95.2% | 7.0% | 0.0% / 2.5% | yes | 93.0% | 0.61 |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 7.2% | 95.8% | 5.0% | 0.0% / 0.0% | no | 95.0% | 0.71 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-01-llamacpp-fp16-4ddefc8d150f (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | – | – | – | – | – | -0.2 | 1.9 | 97.8% | 0 items |
| 7b-06-vllm-bf16-a74829767935 | – | – | – | – | – | 6.7 | 38.1 | 50.6% | 0 items |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | – | – | – | – | – | 5.9 | 37.6 | 50.6% | 0 items |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | – | – | – | – | – | 6.1 | 38.6 | 49.8% | 0 items |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | – | – | – | – | – | 6.2 | 31.1 | 59.6% | 0 items |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | – | – | – | – | – | 4.5 | 29.7 | 62.2% | 0 items |

Largest gap between any two runs: 2.0 points.

Across all 7 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.7 | 2.0 | 11.0% | 4.8% | 84.8% | – | – | – | 25.0 |

Pass@k over the passes of each run:

| Run | pass@1 | pass@2 | pass@3 |
|---|---|---|---|
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 90.3 | 90.4 | 90.4 |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 89.9 | 91.1 | – |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 90.9 | 92.2 | – |

At temperature 0 (7b-04-llamacpp-fp16-batch8-29e7d1e1c238, 7b-07-vllm-bf16-batch32-f8e9b602f85c, 7b-10-sglang-bf16-batch32-d39be6db1e21), pass@k above 1 counts answers that change between passes: it measures nondeterminism, not ability.

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
