Scores (95% interval from the first pass; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Score range | Spread | Hermetic |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8 to 89.8 | 0.0 | yes |
| 7b-05-ollama-fp16-88302f1628bc | 500 | 1 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8 to 89.8 | – | yes |
| 7b-06-vllm-bf16-a74829767935 | 500 | 3 | 89.4% | 86.6% to 92.0% | 5.4 | 89.4 to 89.4 | 0.0 | yes |
| 7b-09-sglang-bf16-ecd429f05a23 | 500 | 1 | 90.2% | 87.6% to 92.8% | 5.2 | 90.2 to 90.2 | – | yes |

Repeatability (repeats of the same seed) and answers:

| Run | Answers changed | Verdicts changed | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-05-ollama-fp16-88302f1628bc | – | – | – | – | 265.8 | – | 0.8% | 0.0% |
| 7b-06-vllm-bf16-a74829767935 | 0.0% | 0.0% | – | 0.00000 | 272.5 | 0.0 | 0.8% | 0.0% |
| 7b-09-sglang-bf16-ecd429f05a23 | – | – | – | – | 272.1 | – | 1.6% | 0.0% |

Timing (first token and between tokens: streamed runs only):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second | After the first token |
|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 4.80 | 7.47 | 0.123 | 0.209 | 17.5 | 55.8 | 57.0 |
| 7b-05-ollama-fp16-88302f1628bc | 35.05 | 39.08 | 28.419 | 29.460 | 25.0 | 7.6 | 39.9 |
| 7b-06-vllm-bf16-a74829767935 | 4.68 | 7.40 | 0.140 | 0.157 | 16.7 | 58.1 | 59.8 |
| 7b-09-sglang-bf16-ecd429f05a23 | 4.61 | 7.32 | 0.157 | 0.181 | 16.4 | 59.0 | 60.9 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-05-ollama-fp16-88302f1628bc | 46328 | – | – | qwen2.5-7b-instruct | – |
| 7b-06-vllm-bf16-a74829767935 | 46328 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |
| 7b-09-sglang-bf16-ecd429f05a23 | 46328 | – | – | qwen2.5-7b-instruct | – |

Against 7b-01-llamacpp-fp16-4ddefc8d150f (first pass of each, same items):

| Run | Difference | 95% interval | McNemar p | Adjusted p | Larger than the baseline interval's width | Answers differ | Verdicts differ | Severe | Kappa |
|---|---|---|---|---|---|---|---|---|---|
| 7b-05-ollama-fp16-88302f1628bc | 0.0 | 0.0 to 0.0 | 1.000 | 1.000 | no | 0.0% | 0.0% | no | 1.00 |
| 7b-06-vllm-bf16-a74829767935 | -0.4 | -2.4 to 1.6 | 0.845 | 1.000 | no | 8.0% | 5.2% | yes | 0.72 |
| 7b-09-sglang-bf16-ecd429f05a23 | 0.4 | -1.8 to 2.6 | 0.860 | 1.000 | no | 8.8% | 6.4% | yes | 0.64 |

Token level, against 7b-01-llamacpp-fp16-4ddefc8d150f:

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-05-ollama-fp16-88302f1628bc | – | – | – | – | – | 0.0 | 0.0 | 100.0% | 0 items |
| 7b-06-vllm-bf16-a74829767935 | – | – | – | – | – | 6.7 | 38.1 | 50.6% | 0 items |
| 7b-09-sglang-bf16-ecd429f05a23 | – | – | – | – | – | 6.3 | 31.2 | 59.8% | 0 items |

Largest gap between any two runs: 0.8 points.

Across all 4 runs (first pass of each, as reference 2 measures):

| Score spread | Score range | Verdicts differ | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|
| 0.3 | 0.8 | 9.0% | – | – | – | 24.7 |

Pass@k over the passes of each run:

| Run | pass@1 | pass@2 | pass@3 |
|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 89.8 | 89.8 | 89.8 |
| 7b-06-vllm-bf16-a74829767935 | 89.4 | 89.4 | 89.4 |
