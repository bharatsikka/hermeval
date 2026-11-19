Scores (score and its 95% interval from the first pass; mean and its interval over all passes, resampling questions with their passes; range over all passes):

| Run | Items | Passes | Score | 95% interval | Width | Mean over passes | Its 95% interval | Score range | Spread | Level |
|---|---|---|---|---|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 500 | 3 | 71.4% | 67.4% to 75.2% | 7.8 | 71.4% | 67.4 to 75.2 | 71.4 to 71.4 | 0.0 | hermetic |
| o-llamacpp-shuffled-1-1a3d008bd9cc | 500 | 2 | 71.4% | 67.4% to 75.2% | 7.8 | 71.4% | 67.4 to 75.2 | 71.4 to 71.4 | 0.0 | hermetic |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | 500 | 2 | 71.0% | 67.2% to 74.8% | 7.6 | 70.9% | 67.0 to 74.8 | 70.8 to 71.0 | 0.1 | verified |

Repeatability (repeats of the same seed: changed in any of the N repeats, which grows with N, and the mean over pairs of repeats) and answers:

| Run | Repeats | Answers changed | Verdicts changed | Answers changed, per pair | Verdicts changed, per pair | Parted at token | Top-1 probability spread | Output tokens | Length spread | Cut off | No answer found |
|---|---|---|---|---|---|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 3 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 275.5 | 0.0 | 2.4% | 0.0% |
| o-llamacpp-shuffled-1-1a3d008bd9cc | 2 | 0.0% | 0.0% | 0.0% | 0.0% | – | – | 275.5 | 0.0 | 2.4% | 0.0% |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | 2 | 2.8% | 0.6% | 2.8% | 0.6% | – | – | 274.9 | 1.2 | 2.2% | 0.0% |

Timing (first token and between tokens: streamed runs only; seconds per answer is latency, throughput counts answers made in parallel):

| Run | Seconds per answer | 95th percentile | First token (s) | First token, 95th percentile | Between tokens (ms) | Tokens per second, per answer | After the first token | Throughput (tokens/s) |
|---|---|---|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 1.19 | 1.90 | 0.016 | 0.023 | 4.3 | 231.8 | 234.2 | 231.8 |
| o-llamacpp-shuffled-1-1a3d008bd9cc | 1.19 | 1.91 | 0.018 | 0.024 | 4.3 | 231.5 | 234.2 | 231.5 |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | 1.19 | 1.90 | 0.017 | 0.022 | 4.3 | 231.9 | 234.3 | 231.9 |

Prompt and who answered:

| Run | Prompt tokens | Unexplained prompt tokens | System fingerprints | Models reported | Providers reported |
|---|---|---|---|---|---|
| p0-llamacpp-fp16-addb019503a2 | 46328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |
| o-llamacpp-shuffled-1-1a3d008bd9cc | 46328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | 46328 | 0 items | b9190-b64739e | qwen2.5-1.5b-instruct | – |

Against p0-llamacpp-fp16-addb019503a2, the score (first pass of each, same items):

| Run | Difference | 95% interval | Interval excludes 0 | McNemar p | Adjusted p | Detectable difference | Equivalent within the margin | 90% interval | Difference over all passes | Its 95% interval |
|---|---|---|---|---|---|---|---|---|---|---|
| o-llamacpp-shuffled-1-1a3d008bd9cc | 0.0 | 0.0 to 0.0 | no | 1.000 | 1.000 | – | yes | 0.0 to 0.0 | 0.0 | 0.0 to 0.0 |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | -0.4 | -1.4 to 0.6 | no | 0.688 | 1.000 | 1.4 | yes | -1.2 to 0.4 | -0.5 | -1.4 to 0.3 |

Adjusted p: Benjamini-Hochberg over the 2 comparisons in this report (each run against the baseline); another set of runs gives other values. Detectable difference: the smallest difference a paired test on these questions would find with 80% power at the 5% level. A difference that is not significant is not shown to be zero; equivalence within the margin of ±5 points holds when the 90% interval lies inside it.

Against p0-llamacpp-fp16-addb019503a2, answers and verdicts (first pass of each):

| Run | Extracted answers differ | Texts differ | Verdicts differ | Within-run verdict changes | Severe | Agreement | Kappa |
|---|---|---|---|---|---|---|---|
| o-llamacpp-shuffled-1-1a3d008bd9cc | 0.0% | 0.0% | 0.0% | 0.0% / 0.0% | no | 100.0% | 1.00 |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | 1.4% | 6.4% | 1.2% | 0.0% / 0.6% | no | 98.8% | 0.97 |

Within-run verdict changes: how often the baseline and this run change verdicts between their own repeats, per pair of repeats (– without repeats). Verdicts differ by at least that much from noise alone.

Token level, against p0-llamacpp-fp16-addb019503a2 (95% intervals in brackets):

| Run | Answers parted | Parted at token | Divergence score | Log-probability error | Top-5 overlap | Length bias | Length magnitude | Within 25 tokens | Prompt tokens differ |
|---|---|---|---|---|---|---|---|---|---|
| o-llamacpp-shuffled-1-1a3d008bd9cc | – | – | – | – | – | 0.0 | 0.0 | 100.0% | 0 items |
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | – | – | – | – | – | -0.6 | 1.9 | 97.6% | 0 items |

Largest gap between any two runs: 0.4 points.

Across all 3 runs (first pass of each, as reference 2 measures; *in any run* grows with the number of runs, *per pair* does not; *variance between runs* uses every pass):

| Score spread | Score range | Verdicts differ in any run | Verdicts differ, per pair | Variance between runs | Answers parted | Parted at token | Top-1 probability spread | Length spread |
|---|---|---|---|---|---|---|---|---|
| 0.2 | 0.4 | 1.2% | 0.8% | 80.9% | – | – | – | 1.1 |

Pass@k over the passes of each run:

| Run | pass@1 | pass@2 |
|---|---|---|
| o-llamacpp-prompt-cache-shuffled-1-77384c55263a | 70.9 | 71.2 |

At temperature 0 (o-llamacpp-prompt-cache-shuffled-1-77384c55263a), pass@k above 1 counts answers that change between passes: it measures nondeterminism, not ability.

How to read this: a score's 95% interval is how far it could move by chance; a
difference the adjusted p does not find significant is not evidence that one
setup is better, nor that they are equal (see Detectable difference, and
--margin). Verdicts differ is the share of questions one run got right and the
other wrong; it can be large when scores are equal. Answers changed (repeats
of one run) is 0% when a setup repeats itself. `hermeval guide` explains more.
