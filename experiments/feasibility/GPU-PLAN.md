# GPU runs: plan and runbook

The feasibility experiment on rented NVIDIA GPUs. The specs are in
`specs/gpu/` (written by `make-gpu-specs.py`).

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

| # | Run | Changes from the baseline | Repeats | In flight |
|---|---|---|---|---|
| 01 | llama.cpp, fp16 | the baseline | 3 | 1 |
| 02 | llama.cpp, q8 | quantisation | 1 | 1 |
| 03 | llama.cpp, q4 | quantisation | 1 | 1 |
| 04 | llama.cpp, fp16, batch of 8 | batching | 3 | 8 |
| 05 | Ollama, fp16, cold start | engine | 1 | 1 |
| 06 | vLLM, bf16 | engine and format | 3 | 1 |
| 07 | vLLM, bf16, batch of 32 | batching | 10 | 32 |
| 08 | vLLM, bf16, batch of 32, batch-invariant | determinism mode | 10 | 32 |
| 09 | SGLang, bf16 | engine and format | 1 | 1 |
| 10 | SGLang, bf16, batch of 32 | batching | 10 | 32 |
| 11 | SGLang, bf16, batch of 32, deterministic | determinism mode | 10 | 32 |

All eleven run on the first GPU type. On the second, runs 01, 06, 07 and 08
are repeated with the same specs (so the same spec hashes) into a different
results directory: only the hardware differs.

## Machines

Two GPU types of different generations, 24 GB each: an RTX A5000 and an
RTX 4090. Prices seen on 2026-11-13, to be confirmed in the console: A5000
about $0.16 to $0.27 an hour, RTX 4090 about $0.34 to $0.89 an hour.

Each machine needs about 40 GB of disk (the Nix store, two engine installs
of several GB each, 10 GB of weights) and SSH access with the public key in
`~/.ssh/hermeval_gpu.pub`.

Estimate, not measured: 5 to 8 hours on the first machine and 2 on the
second, so under $10 including disk.

## On each machine

Copy hermeval and the Nix overlay from the Mac (no GitHub credentials go on
the machine; the overlay's notebooks and scratch folders stay behind):

```sh
rsync -az --exclude models --exclude data -e "ssh -p PORT -i ~/.ssh/hermeval_gpu" ~/Desktop/hermetic-eval/ root@HOST:/workspace/hermeval/
rsync -az --exclude '*.ipynb' --exclude .ipynb_checkpoints --exclude outputs --exclude work --exclude .DS_Store -e "ssh -p PORT -i ~/.ssh/hermeval_gpu" ~/Documents/Codex/2026-09-23/i-x20/ root@HOST:/workspace/nix-overlay/
```

Then, on the machine:

```sh
sh /workspace/hermeval/tools/install-nix.sh
. /etc/profile.d/nix-hermeval.sh
cd /workspace/hermeval
nix flake check -L
nix develop /workspace/nix-overlay#hermeval
```

Only the hermeval bundle is built there. The overlay's personal bundle,
which needs access to a private repository, is never evaluated.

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
in the specs); then `python -m hermeval weights <file>` gives the hash for
the Ollama spec and `python -m hermeval check <spec>` the model directory's
hash for the vLLM and SGLang specs.

Install the two engines Nix does not build:

```sh
cd /workspace/hermeval
nix develop /workspace/nix-overlay#hermeval -c sh -c 'cd engines/vllm && uv sync --locked'
nix develop /workspace/nix-overlay#hermeval -c sh -c 'cd engines/sglang && uv sync --locked'
```

For each run, in `tmux`, from `/workspace/hermeval` inside the hermeval
shell: start the engine with the flags in the spec's `engine.flags`, then

```sh
python -m hermeval check experiments/feasibility/specs/gpu/01-llamacpp-fp16.toml
python -m hermeval run experiments/feasibility/specs/gpu/01-llamacpp-fp16.toml --out experiments/feasibility/results/GPU-NAME
```

A run that stops continues where it stopped. After each run the results
directory is copied back to the Mac and committed.

## Not yet proven

- vLLM and SGLang have not been started with these flags; the server
  commands are settled on the machine and written into the specs' `flags`.
- Whether vLLM's batch-invariant mode and SGLang's deterministic mode are
  available in the locked versions (0.33.0 and 0.5.23) on these GPUs.
- Whether the Nix-pinned Python finds the machine's NVIDIA driver libraries
  (the shells add `/usr/lib/x86_64-linux-gnu` to the library path for this).

## Decision rule (unchanged)

If environment-only changes move the score by more than the baseline's 95%
interval width, build the tool and write the paper. If not, park it.
