# GPU runs: plan and runbook

Runs on a rented NVIDIA GPU that show hermeval working on real engines (see
the [experiment's README](README.md) for why this is no longer a test of
whether the effect exists). The specs are in `specs/gpu/` (written by
`make-gpu-specs.py`).

## Model and dataset

- **Model:** Qwen2.5-1.5B-Instruct, Apache-2.0, not gated. It exists as
  GGUF (fp16, q8_0, q4_k_m, one file each) and as safetensors (bf16), both
  published by its authors. Small enough that ten repeats of 500 questions
  cost little.
- **Dataset:** the first 500 questions of the GSM8K test set.
- If the results are worth it, the headline comparisons are repeated on
  Qwen2.5-7B-Instruct, which has the same formats.

One confound is recorded, not removed: llama.cpp and Ollama read GGUF fp16,
vLLM and SGLang read safetensors bf16. Engine and weight format change
together there.

## Runs

The core six, on one GPU:

| # | Run | Shows | Repeats | In flight |
|---|---|---|---|---|
| 01 | llama.cpp, fp16 | the baseline | 3 | 1 |
| 02 | llama.cpp, q8 | quantisation, with intervals | 1 | 1 |
| 03 | llama.cpp, q4 | quantisation, with intervals | 1 | 1 |
| 01b, 06b | llama.cpp and vLLM, first 50 questions, token probabilities | the token-level engine comparison | 1 | 1 |
| 06 | vLLM, bf16 | another engine and weight format; the weights and prompt-token checks | 3 | 1 |
| 07 | vLLM, bf16, batch of 32 | batching without the deterministic mode | 10 | 32 |
| 08 | vLLM, bf16, batch of 32, batch-invariant | what the deterministic mode achieves | 10 | 32 |

Two deliberate mismatches are also tried, each expected to be refused
before any question is sent: a spec declaring the wrong weights hash, and
one declaring the wrong prompt-token hash.

Also run on the RTX 4090, after the 7B set, from their own checkout, at 1.5B and then at 7B (the 7B SGLang runs only if SGLang worked at 1.5B):

| # | Run | Shows |
|---|---|---|
| 04 | llama.cpp, fp16, batch of 8 | batching in llama.cpp |
| 05 | Ollama, fp16, cold start | a third engine on the same GGUF weights |
| 09 | SGLang, bf16 | a fourth engine |
| 10, 11 | SGLang, batch of 32, deterministic mode off and on | a second deterministic mode |

Runs that test the assumptions the others rest on, at 1.5B, each changing
one setting the main runs fix:

| # | Run | Tests | Repeats |
|---|---|---|---|
| 01c | llama.cpp, prompt cache on (its default) | whether `cache_prompt = false` is what makes llama.cpp repeat itself | 3 |
| 05b | Ollama, model kept loaded (no `cold_start`) | whether Ollama's reuse of work changes answers | 3 |
| 05c | Ollama, its default repetition penalty | the largest effect in reference 1, against llama.cpp on the same file | 1 |
| 06c | vLLM, prefix cache off | whether the prefix cache is why vLLM did not repeat itself at 1.5B | 3 |

Repeating runs 01, 06, 07 and 08 on a second GPU type, with the same specs
into a different results directory, would show a hardware-only difference.
That is also optional: published work covers it (reference 2).

## Machines

One RTX 4090 (24 GB) on Runpod for the core runs. On 2026-11-16 Runpod's
catalogue showed it in high stock at $0.34 an hour (community cloud; $0.89
secure), while the RTX A5000 first planned ($0.16 / $0.27) was out of stock.
A second type only for the optional hardware comparison.

Each machine needs about 40 GB of disk (the Nix store, two engine installs
of several GB each, 10 GB of weights) and SSH access with the public key in
`~/.ssh/hermeval_gpu.pub`.

Estimate, not measured: 3 to 5 hours for the core runs, so a few dollars
including disk.

## On each machine

Copy the repository from the Mac (no GitHub credentials go on the machine):

```sh
rsync -az --exclude models --exclude data -e "ssh -p PORT -i ~/.ssh/hermeval_gpu" ./ root@HOST:/workspace/hermeval/
```

Then, on the machine:

```sh
sh /workspace/hermeval/tools/install-nix.sh
. /etc/profile.d/nix-hermeval.sh
cd /workspace/hermeval
nix develop .#gpu
```

The `gpu` shell has llama.cpp and Ollama built with CUDA, from the NixOS
CUDA cache that `install-nix.sh` trusts; nothing is compiled on the machine.

Record the hardware (also stored in every manifest):

```sh
nvidia-smi
```

Fetch the dataset and the weights, and hash them:

```sh
sh experiments/feasibility/fetch-dataset.sh
```

The weights are downloaded into `experiments/feasibility/models/` from
`Qwen/Qwen2.5-1.5B-Instruct-GGUF` and `Qwen/Qwen2.5-1.5B-Instruct` (revision
in the specs); then `hermeval weights <file>` gives the hash for
the Ollama spec and `hermeval check <spec>` the model directory's
hash for the vLLM and SGLang specs.

Install the two engines Nix does not build:

```sh
cd /workspace/hermeval
nix develop .#gpu -c sh -c 'cd engines/vllm && uv sync --locked'
nix develop .#gpu -c sh -c 'cd engines/sglang && uv sync --locked'
```

Every spec has hermeval apply the model's chat template (`render =
"hermeval"`), records token probabilities and streams answers for timing.

For each run, in `tmux`, from `/workspace/hermeval` inside `nix develop .#gpu`: start the engine with the flags in the spec's `engine.flags`, then

```sh
hermeval check experiments/feasibility/specs/gpu/01-llamacpp-fp16.toml
hermeval run experiments/feasibility/specs/gpu/01-llamacpp-fp16.toml --out experiments/feasibility/results/GPU-NAME
```

A run that stops continues where it stopped. After each run the results
directory is copied back to the Mac and committed.

## Found on the machine

- llama.cpp 9190's server generates about 19 times slower when a request
  asks for token probabilities: 8.5 instead of 164 tokens a second on the
  RTX 4090, with `logprobs` 1 or 5 alike, at 8 or 64 CPU threads (the
  thread count, suspected first, makes no difference). Streaming costs
  nothing. So the 500-question llama.cpp runs record text only, and the
  token-level comparison of llama.cpp and vLLM is made on the first 50
  questions (`01b`, `06b`).
- vLLM 0.33 would not start: by default it samples with FlashInfer, which
  compiles its sampling kernel on first use and needs NVIDIA's compiler
  (nvcc), absent from the machine and the shell. The specs record
  `VLLM_USE_FLASHINFER_SAMPLER=0` in `engine.flags`, vLLM's own PyTorch
  sampler. Starting vLLM takes about ten minutes the first time (two of them
  compiling the model with torch.compile, which is then cached).
- The extra engines avoid FlashInfer's compile step too: SGLang runs with
  `--attention-backend triton --sampling-backend pytorch` (Triton is among
  the backends its deterministic mode supports), and Ollama serves the GGUF
  file through `ollama/Modelfile.qwen2.5-1.5b-instruct-fp16`, which sets the
  repetition penalty to 1.0.
- SGLang 0.5.23 compiles its rotary-embedding kernel (and others) when it
  starts, which needs NVIDIA's compiler; no backend option avoids it. The
  `sglang` shell adds a CUDA 13.0 folder (nvcc, headers, libcudart), GCC 15
  and ninja; the `gpu` shell is unchanged, so vLLM does not start compiling
  FlashInfer kernels.
- Ollama would not import the merged 7B file until 15 GB of disk was free
  (its import copies the file). The copy it serves drops the three `split.*`
  metadata keys the merge leaves, so its weights hash differs from the merged
  file's although every tensor is identical; the 7B Ollama spec pins the
  served hash, which hermeval had refused as a mismatch.
- The 7B model's GGUF files are published in parts; see
  `make-gpu-specs.py` for how they are checked and merged.

## Not yet proven

- vLLM and SGLang have not been started with these flags; the server
  commands are settled on the machine and written into the specs' `flags`.
- Whether vLLM's batch-invariant mode and SGLang's deterministic mode are
  available in the locked versions (0.33.0 and 0.5.23) on these GPUs.
- Whether the Nix-pinned Python finds the machine's NVIDIA driver libraries
  (the shells add `/usr/lib/x86_64-linux-gnu` to the library path for this).
