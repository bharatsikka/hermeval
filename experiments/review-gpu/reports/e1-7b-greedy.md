Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-p0-llamacpp-fp16-b54c06a4ab18 | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8% | 87.0 to 92.4 | 89.8 to 89.8 | 0.0 | hermetic |
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | 500 | 2 | 91.2% | 88.6% to 93.6% | 5.0 | 91.2% | 88.6 to 93.6 | 91.2 to 91.2 | 0.0 | hermetic |
| 7b-p2-sglang-fp16-327fa21bf2b8 | 500 | 3 | 91.4% | 88.8% to 93.8% | 5.0 | 91.4% | 88.8 to 93.8 | 91.4 to 91.4 | 0.0 | hermetic |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | 500 | 3 | 92.0% | 89.6% to 94.4% | 4.8 | 92.0% | 89.6 to 94.4 | 92.0 to 92.0 | 0.0 | hermetic |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | 500 | 2 | 91.0% | 88.4% to 93.4% | 5.0 | 91.0% | 88.4 to 93.4 | 91.0 to 91.0 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): 7b-p1-vllm-fp16-greedy-3a9551f396dd, 7b-p4-vllm-bf16-greedy-f4caba5a9524. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-p0-llamacpp-fp16-b54c06a4ab18 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 269.7 | 0.0 | 2.0% | 0.0% |
| 7b-p2-sglang-fp16-327fa21bf2b8 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 269.5 | 0.0 | 1.6% | 0.0% |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 269.6 | 0.0 | 1.6% | 0.0% |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 271.1 | 0.0 | 1.8% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-p0-llamacpp-fp16-b54c06a4ab18 | 4.26 | 6.74 | 0.038 | 0.052 | 15.9 | 62.6 | 62.9 | 62.6 |
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | 4.18 | 6.65 | 0.034 | 0.040 | 15.4 | 64.6 | 64.9 | 64.6 |
| 7b-p2-sglang-fp16-327fa21bf2b8 | 4.18 | 6.66 | 0.029 | 0.032 | 15.4 | 64.5 | 64.8 | 64.5 |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | 4.30 | 6.83 | 0.038 | 0.051 | 15.9 | 62.8 | 63.1 | 62.8 |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | 4.20 | 6.76 | 0.034 | 0.041 | 15.4 | 64.6 | 64.9 | 64.6 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-p0-llamacpp-fp16-b54c06a4ab18 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | 46328 | 0 items | vllm-0.33.0-b7caf462 | qwen2.5-7b-instruct | – |
| 7b-p2-sglang-fp16-327fa21bf2b8 | 46328 | – | – | qwen2.5-7b-instruct | – |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | 46328 | 0 items | vllm-0.33.0-d15728f9 | qwen2.5-7b-instruct | – |

Against 7b-p0-llamacpp-fp16-b54c06a4ab18, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | 1.4 | -0.8 to 3.6 | no | 0.265 | 0.353 | 3.0 | yes | -0.4 to 3.2 | 1.4 | -0.8 to 3.6 |
| 7b-p2-sglang-fp16-327fa21bf2b8 | 1.6 | -0.2 to 3.6 | no | 0.152 | 0.303 | 2.7 | yes | 0.0 to 3.2 | 1.6 | -0.2 to 3.6 |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | 2.2 | 0.2 to 4.4 | yes | 0.061 | 0.246 | 3.0 | yes | 0.4 to 4.0 | 2.2 | 0.2 to 4.4 |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | 1.2 | -0.8 to 3.4 | no | 0.362 | 0.362 | 3.1 | yes | -0.6 to 3.0 | 1.2 | -0.8 to 3.4 |

Adjusted p: Benjamini-Hochberg over the 4 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against 7b-p0-llamacpp-fp16-b54c06a4ab18, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | 7.6% | 95.2% | 5.8% | 0.0% / 0.0% | yes | 94.2% | 0.66 |
| 7b-p2-sglang-fp16-327fa21bf2b8 | 6.8% | 95.4% | 4.8% | 0.0% / 0.0% | no | 95.2% | 0.72 |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | 7.4% | 95.0% | 5.8% | 0.0% / 0.0% | yes | 94.2% | 0.65 |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | 8.2% | 95.8% | 6.0% | 0.0% / 0.0% | yes | 94.0% | 0.65 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-p0-llamacpp-fp16-b54c06a4ab18 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-p1-vllm-fp16-greedy-3a9551f396dd | – | – | – | – | – | 3.9 | 29.9 | 61.4% | 0 items |
| 7b-p2-sglang-fp16-327fa21bf2b8 | – | – | – | – | – | 3.7 | 30.2 | 61.2% | 0 items |
| 7b-p3-llamacpp-bf16-7d0079a5eab9 | – | – | – | – | – | 3.8 | 30.6 | 60.6% | 0 items |
| 7b-p4-vllm-bf16-greedy-f4caba5a9524 | – | – | – | – | – | 5.3 | 31.4 | 59.4% | 0 items |

Largest gap between any two runs: 2.2 points.

Across all 5 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.8 | 2.2 | 7.8% | 3.7% | 100.0% | – | – | – | 17.1 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
