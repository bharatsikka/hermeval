Scores (95% interval from the first pass; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Score range | Spread | Hermetic |
|---|---|---|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | 50 | 1 | 90.0% | 82.0% to 98.0% | 16.0 | 90.0 to 90.0 | – | yes |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 50 | 1 | 84.0% | 74.0% to 94.0% | 20.0 | 84.0 to 84.0 | – | yes |

Repeatability (repeats of the same seed) and answers:

| Run | Answers changed | Verdicts changed | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | – | – | – | – | 279.9 | – | 0.0% | 0.0% |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | – | – | – | – | 295.3 | – | 2.0% | 0.0% |

Timing (first token and between tokens: streamed runs only):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second | After the first token |
|---|---|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | 37.10 | 52.97 | 0.307 | 0.409 | 131.9 | 7.5 | 7.6 |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 5.08 | 7.58 | 0.172 | 0.167 | 16.8 | 58.1 | 60.5 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a | 4586 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 4586 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |

Against 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a (first pass of each, same items):

| Run | Difference | 95% interval | McNemar p | Adjusted p | Larger than the baseline interval's width | Answers differ | Verdicts differ | Severe | Kappa |
|---|---|---|---|---|---|---|---|---|---|
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | -6.0 | -14.0 to 0.0 | 0.250 | 0.250 | no | 8.0% | 6.0% | yes | 0.74 |

Token level, against 7b-01b-llamacpp-fp16-tokens-40772e0b7c5a:

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-06b-vllm-bf16-tokens-a1302ee1b15e | 100.0% | 22.9 | 0.093 | 0.0687 | 0.910 | 15.4 | 41.1 | 46.0% | 0 items |

Largest gap between any two runs: 6.0 points.

Across all 2 runs (first pass of each, as reference 2 measures):

| Score spread | Score range | Verdicts differ | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|
| 4.2 | 6.0 | 6.0% | 100.0% | 22.9 | 0.01068 | 29.0 |
