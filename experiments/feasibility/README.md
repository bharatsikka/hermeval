# Feasibility experiment

The first experiment with hermeval. It began as a question, "how far does
an evaluation score move when only the environment changes, compared with
the score's own confidence interval?", with a rule fixed in advance: if the
movement exceeds the interval's width, build the tool; if not, park it.

Published work has since answered that question: environment-only changes
do move scores by more than the intervals (references 1 to 3 in the
[README](../../docs/background.md#references)). So the rule is met without these
runs, and the experiment's purpose has changed. It now shows that hermeval
does its job on real engines:

- it notices when the weights or the rendered prompt differ from what the
  spec declares;
- it reports differences with intervals, for an axis the published studies
  leave out (quantisation);
- it checks what the engines' deterministic modes achieve.

The GPU runs that show this are in [GPU-RESULTS.md](GPU-RESULTS.md) (plan
and runbook: [GPU-PLAN.md](GPU-PLAN.md)).

## Layout

- `specs/`: one TOML file per configuration (`example.toml` shows the format)
- `results/`: raw responses and the environment manifest of each run, as JSON
  (in the laptop runs' manifests the home folder in file paths is shortened
  to `~/`; nothing else was changed)
- `fetch-dataset.sh`: downloads the GSM8K test set into `data/` (not committed) and prints its hash

## Smoke test (2026-11-13)

Qwen2.5-0.5B-Instruct (Q4_K_M GGUF), the first 20 GSM8K test questions, three
repeats, temperature 0, seed 0, on an Intel Mac's CPU. Twenty questions prove
the pipeline; they say nothing about score differences (the interval is 40
points wide).

| Run | Score | Answers changed across repeats | Verdicts changed |
|---|---|---|---|
| llama.cpp 9190, defaults | 40% | 25% | 10% |
| llama.cpp 9190, `cache_prompt = false` | 40% | 0% | 0% |
| Ollama 0.32.3, model kept loaded | 25% | 15% | 0% |
| Ollama 0.32.3, model unloaded before each request (4 questions) | n/a | 0% | 0% |

What it showed:

- **Reused work makes answers unrepeatable.** llama.cpp reports how many
  prompt tokens each request took from its cache. Repeats with the same count
  always gave the same text (38 of 38 pairs); every changed answer had a
  different count. With the cache off, all 60 answers repeat exactly. Ollama
  has no such switch, but unloading the model before each request had the
  same effect on the four questions tried.
- **Cache state changes answers even when it is the same every time.** With
  only the 27-token system prompt reused, 13 of 20 answers differ from the
  no-cache run. So the order of requests is an input.
- **The two engines differ even when both start cold**: none of the four
  questions compared gave the same text.
- **Ollama rewrites an imported GGUF file.** Its copy has a different SHA-256
  but the same 291 tensors and 26 metadata values, in a different order. A
  file hash therefore does not identify weights across engines.
  `weights_sha256` does: it is `26d1c3db…` for both the downloaded file and
  Ollama's copy, and `check` passes on both engines with it.
- `ollama show` reports the template `{{ .Prompt }}` for an imported GGUF
  file, but the prompt Ollama sends has the same token count as llama.cpp's,
  and a hand-written ChatML template changed nothing beyond repeat noise.

Checked later on the same model, four questions each:

- **Batching changes answers on a CPU too.** With two requests in flight on
  llama.cpp (`-np 2`, cache off), two of four answers differ from the
  one-at-a-time run; both repeats agreed with each other.
- **`cold_start` makes Ollama repeat**: three repeats, all four identical.
- **The rendered prompt's token count matches** what llama.cpp reports using
  for each request (97, 58, 89, 67).

### Ollama's repetition penalty (2026-11-14)

Reference 1 traced its largest engine gaps to Ollama applying a repetition
penalty that no one had asked for. Our test models had the same default.
The same 20 questions, streamed, with token probabilities, on the same
weights (specs in `specs/penalty/`):

| Run | Score | Answers differ from llama.cpp | Verdicts differ | Kappa | Answers part at token | Length within 25 tokens |
|---|---|---|---|---|---|---|
| llama.cpp 9190 | 40% | | | | | |
| Ollama 0.32.3, penalty left to Ollama | 30% | 70% | 20% (severe) | 0.57 | 14 | 15% |
| Ollama 0.32.3, `repeat_penalty 1.0` | 45% | 35% | 5% | 0.90 | 56 | 70% |

Setting the penalty to 1.0 halved the answers that differ from llama.cpp,
cut the changed verdicts from 20% to 5%, and moved the point where the
answers part from token 14 to token 56. What remains is the numerical
difference between the two engines (the log-probability error on the
shared tokens is about 0.02 in both cases). Twenty questions are too few for
the score differences themselves to be significant.

Timing, from the same streamed runs: llama.cpp gave its first token in
0.59 s and then about 13 tokens a second; Ollama took 2.7 s to the first
token (it reloads the model before every question, for repeatable answers)
and then about 37 tokens a second.

`hermeval check` now warns about the penalty: it flagged the first Ollama
model and passed the second.

### The chat template applied by hermeval (2026-11-14)

With `render = "hermeval"`, hermeval reads the chat template from the GGUF
file, applies it itself, and sends finished text: to llama.cpp's
completions endpoint, and to Ollama's native API in raw mode. Ten questions,
each engine both ways (specs in `specs/render/`):

| Comparison | Answers differ | Log-probability error | Prompt tokens |
|---|---|---|---|
| llama.cpp: engine's template against hermeval's | 0% | 0.0000 | 946 both ways |
| Ollama: engine's template against hermeval's | 0% | 0.0000 | 946 both ways |
| hermeval's template: llama.cpp against Ollama | 30% (same verdicts) | 0.021 | 946 both |

On each engine the two ways give the same answers, token for token, so
hermeval renders exactly what the engines do for this model. Between the
two engines the remaining differences are numerical, as before. hermeval's
rendering also matched llama.cpp's own `/apply-template` byte for byte.

The stored Ollama runs are marked hermetic by an older rule that checked the
file on disk; under the current rule (the weights the engine reports loading)
they would not be.
