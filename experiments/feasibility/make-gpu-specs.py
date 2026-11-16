# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Write the specs of the GPU runs, one axis changed at a time: specs/gpu/ for
Qwen2.5-1.5B-Instruct and specs/gpu-7b/ for Qwen2.5-7B-Instruct.

    python experiments/feasibility/make-gpu-specs.py

Hashes left empty are filled in on the machine, after the model is
downloaded there (`hermeval weights <file>` and `check <spec>`).

The 7B model's GGUF files are published split into parts. Each part is
checked against its published SHA-256 (PARTS_7B), the parts are merged with
llama.cpp's `llama-gguf-split --merge`, and the merged file is what the
specs pin, filled in on the machine.
"""

from pathlib import Path

# Published SHA-256 of each GGUF file (Qwen/Qwen2.5-1.5B-Instruct-GGUF at
# revision 91cad51170dc346986eccefdc2dd33a9da36ead9).
GGUF = {
    "fp16": "fc89e330deb3fd8fa560f1c0f35a1e2b8da96d59e13445559ed190307a6f5649",
    "q8_0": "d7efb072e7724d25048a4fda0a3e10b04bdef5d06b1403a1c93bd9f1240a63c8",
    "q4_k_m": "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
}
SAFETENSORS_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
# The model directory's hash (every file at that revision), computed on the
# GPU machine with hermeval.spec.sha256_path, so vLLM's specs are pinned
# before the run rather than edited during it.
SAFETENSORS_SHA256 = {
    "1.5b": "186e86e7926e8bb99ec809c2758b64aef2e55cc3e5038f43ebcfb0b04536df9e",
    "7b": "ad4115753b94872528d36fa6f44b5d6c9760b98248ee1b0b1327c7e2a36c9217",
}
# The 7B model: Qwen/Qwen2.5-7B-Instruct-GGUF at this revision, each part's
# published SHA-256; Qwen/Qwen2.5-7B-Instruct (safetensors) at the other.
GGUF_7B_REVISION = "bb5d59e06d9551d752d08b292a50eb208b07ab1f"
PARTS_7B = {
    "fp16": [
        "134386a760a6b4b69dfe7e7139d96b56c490455e0f66cfb53ce5ec406a5dca6f",
        "d62b2aebad493fc1dc37cf04f264a370d1557a710f5ed34fb4c66d180c823cc4",
        "09176e706fb2ef2bf4d65529ee32ae0549e00e517bdfd54fcc5cc9919b59995c",
        "cd60424ae5289f18906d36272d44e93de49c3ddd3f88826a2f24ce1e06502f97",
    ],
    "q8_0": [
        "26e30cb4559f0d9e9e11f34d351292af6f42199ce3fa742b5e7c5af4bc35b0f0",
        "e93856ce0cb05d5abd698eb439c0fea3acd412d9040f5ab7d2d4d088add5287d",
        "8f29c0e4173d4d92d35c52a7c5807c34a3edfe6bb078ea785d145b7d88c16e44",
    ],
    "q4_k_m": [
        "dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db",
        "539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a",
    ],
}
# The merged files' SHA-256, from the pod after every part matched PARTS_7B.
MERGED_7B = {
    "fp16": "9bb32dfcb44385755f0e9118daccfdd655a176e6cfa3735a85afd47666d5e079",
    "q8_0": "52c5bf1406d31fd335a9d18154071c8d29d74680e13af45bb76543b4ddd5dbf1",
    "q4_k_m": "1875fb29e8c91c86615c00e92d8b4114e56bc24359adb5a8db8b36452fae4a49",
}
SAFETENSORS_7B_REVISION = "a09a35458c702b33eeacc393d103063234e8bc28"
# The order-independent weights hash of each fp16 GGUF file (hermeval
# weights), which matches Ollama's reordered copy of it.
WEIGHTS_FP16 = {
    "1.5b": "28f5b91966b3878936dfa33b5df1a05468a7897f547283017ee04cfca27d3608",
    # The 7B file Ollama serves: Ollama drops the three split.* metadata keys
    # llama-gguf-split leaves in the merged file (4885e868... with them); all
    # 339 tensors were checked identical on the pod.
    "7b": "4e524d2d5c2985789602f3231012a17972f7fa22643f68027751be4ee7dd8f91",
}
DATASET = "3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14"

ENGINES = {
    # name: (version, endpoint)
    "llama.cpp": ("9190", "http://127.0.0.1:8080/v1"),
    "ollama": ("0.32.3", "http://127.0.0.1:11434/v1"),
    "vllm": ("0.33.0", "http://127.0.0.1:8000/v1"),
    "sglang": ("0.5.23", "http://127.0.0.1:30000/v1"),
}


def spec(name, engine, flags, precision, repeats, concurrency=1, extra="", size="1.5b",
         cache_prompt=False, cold_start=True, ollama_variant=""):
    version, endpoint = ENGINES[engine]
    gguf = engine in ("llama.cpp", "ollama")
    model = "Qwen2.5-1.5B-Instruct" if size == "1.5b" else "Qwen2.5-7B-Instruct"
    served = model.lower() + (f"-{ollama_variant}" if ollama_variant else "")
    if gguf:
        path = f"../../models/{model.lower()}-{precision}.gguf"
        form = f'format = "gguf"\nquantisation = "{precision}"'
        # llama.cpp loads the file as it is; Ollama serves a reordered copy,
        # so only the order-independent hash can match there.
        if engine == "llama.cpp" and size == "1.5b":
            pin = f'sha256 = "{GGUF[precision]}"'
        elif engine == "llama.cpp":
            pin = f'sha256 = "{MERGED_7B[precision]}"   # the merged file; its parts match PARTS_7B'
        elif precision == "fp16":
            pin = (
                f'weights_sha256 = "{WEIGHTS_FP16[size]}"\n'
                f"# Ollama serves the model made from ollama/Modelfile.{model.lower()}-fp16"
                + (f"-{ollama_variant}" if ollama_variant else "")
            )
        else:
            pin = 'weights_sha256 = ""   # fill in: hermeval weights <file>'
    else:
        path = f"../../models/{model}"
        revision = SAFETENSORS_REVISION if size == "1.5b" else SAFETENSORS_7B_REVISION
        form = f'format = "safetensors"\nquantisation = "bf16"\nrevision = "{revision}"'
        pin = (
            f'sha256 = "{SAFETENSORS_SHA256[size]}"'
            if size in SAFETENSORS_SHA256
            else 'sha256 = ""   # fill in: the model directory\'s hash, from `check`'
        )
    # Token probabilities for the token-level comparisons; streaming for the
    # time to the first token and between tokens.
    # llama.cpp 9190 generates about 19 times slower when asked for token
    # probabilities (8.5 instead of 164 tokens a second on an RTX 4090, at
    # any thread count), so its 500-question runs record text only; the
    # "-tokens" runs record them on the first 50 questions, on llama.cpp and
    # on vLLM, for the token-level comparison.
    tokens = engine != "llama.cpp" or name.endswith("-tokens")
    settings = (
        "temperature = 0.0\nseed = 0\ntop_p = 1.0\nmax_tokens = 512\ncontext_length = 4096"
        + ("\nlogprobs = true\ntop_logprobs = 5" if tokens else "")
        + "\nstream = true"
    )
    items = 50 if name.endswith("-tokens") else 500
    if engine == "llama.cpp":
        settings += f"\ncache_prompt = {'true' if cache_prompt else 'false'}"
    cold = f"\ncold_start = {'true' if cold_start else 'false'}" if engine == "ollama" else ""
    return f'''# Written by make-gpu-specs.py; change that file, not this one.

[run]
name = "{name}"

[local]
endpoint = "{endpoint}"
dataset_path = "../../data/gsm8k-test.jsonl"
model_path = "{path}"

[engine]
name = "{engine}"
version = "{version}"
flags = "{flags}"
{extra}
[model]
name = "{model}"
served_name = "{served}"
{form}
{pin}

[dataset]
name = "gsm8k"
split = "test"
items = {items}
sha256 = "{DATASET}"

[prompt]
system = "Solve the problem step by step. End with the final number alone on the last line."
template = "{{question}}"
# hermeval applies the model's own chat template and every engine gets the
# same finished text, as the published studies do.
render = "hermeval"

[settings]
{settings}

[scoring]
method = "last_number"

[determinism]
repeats = {repeats}{cold}

[batching]
concurrency = {concurrency}
'''


LLAMA = "-c 4096 -np 1 -ngl 99"
# VLLM_USE_FLASHINFER_SAMPLER=0: vLLM 0.33 samples with FlashInfer by
# default, which compiles its sampling kernel on first use and needs NVIDIA's
# compiler (nvcc), which the machine does not have; vLLM's own PyTorch
# sampler needs none.
VLLM = "VLLM_USE_FLASHINFER_SAMPLER=0 --dtype bfloat16 --max-model-len 4096 --seed 0"
# --attention-backend triton --sampling-backend pytorch: SGLang's FlashInfer
# kernels compile on first use and need nvcc, as vLLM's sampler did; Triton
# is among the backends its deterministic mode supports.
# SGLang compiles some kernels when it starts (its rotary-embedding kernel
# among them), which needs NVIDIA's compiler: it runs in `nix develop .#sglang`.
SGLANG_SHELL = "# Run inside `nix develop .#sglang`, which has NVIDIA's compiler for SGLang's kernels.\n"
SGLANG = "--context-length 4096 --random-seed 0 --attention-backend triton --sampling-backend pytorch"
RUNS = [
    # The baseline every other run is compared with.
    ("01-llamacpp-fp16", "llama.cpp", LLAMA, "fp16", 3),
    # Quantisation: the same engine, smaller weights.
    ("02-llamacpp-q8", "llama.cpp", LLAMA, "q8_0", 1),
    ("03-llamacpp-q4", "llama.cpp", LLAMA, "q4_k_m", 1),
    # Batching in llama.cpp: eight requests in flight.
    ("04-llamacpp-fp16-batch8", "llama.cpp", "-c 32768 -np 8 -ngl 99", "fp16", 3, 8),
    # Engine: the same GGUF file through Ollama.
    ("05-ollama-fp16", "ollama", "OLLAMA_NUM_PARALLEL=1", "fp16", 1),
    # Engine and format: safetensors through vLLM and SGLang, one at a time.
    ("06-vllm-bf16", "vllm", VLLM, "bf16", 3),
    # Token level: llama.cpp and vLLM with token probabilities, on the first
    # 50 questions (where answers part, log-probability error, top-5 overlap).
    ("01b-llamacpp-fp16-tokens", "llama.cpp", LLAMA, "fp16", 1),
    ("06b-vllm-bf16-tokens", "vllm", VLLM, "bf16", 1),
    ("09-sglang-bf16", "sglang", SGLANG, "bf16", 1, 1, SGLANG_SHELL),
    # Determinism: 32 requests in flight, the engine's deterministic mode
    # off and on, ten repeats each.
    ("07-vllm-bf16-batch32", "vllm", VLLM, "bf16", 10, 32),
    ("08-vllm-bf16-batch32-invariant", "vllm", "VLLM_BATCH_INVARIANT=1 " + VLLM, "bf16", 10, 32),
    ("10-sglang-bf16-batch32", "sglang", SGLANG, "bf16", 10, 32, SGLANG_SHELL),
    ("11-sglang-bf16-batch32-deterministic", "sglang", SGLANG + " --enable-deterministic-inference", "bf16", 10, 32, SGLANG_SHELL),
]

# The 7B model repeats every run (all engines), so both sizes cover the same axes.

# Runs that test, at 1.5B, the assumptions the other specs rest on: each
# changes one setting the main runs fix, to measure what fixing it bought.
ASSUMPTIONS = [
    # llama.cpp's own default: reuse work between requests (cache_prompt).
    ("01c-llamacpp-fp16-prompt-cache", "llama.cpp", LLAMA, "fp16", 3, {"cache_prompt": True}),
    # Ollama without unloading the model between questions (no cold_start).
    ("05b-ollama-fp16-warm", "ollama", "OLLAMA_NUM_PARALLEL=1", "fp16", 3, {"cold_start": False}),
    # Ollama with its default repetition penalty (a Modelfile without the
    # repeat_penalty line), the largest effect in reference 1.
    ("05c-ollama-fp16-default-penalty", "ollama", "OLLAMA_NUM_PARALLEL=1", "fp16", 1, {"ollama_variant": "default-penalty"}),
    # vLLM with its prefix cache off, one request at a time.
    ("06c-vllm-bf16-no-prefix-cache", "vllm", VLLM + " --no-enable-prefix-caching", "bf16", 3, {}),
]

for size, folder in (("1.5b", "gpu"), ("7b", "gpu-7b")):
    directory = Path(__file__).parent / "specs" / folder
    directory.mkdir(parents=True, exist_ok=True)
    count = 0
    for name, engine, flags, precision, repeats, *rest in RUNS:
        concurrency = rest[0] if rest else 1
        extra = rest[1] if len(rest) > 1 else ""
        label = name if size == "1.5b" else f"7b-{name}"
        text = spec(label, engine, flags, precision, repeats, concurrency, extra, size=size)
        (directory / f"{name}.toml").write_text(text)
        count += 1
    if size == "1.5b":
        for name, engine, flags, precision, repeats, options in ASSUMPTIONS:
            text = spec(name, engine, flags, precision, repeats, size=size, **options)
            (directory / f"{name}.toml").write_text(text)
            count += 1
    print(f"{count} specs written to {directory}")
