#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# The SentencePiece check (see README.md): Mistral-7B-Instruct-v0.3, whose
# tokenizer gives a word with its space one token after a word and two at
# the start of a text, on vLLM (bf16, one GPU, one request at a time), asked
# by both tools: Winogrande's first 300 questions, TruthfulQA mc1's first
# 200 and core-1.0's ARC-Challenge's first 200.
#
# Run from a clone of the repository, inside `nix develop`, on a machine
# with an NVIDIA GPU, after:
#   (cd engines/vllm && uv sync --locked)
#   (cd experiments/parity-core/harness && uv sync --locked)
#
#   experiments/parity-core-1.1/run-gpu.sh
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
work="${WORK:-$here/work-gpu}"
scale="${LIMIT:-}"  # LIMIT=3: 3 questions per task, for a quick try
revision="c170c708c41dac9275d15a8fff4eca08d52bab71"
vllm="$root/engines/vllm/.venv/bin"
harness="$root/experiments/parity-core/harness/.venv/bin"
model="$work/models/Mistral-7B-Instruct-v0.3"
served="mistral-7b-instruct-v0.3"
port=9200
mkdir -p "$work/logs"
cd "$work"

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

# 1. The model's shards and tokenizer at the revision review-gpu used,
#    checked against the SHA-256 Mistral publishes for each (as there).
if [ ! -f "$model/.checked" ]; then
  say "downloading Mistral-7B-Instruct-v0.3 at $revision"
  "$vllm/hf" download mistralai/Mistral-7B-Instruct-v0.3 --revision "$revision" \
    --local-dir "$model" model-00001-of-00003.safetensors \
    model-00002-of-00003.safetensors model-00003-of-00003.safetensors \
    "model.safetensors.index.json" "config.json" "generation_config.json" \
    "tokenizer.json" "tokenizer.model" "tokenizer_config.json" "special_tokens_map.json"
  (cd "$model" && sha256sum -c - <<'EOF'
ce6fb6f6f4d0183f4813cbf4ece24109da629a08d4210da46f77e1d8b0bd5c19  model-00001-of-00003.safetensors
8c0e72f148366b6a3709e002a98706a33d31aec8515090c856c95b2044f92ae0  model-00002-of-00003.safetensors
905dd405363e43d95779c1c1155a2dbfd36155914ae95dbd934e12e490cfb4ca  model-00003-of-00003.safetensors
37f00374dea48658ee8f5d0f21895b9bc55cb0103939607c8185bfd1c6ca1f89  tokenizer.model
EOF
  )
  touch "$model/.checked"
fi
if [ ! -f data/core.lock.toml ]; then
  hermeval suite fetch core-1.1 --out data
fi
hermeval suite verify core-1.1 --data data

# 2. vLLM: bf16, the Hugging Face tokenizer (as the harness's), no prefix
#    cache, one sequence at a time.
version="$("$vllm/python" -c 'import vllm; print(vllm.__version__)')"
flags="--dtype bfloat16 --seed 0 --max-model-len 4096 --max-num-seqs 1 --no-enable-prefix-caching --tokenizer-mode hf"
if ! curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null; then
  say "starting vLLM $version"
  # shellcheck disable=SC2086
  VLLM_USE_FLASHINFER_SAMPLER=0 "$vllm/vllm" serve "$model" \
    --served-model-name "$served" --host 127.0.0.1 --port "$port" $flags \
    >logs/vllm.log 2>&1 &
  for _ in $(seq 1 180); do
    curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null && break
    sleep 5
  done
fi
cat >engine.toml <<EOF
[local]
endpoint = "http://127.0.0.1:$port/v1"
model_path = "models/Mistral-7B-Instruct-v0.3"

[engine]
name = "vllm"
version = "$version"
flags = "vllm serve $flags (VLLM_USE_FLASHINFER_SAMPLER=0)"

[model]
name = "Mistral-7B-Instruct-v0.3"
served_name = "$served"
format = "safetensors"
quantisation = "bf16"
revision = "$revision"
sha256 = "$(hermeval weights "$model" | awk '/^sha256/ {print $2}')"

[batching]
concurrency = 1
EOF
python3 - engine.toml <<'EOF'
import json, sys
from hermeval import preflight
seen = preflight.observed_hardware()
lines = ["", "[hardware]"]
for key in ("gpu_count", "gpu_model", "gpu_driver", "cpu"):
    if seen.get(key) is not None:
        lines.append(f"{key} = {json.dumps(seen[key])}")
with open(sys.argv[1], "a") as spec:
    spec.write("\n".join(lines) + "\n")
EOF

# 3. Both tools, one task at a time against the same server.
run_task() { # suite benchmark harness-task limit
  local limit="${scale:-$4}" start
  start="$(date +%s)"
  hermeval suite core engine.toml --suite "$1" --data data --out "hermeval-$3" \
    --only "$2" --repeats 1 --limit "$limit"
  if [ ! -f "harness-$3.done" ]; then
    HF_HOME="$work/hf-home" "$harness/lm_eval" --model local-completions \
      --model_args "model=$served,base_url=http://127.0.0.1:$port/v1/completions,tokenizer=$model,num_concurrent=1,max_retries=3,tokenized_requests=True,add_bos_token=True" \
      --tasks "$3" --batch_size 1 --log_samples --output_path "harness/$3" --limit "$limit"
    touch "harness-$3.done"
  fi
  echo "$3 $(($(date +%s) - start))" >>logs/seconds.txt
}
run_task core-1.1 winogrande winogrande 300 >logs/winogrande.log 2>&1
run_task core-1.1 truthfulqa_mc1 truthfulqa_mc1 200 >logs/truthfulqa_mc1.log 2>&1
run_task core-1.0 arc_challenge arc_challenge 200 >logs/arc_challenge.log 2>&1

# 4. The comparisons.
results="$here/results-gpu${scale:+-limit$scale}"
python3 "$here/compare.py" "$work" "$results"
ADD_BOS_TOKEN=1 "$harness/python" "$here/tokens.py" "$work" "$model" "$results"
cp logs/seconds.txt "$results/"
say "done"
