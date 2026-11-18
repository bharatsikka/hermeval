Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 500 | 3 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8% | 87.0 to 92.4 | 89.8 to 89.8 | 0.0 | inputs verified (0.3) |
| 7b-05-ollama-fp16-88302f1628bc | 500 | 1 | 89.8% | 87.0% to 92.4% | 5.4 | 89.8% | 87.0 to 92.4 | 89.8 to 89.8 | – | inputs verified (0.3) |
| 7b-06-vllm-bf16-a74829767935 | 500 | 3 | 89.4% | 86.6% to 92.0% | 5.4 | 89.4% | 86.6 to 92.0 | 89.4 to 89.4 | 0.0 | inputs verified (0.3) |
| 7b-09-sglang-bf16-ecd429f05a23 | 500 | 1 | 90.2% | 87.6% to 92.8% | 5.2 | 90.2% | 87.6 to 92.8 | 90.2 to 90.2 | – | inputs verified (0.3) |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 265.8 | 0.0 | 0.8% | 0.0% |
| 7b-05-ollama-fp16-88302f1628bc | – | – | – | – | – | – | – | 265.8 | – | 0.8% | 0.0% |
| 7b-06-vllm-bf16-a74829767935 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 272.5 | 0.0 | 0.8% | 0.0% |
| 7b-09-sglang-bf16-ecd429f05a23 | – | – | – | – | – | – | – | 272.1 | – | 1.6% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 4.80 | 7.47 | 0.123 | 0.209 | 17.5 | 55.8 | 57.0 | – |
| 7b-05-ollama-fp16-88302f1628bc | 35.05 | 39.08 | 28.419 | 29.460 | 25.0 | 7.6 | 39.9 | – |
| 7b-06-vllm-bf16-a74829767935 | 4.68 | 7.40 | 0.140 | 0.157 | 16.7 | 58.1 | 59.8 | – |
| 7b-09-sglang-bf16-ecd429f05a23 | 4.61 | 7.32 | 0.157 | 0.181 | 16.4 | 59.0 | 60.9 | – |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| 7b-01-llamacpp-fp16-4ddefc8d150f | 46328 | 0 items | b9190-b64739e | qwen2.5-7b-instruct | – |
| 7b-05-ollama-fp16-88302f1628bc | 46328 | – | – | qwen2.5-7b-instruct | – |
| 7b-06-vllm-bf16-a74829767935 | 46328 | 0 items | vllm-0.33.0-2e2a08c4 | qwen2.5-7b-instruct | – |
| 7b-09-sglang-bf16-ecd429f05a23 | 46328 | – | – | qwen2.5-7b-instruct | – |

Against 7b-01-llamacpp-fp16-4ddefc8d150f, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|
| 7b-05-ollama-fp16-88302f1628bc | 0.0 | 0.0 to 0.0 | no | 1.000 | 1.000 | – | 0.0 | 0.0 to 0.0 |
| 7b-06-vllm-bf16-a74829767935 | -0.4 | -2.4 to 1.6 | no | 0.845 | 1.000 | 2.9 | -0.4 | -2.4 to 1.6 |
| 7b-09-sglang-bf16-ecd429f05a23 | 0.4 | -1.8 to 2.6 | no | 0.860 | 1.000 | 3.2 | 0.4 | -1.8 to 2.6 |

Adjusted p: Benjamini-Hochberg over the 3 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; `--margin` tests equivalence.

Against 7b-01-llamacpp-fp16-4ddefc8d150f, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| 7b-05-ollama-fp16-88302f1628bc | 0.0% | 0.0% | 0.0% | 0.0% / – | no | 100.0% | 1.00 |
| 7b-06-vllm-bf16-a74829767935 | 8.0% | 99.8% | 5.2% | 0.0% / 0.0% | yes | 94.8% | 0.72 |
| 7b-09-sglang-bf16-ecd429f05a23 | 8.8% | 95.0% | 6.4% | 0.0% / – | yes | 93.6% | 0.64 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against 7b-01-llamacpp-fp16-4ddefc8d150f (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| 7b-05-ollama-fp16-88302f1628bc | – | – | – | – | – | 0.0 | 0.0 | 100.0% | 0 items |
| 7b-06-vllm-bf16-a74829767935 | – | – | – | – | – | 6.7 | 38.1 | 50.6% | 0 items |
| 7b-09-sglang-bf16-ecd429f05a23 | – | – | – | – | – | 6.3 | 31.2 | 59.8% | 0 items |

Largest gap between any two runs: 0.8 points.

Across all 4 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.3 | 0.8 | 9.0% | 4.9% | 100.0% | – | – | – | 24.7 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
