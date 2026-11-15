# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Write the specs of the GPU runs into specs/gpu/, one axis changed at a time.

    python experiments/feasibility/make-gpu-specs.py

Hashes left empty are filled in on the machine, after the model is
downloaded there (`hermeval weights <file>` and `check <spec>`).
"""

from pathlib import Path

MODEL = "Qwen2.5-1.5B-Instruct"
# Published SHA-256 of each GGUF file (Qwen/Qwen2.5-1.5B-Instruct-GGUF at
# revision 91cad51170dc346986eccefdc2dd33a9da36ead9).
GGUF = {
    "fp16": "fc89e330deb3fd8fa560f1c0f35a1e2b8da96d59e13445559ed190307a6f5649",
    "q8_0": "d7efb072e7724d25048a4fda0a3e10b04bdef5d06b1403a1c93bd9f1240a63c8",
    "q4_k_m": "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
}
SAFETENSORS_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"
DATASET = "3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14"

ENGINES = {
    # name: (version, endpoint)
    "llama.cpp": ("9190", "http://127.0.0.1:8080/v1"),
    "ollama": ("0.32.3", "http://127.0.0.1:11434/v1"),
    "vllm": ("0.33.0", "http://127.0.0.1:8000/v1"),
    "sglang": ("0.5.23", "http://127.0.0.1:30000/v1"),
}


def spec(name, engine, flags, precision, repeats, concurrency=1, extra=""):
    version, endpoint = ENGINES[engine]
    gguf = engine in ("llama.cpp", "ollama")
    if gguf:
        path = f"../../models/qwen2.5-1.5b-instruct-{precision}.gguf"
        form = f'format = "gguf"\nquantisation = "{precision}"'
        # llama.cpp loads the file as it is; Ollama serves a reordered copy,
        # so only the order-independent hash can match there.
        pin = (
            f'sha256 = "{GGUF[precision]}"'
            if engine == "llama.cpp"
            else 'weights_sha256 = ""   # fill in: hermeval weights <file>'
        )
    else:
        path = "../../models/Qwen2.5-1.5B-Instruct"
        form = f'format = "safetensors"\nquantisation = "bf16"\nrevision = "{SAFETENSORS_REVISION}"'
        pin = 'sha256 = ""   # fill in: the model directory\'s hash, from `check`'
    # Token probabilities for the token-level comparisons; streaming for the
    # time to the first token and between tokens.
    settings = (
        "temperature = 0.0\nseed = 0\ntop_p = 1.0\nmax_tokens = 512\ncontext_length = 4096"
        "\nlogprobs = true\ntop_logprobs = 5\nstream = true"
    )
    if engine == "llama.cpp":
        settings += "\ncache_prompt = false"
    cold = "\ncold_start = true" if engine == "ollama" else ""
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
name = "{MODEL}"
served_name = "qwen2.5-1.5b-instruct"
{form}
{pin}

[dataset]
name = "gsm8k"
split = "test"
items = 500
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
VLLM = "--dtype bfloat16 --max-model-len 4096 --seed 0"
SGLANG = "--context-length 4096 --random-seed 0"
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
    ("09-sglang-bf16", "sglang", SGLANG, "bf16", 1),
    # Determinism: 32 requests in flight, the engine's deterministic mode
    # off and on, ten repeats each.
    ("07-vllm-bf16-batch32", "vllm", VLLM, "bf16", 10, 32),
    ("08-vllm-bf16-batch32-invariant", "vllm", "VLLM_BATCH_INVARIANT=1 " + VLLM, "bf16", 10, 32),
    ("10-sglang-bf16-batch32", "sglang", SGLANG, "bf16", 10, 32),
    ("11-sglang-bf16-batch32-deterministic", "sglang", SGLANG + " --enable-deterministic-inference", "bf16", 10, 32),
]

directory = Path(__file__).parent / "specs" / "gpu"
directory.mkdir(parents=True, exist_ok=True)
for name, engine, flags, precision, repeats, *rest in RUNS:
    text = spec(name, engine, flags, precision, repeats, *rest)
    (directory / f"{name}.toml").write_text(text)
print(f"{len(RUNS)} specs written to {directory}")
