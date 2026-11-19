# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Write the specs of the experiments the review asked for (see README.md in
this folder), one folder per experiment under specs/:

    python experiments/review-gpu/make-specs.py

Each spec changes one thing against the runs it is compared with. Hashes
left empty are filled in on the machine, after each model is downloaded or
converted there (`hermeval weights <file>`, `hermeval check <spec>`), as for
the first GPU runs. Every spec pins the hardware it is meant for, so a spec
run on another GPU type is refused.
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
# Hashes observed on the machine after the models were downloaded and
# converted (written there by pin-hashes.py, then committed): the weights of
# each GGUF file by file name, each model directory by name, and the
# rendered prompts' text by model and number of questions. The prompts'
# tokens, by model, number of questions and engine, for the engines that
# tokenize (llama.cpp, vLLM, the reference engine), come from `hermeval
# check` on the machine with each engine running (`run.sh --check-only`).
# A spec without a pin here says to fill it in.
PINS_PATH = HERE / "pins.json"
PINS = (
    json.loads(PINS_PATH.read_text())
    if PINS_PATH.exists()
    else {"files": {}, "directories": {}, "text": {}}
)
PINS.setdefault("tokens", {})
TOKENIZING = ("llama.cpp", "vllm", "transformers")

# The first GPU runs' pins (experiments/feasibility/make-gpu-specs.py).
GSM8K = "3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14"
QWEN = {
    "1.5b": {
        "name": "Qwen2.5-1.5B-Instruct",
        "revision": "989aa7980e4cf806f80c7fef2b1adb7bc71aa306",
        "directory_sha256": "186e86e7926e8bb99ec809c2758b64aef2e55cc3e5038f43ebcfb0b04536df9e",
        "gguf_fp16_sha256": "fc89e330deb3fd8fa560f1c0f35a1e2b8da96d59e13445559ed190307a6f5649",
        "weights_fp16": "28f5b91966b3878936dfa33b5df1a05468a7897f547283017ee04cfca27d3608",
    },
    "7b": {
        "name": "Qwen2.5-7B-Instruct",
        "revision": "a09a35458c702b33eeacc393d103063234e8bc28",
        "directory_sha256": "ad4115753b94872528d36fa6f44b5d6c9760b98248ee1b0b1327c7e2a36c9217",
        "gguf_fp16_sha256": "9bb32dfcb44385755f0e9118daccfdd655a176e6cfa3735a85afd47666d5e079",
        "weights_fp16": "4e524d2d5c2985789602f3231012a17972f7fa22643f68027751be4ee7dd8f91",
    },
    # Converted on the machine from the safetensors (revision pinned in
    # README.md when downloaded); their hashes are filled in there.
    # Mistral: Apache-2.0, not gated; its tokenizer adds a start token (<s>).
    "mistral-7b": {
        "name": "Mistral-7B-Instruct-v0.3",
        "revision": "c170c708c41dac9275d15a8fff4eca08d52bab71",
    },
    # MIT, not gated; its card says it is fine-tuned from Qwen2.5-Math-7B
    # (Apache-2.0).
    "r1-7b": {
        "name": "DeepSeek-R1-Distill-Qwen-7B",
        "revision": "916b56a44061fd5cd7d6a8fb632557ed4f724f60",
    },
}
# The SHA-256 Mistral publishes for each weights file of
# Mistral-7B-Instruct-v0.3 at revision c170c708 (Hugging Face's LFS hashes),
# checked on the machine before the files are converted or served. A spec
# pins the model directory's hash instead, filled in there from these files.
MISTRAL_FILES = {
    "model-00001-of-00003.safetensors": "ce6fb6f6f4d0183f4813cbf4ece24109da629a08d4210da46f77e1d8b0bd5c19",
    "model-00002-of-00003.safetensors": "8c0e72f148366b6a3709e002a98706a33d31aec8515090c856c95b2044f92ae0",
    "model-00003-of-00003.safetensors": "905dd405363e43d95779c1c1155a2dbfd36155914ae95dbd934e12e490cfb4ca",
    "tokenizer.model": "37f00374dea48658ee8f5d0f21895b9bc55cb0103939607c8185bfd1c6ca1f89",
}  # fmt: skip
ENGINES = {
    "llama.cpp": ("9190", "http://127.0.0.1:8080/v1"),
    "ollama": ("0.32.3", "http://127.0.0.1:11434/v1"),
    "vllm": ("0.33.0", "http://127.0.0.1:8000/v1"),
    "sglang": ("0.5.23", "http://127.0.0.1:30000/v1"),
    "transformers": ("hermeval-reference-0.4.1", "http://127.0.0.1:8100/v1"),
}
HARDWARE = {
    "rtx4090": 'gpu = "RTX 4090"\ngpu_count = 1',
    # Ampere, 48 GB: the second architecture (the A100, 80 GB, was the
    # first choice; the A40 is the same architecture at a quarter of the
    # price, and holds the 7B model in fp32).
    "a40": 'gpu = "A40"\ngpu_count = 1',
}
LLAMA = "-c 4096 -np 1 -ngl 99"
# llama.cpp adds a start token to the finished text hermeval sends, whose
# chat template already wrote one: two in all. This turns llama.cpp's off.
ONE_BOS = "--override-kv tokenizer.ggml.add_bos_token=bool:false"
VLLM = "VLLM_USE_FLASHINFER_SAMPLER=0 --max-model-len 4096 --seed 0"
SGLANG = "--context-length 4096 --random-seed 0 --attention-backend triton --sampling-backend pytorch"
SYSTEM = (
    "Solve the problem step by step. End with the final number alone on the last line."
)


def spec(
    name: str,
    engine: str,
    model: str,
    precision: str,
    *,
    flags: str = "",
    repeats: int = 2,
    concurrency: int = 1,
    items: int = 500,
    max_tokens: int = 512,
    context: int = 4096,
    hardware: str = "rtx4090",
    order: str = "",
    cache_prompt: bool = False,
    cold_start: bool = True,
    served_suffix: str = "",
    tokens_variant: str = "",
    note: str = "",
    system: str = SYSTEM,
    template: str = "{question}",
    prompt_variant: str = "",
) -> str:
    # Every run asks each question at least twice, so that every run can
    # show its answers repeat and reach the hermetic level.
    if repeats < 2:
        raise ValueError(f"{name}: repeats = {repeats}; every spec needs 2 or more")
    version, endpoint = ENGINES[engine]
    info = QWEN[model]
    title = info["name"]
    served = title.lower() + served_suffix
    if engine in ("llama.cpp", "ollama"):
        path = f"../../models/{title.lower()}-{precision}.gguf"
        if engine == "llama.cpp" and precision == "fp16" and "gguf_fp16_sha256" in info:
            pin = f'sha256 = "{info["gguf_fp16_sha256"]}"'
        elif engine == "ollama" and precision == "fp16" and "weights_fp16" in info:
            pin = f'weights_sha256 = "{info["weights_fp16"]}"'
        elif Path(path).name in PINS["files"]:
            pin = f'weights_sha256 = "{PINS["files"][Path(path).name]}"'
        else:
            pin = 'weights_sha256 = ""   # fill in: hermeval weights <file>'
        form = f'format = "gguf"\nquantisation = "{precision}"'
    else:
        path = f"../../models/{title}"
        form = f'format = "safetensors"\nquantisation = "{precision}"'
        if "revision" in info:
            form += f'\nrevision = "{info["revision"]}"'
        directory = info.get("directory_sha256") or PINS["directories"].get(title)
        pin = (
            f'sha256 = "{directory}"'
            if directory
            else 'sha256 = ""   # fill in: the model directory\'s hash, from `check`'
        )
    settings = [
        "temperature = 0.0",
        "seed = 0",
        "top_p = 1.0",
        f"max_tokens = {max_tokens}",
        f"context_length = {context}",
        "stream = true",
    ]
    if engine != "llama.cpp":
        settings += ["logprobs = true", "top_logprobs = 5"]
    if engine == "llama.cpp":
        settings.append(f"cache_prompt = {'true' if cache_prompt else 'false'}")
    determinism = [f"repeats = {repeats}"]
    if engine == "ollama":
        determinism.append(f"cold_start = {'true' if cold_start else 'false'}")
    if order:
        determinism += ['order = "shuffled"', f"order_seed = {order}"]
    comment = "".join(f"# {line}\n" for line in note.splitlines()) if note else ""
    text = PINS["text"].get(f"{model}:{items}{prompt_variant}")
    text_pin = (
        f'text_sha256 = "{text}"'
        if text
        else 'text_sha256 = ""   # fill in from `hermeval check`; the same on every engine'
    )
    if engine in TOKENIZING:
        tokens = PINS["tokens"].get(
            f"{model}:{items}:{engine}{tokens_variant}{prompt_variant}"
        )
        text_pin += (
            f'\ntokens_sha256 = "{tokens}"'
            if tokens
            else '\ntokens_sha256 = ""   # fill in from `hermeval check` with the engine running'
        )
    return f'''# Written by make-specs.py; change that file, not this one.
{comment}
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

[model]
name = "{title}"
served_name = "{served}"
{form}
{pin}

[dataset]
name = "gsm8k"
split = "test"
items = {items}
sha256 = "{GSM8K}"
licence = "MIT"

[prompt]
{f'system = "{system}"{chr(10)}' if system else ""}template = "{template}"
render = "hermeval"
{text_pin}

[settings]
{chr(10).join(settings)}

[scoring]
method = "last_number"

[determinism]
{chr(10).join(determinism)}

[batching]
concurrency = {concurrency}

[hardware]
{HARDWARE[hardware]}
'''


# E9: MMLU's elementary mathematics questions (MIT), saved with `datasets`
# 5.2.0 from cais/mmlu at this revision as lm-evaluation-harness loads them,
# and the harness's own task files (lm-evaluation-harness 0.4.13, MIT), in
# tasks/.
MMLU = {
    "items": 378,
    "sha256": "a34661552c55793c695284cd65ea7608329ba2aa4dff01fcc418bf253bab3609",
    "revision": "c30699e8356da336a370243923dbaf21066bb9fe",
}
HARNESS_VERSION = "0.4.13"


def harness_spec(name: str, flags: str, note: str = "") -> str:
    """MMLU elementary mathematics from the harness's task file, multiple
    choice by probability, on vLLM with Qwen2.5-1.5B-Instruct in bf16. The
    tokens and the task files' hash are left empty: `hermeval check` offers
    them on the machine with vLLM running, and run-e7-e9.sh writes them in
    before the run (and they are then recorded in pins.json)."""
    info = QWEN["1.5b"]
    version, endpoint = ENGINES["vllm"]
    tokens = PINS["tokens"].get(f"1.5b:mmlu:{MMLU['items']}:vllm", "")
    task = PINS.get("tasks", {}).get("mmlu_elementary_mathematics", "")
    comment = "".join(f"# {line}\n" for line in note.splitlines()) if note else ""
    return f'''# Written by make-specs.py; change that file, not this one.
{comment}
[run]
name = "{name}"

[local]
endpoint = "{endpoint}"
dataset_path = "../../data/mmlu_elementary_mathematics-test.jsonl"
model_path = "../../models/{info["name"]}"
task_path = "../../tasks/mmlu_elementary_mathematics.yaml"

[engine]
name = "vllm"
version = "{version}"
flags = "{flags}"

[model]
name = "{info["name"]}"
served_name = "{info["name"].lower()}"
format = "safetensors"
quantisation = "bf16"
revision = "{info["revision"]}"
sha256 = "{info["directory_sha256"]}"

[dataset]
name = "cais/mmlu elementary_mathematics"
split = "test"
items = {MMLU["items"]}
sha256 = "{MMLU["sha256"]}"   # cais/mmlu at revision {MMLU["revision"][:8]}
licence = "MIT"

[task]
source = "lm-evaluation-harness"
name = "mmlu_elementary_mathematics"
version = "1.0"
harness_version = "{HARNESS_VERSION}"
sha256 = "{task}"

[prompt]
template = "{{question}}"
render = "plain"
tokens_sha256 = "{tokens}"

[settings]
temperature = 0.0
seed = 0
context_length = 4096

[determinism]
repeats = 2

[batching]
concurrency = 1

[hardware]
{HARDWARE["rtx4090"]}
'''


def experiments() -> dict[str, list[tuple[str, str]]]:
    found: dict[str, list[tuple[str, str]]] = {}

    def add(folder: str, name: str, text: str) -> None:
        found.setdefault(folder, []).append((name, text))

    # E1, precision (W1): the same weights in fp16 on every engine, and
    # llama.cpp in bf16, to separate the engine from the number format.
    for size in ("1.5b", "7b"):
        prefix = "" if size == "1.5b" else "7b-"
        add("e1-precision", f"{prefix}p1-vllm-fp16", spec(
            f"{prefix}p1-vllm-fp16", "vllm", size, "fp16", repeats=3,
            flags=f"{VLLM} --dtype float16 --no-enable-prefix-caching",
        ))  # fmt: skip
        add("e1-precision", f"{prefix}p2-sglang-fp16", spec(
            f"{prefix}p2-sglang-fp16", "sglang", size, "fp16", repeats=3,
            flags=f"{SGLANG} --dtype float16 --disable-radix-cache",
            note="Run inside `nix develop .#sglang`.",
        ))  # fmt: skip
        add("e1-precision", f"{prefix}p3-llamacpp-bf16", spec(
            f"{prefix}p3-llamacpp-bf16", "llama.cpp", size, "bf16", repeats=3, flags=LLAMA,
            note="The bf16 GGUF is converted on the machine from the pinned safetensors\n"
            "with llama.cpp's convert_hf_to_gguf.py --outtype bf16 (build 9190).",
        ))  # fmt: skip
        add("e1-precision", f"{prefix}p0-llamacpp-fp16", spec(
            f"{prefix}p0-llamacpp-fp16", "llama.cpp", size, "fp16", repeats=3, flags=LLAMA,
            note="The baseline again, on this machine and hermeval version.",
        ))  # fmt: skip
        add("e1-precision", f"{prefix}p4-vllm-bf16", spec(
            f"{prefix}p4-vllm-bf16", "vllm", size, "bf16", repeats=3,
            flags=f"{VLLM} --dtype bfloat16 --no-enable-prefix-caching",
            note="vLLM in bf16 again, with the prefix cache off, beside p1.",
        ))  # fmt: skip

    add("e1-precision", "p5-ollama-fp16", spec(
        "p5-ollama-fp16", "ollama", "1.5b", "fp16", repeats=2, flags="OLLAMA_NUM_PARALLEL=1",
        note="Ollama on the same fp16 GGUF as p0: the RTX 4090 partner of E6's x-ollama-fp16.",
    ))  # fmt: skip

    # E2, the reference engine (W2): transformers, one request at a time.
    add("e2-reference", "r1-reference-fp32", spec(
        "r1-reference-fp32", "transformers", "1.5b", "fp32", repeats=2,
        flags="hermeval reference-server --dtype float32",
    ))  # fmt: skip
    for dtype, short in (("bfloat16", "bf16"), ("float16", "fp16")):
        add("e2-reference", f"r2-reference-{short}", spec(
            f"r2-reference-{short}", "transformers", "1.5b", short,
            flags=f"hermeval reference-server --dtype {dtype}",
        ))  # fmt: skip
    add("e2-reference", "7b-r1-reference-fp32", spec(
        "7b-r1-reference-fp32", "transformers", "7b", "fp32", repeats=2, hardware="a40",
        flags="hermeval reference-server --dtype float32",
        note="fp32 7B needs about 30 GB: on the A40 (48 GB), not the RTX 4090.",
    ))  # fmt: skip

    # E3, other models (W3): Mistral-7B-Instruct-v0.3, whose prompts start
    # with a start token (the case reference 1 found Ollama adding a second
    # one; it used Llama 3.1, which is gated, so Mistral stands in), and
    # DeepSeek-R1-Distill-Qwen-7B, a reasoning model with long answers (the
    # case of reference 1's 16.6 points).
    add("e3-models", "m1-llamacpp-fp16", spec(
        "m1-llamacpp-fp16", "llama.cpp", "mistral-7b", "fp16", repeats=3, flags=LLAMA,
    ))  # fmt: skip
    add("e3-models", "m5-llamacpp-fp16-one-start-token", spec(
        "m5-llamacpp-fp16-one-start-token", "llama.cpp", "mistral-7b", "fp16", repeats=3,
        flags=f"{LLAMA} {ONE_BOS}", tokens_variant=":one-start-token",
        note="m1 with one start token: llama.cpp's own is turned off, so the prompt\n"
        "starts as the chat template writes it. Separates the engine from the doubled token.",
    ))  # fmt: skip
    add("e3-models", "m2-ollama-fp16", spec(
        "m2-ollama-fp16", "ollama", "mistral-7b", "fp16", flags="OLLAMA_NUM_PARALLEL=1",
        note="The Modelfile sets repeat_penalty 1.0; raw mode, as reference 1 ran it.",
    ))  # fmt: skip
    add("e3-models", "m3-vllm-bf16", spec(
        "m3-vllm-bf16", "vllm", "mistral-7b", "bf16", repeats=3,
        flags=f"{VLLM} --dtype bfloat16 --no-enable-prefix-caching",
    ))  # fmt: skip
    add("e3-models", "m4-reference-bf16", spec(
        "m4-reference-bf16", "transformers", "mistral-7b", "bf16",
        flags="hermeval reference-server --dtype bfloat16",
        note="bf16, since fp32 7B does not fit 24 GB.",
    ))  # fmt: skip
    long = {"items": 300, "max_tokens": 8192, "context": 10240}
    llama_long = "-c 10240 -np 1 -ngl 99"
    add("e3-models", "d1-llamacpp-fp16", spec(
        "d1-llamacpp-fp16", "llama.cpp", "r1-7b", "fp16", flags=llama_long, **long,
    ))  # fmt: skip
    add("e3-models", "d2-ollama-fp16", spec(
        "d2-ollama-fp16", "ollama", "r1-7b", "fp16", flags="OLLAMA_NUM_PARALLEL=1",
        note="repeat_penalty 1.0 in the Modelfile.", **long,
    ))  # fmt: skip
    add("e3-models", "d3-ollama-fp16-default-penalty", spec(
        "d3-ollama-fp16-default-penalty", "ollama", "r1-7b", "fp16",
        flags="OLLAMA_NUM_PARALLEL=1", served_suffix="-default-penalty",
        note="No repeat_penalty line: Ollama's default, reference 1's 11.7 points.", **long,
    ))  # fmt: skip
    add("e3-models", "d4-vllm-bf16", spec(
        "d4-vllm-bf16", "vllm", "r1-7b", "bf16",
        flags="VLLM_USE_FLASHINFER_SAMPLER=0 --max-model-len 10240 --seed 0 "
        "--dtype bfloat16 --no-enable-prefix-caching", **long,
    ))  # fmt: skip

    add("e3-models", "d5-llamacpp-fp16-one-start-token", spec(
        "d5-llamacpp-fp16-one-start-token", "llama.cpp", "r1-7b", "fp16",
        flags=f"{llama_long} {ONE_BOS}", tokens_variant=":one-start-token",
        note="d1 with one start token, as m5 is m1.", **long,
    ))  # fmt: skip

    # E4, batch invariance (W5): each deterministic mode at 1, 8 and 32
    # requests in flight; batch-invariant answers are the same at all three.
    for concurrency in (1, 8, 32):
        add("e4-batch-invariance", f"b-vllm-invariant-c{concurrency}", spec(
            f"b-vllm-invariant-c{concurrency}", "vllm", "1.5b", "bf16", repeats=2,
            concurrency=concurrency,
            flags=f"VLLM_BATCH_INVARIANT=1 {VLLM} --dtype bfloat16 --no-enable-prefix-caching",
        ))  # fmt: skip
        add("e4-batch-invariance", f"b-sglang-deterministic-c{concurrency}", spec(
            f"b-sglang-deterministic-c{concurrency}", "sglang", "1.5b", "bf16", repeats=2,
            concurrency=concurrency,
            flags=f"{SGLANG} --dtype bfloat16 --enable-deterministic-inference",
            note="Run inside `nix develop .#sglang`.",
        ))  # fmt: skip

    # E5, request order (W6): shuffled orders with and without reuse.
    for seed in (1, 2):
        add("e5-order", f"o-vllm-prefix-cache-shuffled-{seed}", spec(
            f"o-vllm-prefix-cache-shuffled-{seed}", "vllm", "1.5b", "bf16",
            repeats=2, order=str(seed),
            flags=f"{VLLM} --dtype bfloat16",
        ))  # fmt: skip
    add("e5-order", "o-vllm-file-order", spec(
        "o-vllm-file-order", "vllm", "1.5b", "bf16", repeats=2,
        flags=f"{VLLM} --dtype bfloat16",
        note="Run 06 of the first GPU runs, again: the file order, prefix cache on.",
    ))  # fmt: skip
    add("e5-order", "o-vllm-no-prefix-cache-shuffled-1", spec(
        "o-vllm-no-prefix-cache-shuffled-1", "vllm", "1.5b", "bf16", order="1",
        flags=f"{VLLM} --dtype bfloat16 --no-enable-prefix-caching",
    ))  # fmt: skip
    add("e5-order", "o-llamacpp-prompt-cache-shuffled-1", spec(
        "o-llamacpp-prompt-cache-shuffled-1", "llama.cpp", "1.5b", "fp16", order="1",
        flags=LLAMA, cache_prompt=True,
    ))  # fmt: skip
    add("e5-order", "o-llamacpp-shuffled-1", spec(
        "o-llamacpp-shuffled-1", "llama.cpp", "1.5b", "fp16", order="1", flags=LLAMA,
    ))  # fmt: skip

    # E6, a second GPU architecture: the core runs on an A40 (Ampere).
    core = [
        ("x-llamacpp-fp16", "llama.cpp", "fp16", LLAMA, 2, 1),
        ("x-ollama-fp16", "ollama", "fp16", "OLLAMA_NUM_PARALLEL=1", 2, 1),
        ("x-vllm-bf16", "vllm", "bf16", f"{VLLM} --dtype bfloat16 --no-enable-prefix-caching", 2, 1),
        ("x-vllm-fp16", "vllm", "fp16", f"{VLLM} --dtype float16 --no-enable-prefix-caching", 2, 1),
        ("x-vllm-invariant-c32", "vllm", "bf16",
         f"VLLM_BATCH_INVARIANT=1 {VLLM} --dtype bfloat16 --no-enable-prefix-caching", 2, 32),
        ("x-sglang-deterministic-c32", "sglang", "bf16",
         f"{SGLANG} --dtype bfloat16 --enable-deterministic-inference", 2, 32),
        ("x-reference-fp32", "transformers", "fp32", "hermeval reference-server --dtype float32", 2, 1),
    ]  # fmt: skip
    # The 7B model's fp32 reference runs on the A40 (it does not fit the RTX
    # 4090), so vLLM runs beside it on the same GPU: E2 at 7B without the
    # hardware in the comparison, and E6's 7B pair with the RTX 4090.
    for precision, dtype in (("fp16", "float16"), ("bf16", "bfloat16")):
        add("e6-architecture", f"7b-x-vllm-{precision}", spec(
            f"7b-x-vllm-{precision}", "vllm", "7b", precision, repeats=2, hardware="a40",
            flags=f"{VLLM} --dtype {dtype} --no-enable-prefix-caching",
        ))  # fmt: skip
    for name, engine, precision, flags, repeats, concurrency in core:
        add("e6-architecture", name, spec(
            name, engine, "1.5b", precision, flags=flags, repeats=repeats,
            concurrency=concurrency, hardware="a40",
        ))  # fmt: skip

    # Greedy vLLM (added 19 November, after the runs; README.md, change 6).
    # vLLM applies the sampling defaults in the model's generation_config.json
    # unless told not to; Qwen2.5's set a repetition penalty (1.1 at 1.5B,
    # 1.05 at 7B), which the request does not override. Every other engine
    # here decodes plainly greedy. These repeat E1's and E2's vLLM runs with
    # vLLM's own defaults (`--generation-config vllm`), so the comparison is
    # the engine and the number format alone.
    greedy = "--generation-config vllm"
    for size, prefix in (("1.5b", ""), ("7b", "7b-")):
        for short, dtype, base in (
            ("fp16", "float16", "p1"),
            ("bf16", "bfloat16", "p4"),
        ):
            add("e1-precision", f"{prefix}{base}-vllm-{short}-greedy", spec(
                f"{prefix}{base}-vllm-{short}-greedy", "vllm", size, short, repeats=2,
                flags=f"{VLLM} --dtype {dtype} --no-enable-prefix-caching {greedy}",
                note=f"{prefix}{base} without the model's repetition penalty (README.md, change 6).",
            ))  # fmt: skip
    for short, dtype in (("fp16", "float16"), ("bf16", "bfloat16")):
        add("e6-architecture", f"7b-x-vllm-{short}-greedy", spec(
            f"7b-x-vllm-{short}-greedy", "vllm", "7b", short, repeats=2, hardware="a40",
            flags=f"{VLLM} --dtype {dtype} --no-enable-prefix-caching {greedy}",
            note=f"7b-x-vllm-{short} without the model's repetition penalty (README.md, change 6).",
        ))  # fmt: skip

    # E8, prompt format against engine (§5.10; added 19 November, README
    # change 7): llama.cpp in fp16 at 1.5B with the instruction moved out of
    # the system message, the "step by step" sentence dropped, or both. The
    # fourth format is p0's, and E1's and E2's runs on that format are the
    # engine half. Every format keeps "End with the final number alone on
    # the last line." so the answers are scored the same way.
    last = "End with the final number alone on the last line."
    step = "Solve the problem step by step."
    formats = [
        ("f2-system-no-step", last, "{question}", ":f2"),
        ("f3-user-step", "", f"{step} {last}\\n\\n{{question}}", ":f3"),
        ("f4-user-no-step", "", f"{last}\\n\\n{{question}}", ":f4"),
    ]
    for name, system, template, variant in formats:
        add("e8-format", name, spec(
            name, "llama.cpp", "1.5b", "fp16", flags=LLAMA,
            system=system, template=template, prompt_variant=variant,
            note="E8: p0 with another prompt format (README.md, change 7).",
        ))  # fmt: skip

    # E9, parity with lm-evaluation-harness (§5.7): hermeval and the harness
    # ask the same vLLM server, one request at a time, prefix cache off.
    off = f"{VLLM} --dtype bfloat16 --no-enable-prefix-caching"
    add("e9-parity", "mmlu-vllm-bf16", harness_spec(
        "mmlu-vllm-bf16", off,
        note="hermeval's half of E9; run-e7-e9.sh runs the harness against the same server.",
    ))  # fmt: skip
    # E7, a GPU case: vLLM's prefix cache left on (its default). The spec
    # says so honestly; `check` is expected to warn. The other E7 GPU case,
    # the spec above checked against a server started with the cache on, is
    # a misdeclared flag, and `check` is expected to block it.
    add("e7-errors", "vllm-prefix-cache-on", harness_spec(
        "vllm-prefix-cache-on", f"{VLLM} --dtype bfloat16",
        note="E7: vLLM with its prefix cache on (the default). Only `check` runs on it.",
    ))  # fmt: skip
    return found


if __name__ == "__main__":
    total = 0
    for folder, specs in experiments().items():
        directory = HERE / "specs" / folder
        directory.mkdir(parents=True, exist_ok=True)
        for name, text in specs:
            (directory / f"{name}.toml").write_text(text)
        total += len(specs)
        print(f"{len(specs):3} specs in specs/{folder}")
    print(f"{total} specs")
