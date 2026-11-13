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
