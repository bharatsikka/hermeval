# Feasibility experiment

Question: how far does an evaluation score move when only the environment
changes, compared with the score's own confidence interval?

## Design

One small open model, one public auto-scored dataset of about 500 items,
and one axis varied at a time:

| Axis | Values |
|---|---|
| Engine | Ollama, llama.cpp, vllm-metal, vLLM with CUDA |
| Quantisation | q4, q8, fp16 |
| Hardware | Mac, two NVIDIA GPU types |
| Determinism | 10 repeats: vLLM batch-invariant on and off, Ollama |

## Output

One table: score with a bootstrap 95% confidence interval per configuration,
and the share of answers that changed across repeats.

## Decision rule (fixed before running)

If environment-only changes move the score by more than the confidence
interval's width, build the tool and write the paper. If not, park it.

## Layout

- `specs/`: one TOML file per configuration (`example.toml` shows the format)
- `results/`: raw responses and the environment manifest of each run, as JSON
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

The stored Ollama runs are marked hermetic by an older rule that checked the
file on disk; under the current rule (the weights the engine reports loading)
they would not be.
