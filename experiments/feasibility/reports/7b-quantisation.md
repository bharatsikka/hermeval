Scores (95% interval from the first pass; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Score range | Spread | Hermetic |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8 to 89.8 | 0.0 | yes |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 500 | 1 | 90.4% | 87.8% to 93.0% | 5.2 | 90.4 to 90.4 | – | yes |
| 7b-03-llamacpp-q4-836bbba84eb6 | 500 | 1 | 89.0% | 86.2% to 91.6% | 5.4 | 89.0 to 89.0 | – | yes |

Repeatability (repeats of the same seed) and answers:

| Run | Answers changed | Verdicts changed | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | – | – | – | – | 263.9 | – | 1.0% | 0.0% |
| 7b-03-llamacpp-q4-836bbba84eb6 | – | – | – | – | 270.0 | – | 1.8% | 0.0% |

Timing (first token and between tokens: streamed runs only):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second | After the first token |
|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 4.80 | 7.47 | 0.123 | 0.209 | 17.5 | 55.8 | 57.0 |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 3.00 | 4.78 | 0.151 | 0.207 | 10.8 | 88.0 | 92.3 |
| 7b-03-llamacpp-q4-836bbba84eb6 | 2.19 | 3.44 | 0.152 | 0.187 | 7.6 | 123.4 | 132.1 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-03-llamacpp-q4-836bbba84eb6 | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |

Against 7b-01-llamacpp-fp16-4ddefc8d150f (first pass of each, same items):

| Run | Difference | 95% interval | McNemar p | Adjusted p | Larger than the baseline interval's width | Answers differ | Verdicts differ | Severe | Kappa |
|---|---|---|---|---|---|---|---|---|---|
| 7b-02-llamacpp-q8-f6f3a3ec9909 | 0.6 | -0.6 to 1.8 | 0.508 | 0.597 | no | 3.2% | 1.8% | no | 0.90 |
| 7b-03-llamacpp-q4-836bbba84eb6 | -0.8 | -3.0 to 1.4 | 0.597 | 0.597 | no | 9.0% | 6.4% | yes | 0.66 |

Token level, against 7b-01-llamacpp-fp16-4ddefc8d150f:

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-02-llamacpp-q8-f6f3a3ec9909 | – | – | – | – | – | -1.9 | 9.7 | 88.2% | 0 items |
| 7b-03-llamacpp-q4-836bbba84eb6 | – | – | – | – | – | 4.2 | 29.3 | 62.6% | 0 items |

Largest gap between any two runs: 1.4 points.

Across all 3 runs (first pass of each, as reference 2 measures):

| Score spread | Score range | Verdicts differ | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|
| 0.7 | 1.4 | 7.0% | – | – | – | 18.8 |

Pass@k over the passes of each run:

| Run | pass@1 | pass@2 | pass@3 |
|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 89.8 | 89.8 | 89.8 |
