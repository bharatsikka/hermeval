Scores (95% interval from the first pass; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Score range | Spread | Hermetic |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8 to 89.8 | 0.0 | yes |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 500 | 3 | 90.2% | 87.4% to 92.8% | 5.4 | 90.2 to 90.4 | 0.1 | yes |
| 7b-06-vllm-bf16-a74829767935 | 500 | 3 | 89.4% | 86.6% to 92.0% | 5.4 | 89.4 to 89.4 | 0.0 | yes |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 500 | 10 | 90.2% | 87.6% to 92.8% | 5.2 | 89.2 to 90.8 | 0.6 | yes |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 500 | 10 | 88.8% | 86.0% to 91.4% | 5.4 | 88.8 to 88.8 | 0.0 | yes |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 500 | 10 | 90.4% | 87.8% to 93.0% | 5.2 | 90.0 to 91.4 | 0.5 | yes |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 500 | 10 | 90.8% | 88.2% to 93.2% | 5.0 | 90.8 to 90.8 | 0.0 | yes |

Repeatability (repeats of the same seed) and answers:

| Run | Answers changed | Verdicts changed | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 3.8% | 0.2% | – | – | 265.6 | 0.7 | 1.0% | 0.0% |
| 7b-06-vllm-bf16-a74829767935 | 0.0% | 0.0% | – | 0.00000 | 272.5 | 0.0 | 0.8% | 0.0% |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 84.2% | 6.0% | 65.1 | 0.00287 | 271.7 | 11.1 | 1.0% | 0.0% |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 0.0% | 0.0% | – | 0.00000 | 271.9 | 0.0 | 1.2% | 0.0% |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 78.4% | 6.8% | 78.1 | 0.00226 | 272.0 | 9.0 | 1.4% | 0.0% |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 0.0% | 0.0% | – | 0.00000 | 270.4 | 0.0 | 1.2% | 0.0% |

Timing (first token and between tokens: streamed runs only):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second | After the first token |
|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 4.80 | 7.47 | 0.123 | 0.209 | 17.5 | 55.8 | 57.0 |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 9.71 | 15.65 | 0.215 | 0.340 | 34.6 | 28.3 | 29.0 |
| 7b-06-vllm-bf16-a74829767935 | 4.68 | 7.40 | 0.140 | 0.157 | 16.7 | 58.1 | 59.8 |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 10.15 | 15.48 | 2.380 | 5.036 | 256.7 | 26.4 | 34.1 |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 11.28 | 17.39 | 1.193 | 1.900 | 106.2 | 24.0 | 26.8 |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 14.06 | 22.56 | 0.348 | 0.601 | 52.4 | 18.7 | 19.3 |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 15.19 | 24.44 | 0.408 | 0.708 | 54.4 | 17.9 | 18.5 |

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

Against 7b-01-llamacpp-fp16-4ddefc8d150f (first pass of each, same items):

| Run | Difference | 95% interval | McNemar p | Adjusted p | Larger than the baseline interval's width | Answers differ | Verdicts differ | Severe | Kappa |
|---|---|---|---|---|---|---|---|---|---|
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 0.4 | 0.0 to 1.0 | 0.500 | 0.845 | no | 0.8% | 0.4% | no | 0.98 |
| 7b-06-vllm-bf16-a74829767935 | -0.4 | -2.4 to 1.6 | 0.845 | 0.845 | no | 8.0% | 5.2% | yes | 0.72 |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 0.4 | -1.6 to 2.4 | 0.839 | 0.845 | no | 7.8% | 4.8% | no | 0.73 |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | -1.0 | -3.0 to 1.0 | 0.442 | 0.845 | no | 8.6% | 5.4% | yes | 0.72 |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 0.6 | -1.6 to 2.8 | 0.736 | 0.845 | no | 9.2% | 7.0% | yes | 0.61 |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 1.0 | -1.0 to 3.0 | 0.424 | 0.845 | no | 7.2% | 5.0% | no | 0.71 |

Token level, against 7b-01-llamacpp-fp16-4ddefc8d150f:

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | – | – | – | – | – | -0.2 | 1.9 | 97.8% | 0 items |
| 7b-06-vllm-bf16-a74829767935 | – | – | – | – | – | 6.7 | 38.1 | 50.6% | 0 items |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | – | – | – | – | – | 5.9 | 37.6 | 50.6% | 0 items |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | – | – | – | – | – | 6.1 | 38.6 | 49.8% | 0 items |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | – | – | – | – | – | 6.2 | 31.1 | 59.6% | 0 items |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | – | – | – | – | – | 4.5 | 29.7 | 62.2% | 0 items |

Largest gap between any two runs: 2.0 points.

Across all 7 runs (first pass of each, as reference 2 measures):

| Score spread | Score range | Verdicts differ | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|
| 0.7 | 2.0 | 11.0% | – | – | – | 25.0 |

Pass@k over the passes of each run:

| Run | pass@1 | pass@2 | pass@3 |
|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 89.8 | 89.8 | 89.8 |
| 7b-04-llamacpp-fp16-batch8-29e7d1e1c238 | 90.3 | 90.4 | 90.4 |
| 7b-06-vllm-bf16-a74829767935 | 89.4 | 89.4 | 89.4 |
| 7b-07-vllm-bf16-batch32-f8e9b602f85c | 89.9 | 91.1 | – |
| 7b-08-vllm-bf16-batch32-invariant-19f0e963f14d | 88.8 | 88.8 | – |
| 7b-10-sglang-bf16-batch32-d39be6db1e21 | 90.9 | 92.2 | – |
| 7b-11-sglang-bf16-batch32-deterministic-d82695168fe6 | 90.8 | 90.8 | – |
