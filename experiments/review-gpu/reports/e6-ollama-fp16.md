Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| p5-ollama-fp16-722baa9758a4 | 500 | 2 | 71.4% | 67.4% to 75.2% | 7.8 | 71.4% | 67.4 to 75.2 | 71.4 to 71.4 | 0.0 | hermetic |
| x-ollama-fp16-ea92495de4c4 | 500 | 2 | 71.6% | 67.6% to 75.4% | 7.8 | 71.6% | 67.6 to 75.4 | 71.6 to 71.6 | 0.0 | hermetic |

Different hardware from the baseline (GPU, driver or processor): x-ollama-fp16-ea92495de4c4. Their differences include the hardware's.

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p5-ollama-fp16-722baa9758a4 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 275.5 | 0.0 | 2.4% | 0.0% |
| x-ollama-fp16-ea92495de4c4 | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | 0.00000 | 276.8 | 0.0 | 2.6% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| p5-ollama-fp16-722baa9758a4 | 5.80 | 6.69 | 4.335 | 4.481 | 5.2 | 47.7 | 190.5 | 47.7 |
| x-ollama-fp16-ea92495de4c4 | 6.39 | 7.77 | 4.266 | 4.663 | 7.6 | 43.6 | 132.3 | 43.6 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| p5-ollama-fp16-722baa9758a4 | 46328 | – | – | qwen2.5-1.5b-instruct | – |
| x-ollama-fp16-ea92495de4c4 | 46328 | – | – | qwen2.5-1.5b-instruct | – |

Against p5-ollama-fp16-722baa9758a4, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| x-ollama-fp16-ea92495de4c4 | 0.2 | -0.8 to 1.2 | no | 1.000 | 1.000 | 1.5 | yes | -0.6 to 1.0 | 0.2 | -0.8 to 1.2 |

Adjusted p: Benjamini-Hochberg over the 1 comparison in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against p5-ollama-fp16-722baa9758a4, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| x-ollama-fp16-ea92495de4c4 | 2.8% | 11.8% | 1.4% | 0.0% / 0.0% | no | 98.6% | 0.97 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against p5-ollama-fp16-722baa9758a4 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| x-ollama-fp16-ea92495de4c4 | 11.8% | 94.3 (73.2–117.0) | 0.917 | 0.0019 (0.0018–0.0020) | 0.997 | 1.3 | 5.5 | 94.2% | 0 items |

Largest gap between any two runs: 0.2 points.

Across all 2 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.1 | 0.2 | 1.4% | 1.4% | 100.0% | 11.8% | 94.3 | 0.00026 | 3.9 |

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
