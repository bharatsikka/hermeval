#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
#
# E9 (parity with lm-evaluation-harness) and E7's GPU case (vLLM's prefix
# cache), on the GPU machine, after run.sh has finished:
#
#   nix develop .#gpu -c experiments/review-gpu/run-e7-e9.sh HARNESS_PYTHON
#
# HARNESS_PYTHON is the Python of an environment with lm-evaluation-harness
# 0.4.13 and its API and Hugging Face extras (`uv pip install
# "lm-eval[api,hf]==0.4.13"`). Needs
# data/mmlu_elementary_mathematics-test.jsonl (see README.md, E9).
#
# 1. vLLM with its prefix cache off, as the E9 spec says. `hermeval check`
#    offers the prompt's tokens hash, which is written into the spec (as
#    run.sh's specs were pinned on the machine); then `hermeval run`, the
#    harness against the same server, one request at a time, and
#    `hermeval parity`.
# 2. vLLM with its prefix cache on (its default). `hermeval check` on the E9
#    spec, which says it is off: a misdeclared flag, expected to be blocked.
#    `hermeval check` on the E7 spec, which says it is on: expected to warn.
#    The harness again, unchanged: it is expected to run through.
#
# Results go to results/e9-parity/ and results/e7-errors/, logs to logs/.
set -uo pipefail
HARNESS=${1:?the Python of an environment with lm-evaluation-harness}
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$HERE" || exit 1
mkdir -p logs results/e9-parity results/e7-errors
E9=specs/e9-parity/mmlu-vllm-bf16.toml
E7=specs/e7-errors/vllm-prefix-cache-on.toml
MODEL=$HERE/models/Qwen2.5-1.5B-Instruct   # the specs' ../../models, from specs/<experiment>/
SERVED=qwen2.5-1.5b-instruct
VLLM_ARGS=(--max-model-len 4096 --seed 0 --dtype bfloat16)

say() { echo "=== $(date -u +%H:%M:%S) $*"; }

start_vllm() {  # log, extra arguments
  local log=$1; shift
  setsid env VLLM_USE_FLASHINFER_SAMPLER=0 "$ROOT/engines/vllm/.venv/bin/vllm" serve "$MODEL" \
    --served-model-name "$SERVED" --host 127.0.0.1 --port 8000 "${VLLM_ARGS[@]}" "$@" >"$log" 2>&1 &
  SERVER=$!
  for _ in $(seq 900); do
    curl -sf 127.0.0.1:8000/v1/models >/dev/null && return 0
    kill -0 "$SERVER" 2>/dev/null || return 1
    sleep 2
  done
  return 1
}

stop_vllm() {
  kill -- -"$SERVER" 2>/dev/null
  for _ in $(seq 30); do kill -0 "$SERVER" 2>/dev/null || break; sleep 1; done
  kill -9 -- -"$SERVER" 2>/dev/null
  sleep 3
}

harness() {  # output folder
  "$HARNESS" -m lm_eval --model local-completions \
    --model_args "model=$SERVED,base_url=http://127.0.0.1:8000/v1/completions,tokenizer=$MODEL,num_concurrent=1,max_retries=3" \
    --tasks mmlu_elementary_mathematics --num_fewshot 0 --batch_size 1 \
    --log_samples --output_path "$1"
}

say "begin: $(git -C "$ROOT" log --oneline -1); hermeval $(hermeval --version 2>&1 | tail -1); lm-eval $("$HARNESS" -c 'import importlib.metadata as m; print(m.version("lm_eval"))')"

say "vLLM, prefix cache off"
if ! start_vllm logs/e9-vllm-off.server.log --no-enable-prefix-caching; then
  say "ENGINE FAILED"; tail -20 logs/e9-vllm-off.server.log; stop_vllm; exit 1
fi
hermeval check "$E9" >results/e9-parity/mmlu-vllm-bf16.first-check.txt 2>&1
tokens=$(sed -nE 's/.*Add to \[prompt\]: tokens_sha256 = "([0-9a-f]{64})".*/\1/p' results/e9-parity/mmlu-vllm-bf16.first-check.txt | head -1)
if [ -n "$tokens" ]; then
  sed -i "s/^tokens_sha256 = \"\"$/tokens_sha256 = \"$tokens\"/" "$E9" "$E7"
  echo "pinned tokens_sha256 = $tokens"
fi
hermeval check "$E9" >results/e9-parity/mmlu-vllm-bf16.check.txt 2>&1
echo "check exit $?"; tail -2 results/e9-parity/mmlu-vllm-bf16.check.txt
say "start hermeval E9"
hermeval run "$E9" --out results/e9-parity >logs/mmlu-vllm-bf16.log 2>&1
say "end hermeval E9 (exit $?)"; tail -3 logs/mmlu-vllm-bf16.log
say "start harness, prefix cache off"
harness results/e9-parity/harness-prefix-off >logs/e9-harness-prefix-off.log 2>&1
say "end harness (exit $?)"; grep -E "acc" logs/e9-harness-prefix-off.log | tail -3
stop_vllm

run=$(ls -d results/e9-parity/mmlu-vllm-bf16-*/ | head -1)
samples=$(find results/e9-parity/harness-prefix-off -name 'samples_mmlu_elementary_mathematics_*.jsonl' | head -1)
hermeval parity "$run" "$samples" >results/e9-parity/parity.txt 2>&1
echo "parity exit $?"; cat results/e9-parity/parity.txt

say "vLLM, prefix cache on (its default)"
if ! start_vllm logs/e7-vllm-on.server.log; then
  say "ENGINE FAILED"; tail -20 logs/e7-vllm-on.server.log; stop_vllm; exit 1
fi
hermeval check "$E9" >results/e7-errors/declared-off-engine-on.check.txt 2>&1
echo "check (declared off, engine on) exit $?"; grep -iE "BLOCKED|prefix|level" results/e7-errors/declared-off-engine-on.check.txt
hermeval check "$E7" >results/e7-errors/vllm-prefix-cache-on.check.txt 2>&1
echo "check (declared on) exit $?"; grep -iE "BLOCKED|warn|prefix|level" results/e7-errors/vllm-prefix-cache-on.check.txt
say "start harness, prefix cache on"
harness results/e7-errors/harness-prefix-on >logs/e7-harness-prefix-on.log 2>&1
say "end harness (exit $?)"; grep -iE "acc|warn|prefix" logs/e7-harness-prefix-on.log | tail -5
stop_vllm
say "done"
