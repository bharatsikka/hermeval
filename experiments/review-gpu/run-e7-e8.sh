#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
#
# E8 (prompt format against engine) and E7's remaining cases (README.md,
# change 7), on the RTX 4090, after the other runs:
#
#   nix develop .#gpu -c experiments/review-gpu/run-e7-e8.sh HARNESS_PYTHON
#
# HARNESS_PYTHON is the Python of an environment with lm-evaluation-harness
# 0.4.13 and its API and Hugging Face extras (`uv pip install
# "lm-eval[api,hf]==0.4.13"`). Needs the Qwen2.5-1.5B fp16 and q8_0 GGUF
# files in models/ (see README.md) and the Qwen2.5-1.5B-Instruct directory
# for the harness's tokenizer.
#
# E8: each of specs/e8-format/*.toml through run.sh, first with
# --check-only to take the prompt's hashes `check` offers (as run.sh's specs
# were pinned on the machine), then the run.
#
# E7: an honest spec (p0, or p5 for Ollama) checked against an engine
# started wrongly, as a user might: the wrong weights file (q8_0 where the
# spec says fp16), a shorter context than declared, Ollama's default
# repetition penalty (a Modelfile without `repeat_penalty 1.0`), and a
# dataset file that differs from the declared one. For each engine
# misconfiguration, lm-evaluation-harness runs GSM8K (its own task, first
# 250 questions) against the same server, to show what it reports; to
# Ollama it sends text (`tokenized_requests=False`), since Ollama's
# /v1/completions takes no lists of token ids. The
# correctly started llama.cpp is checked and run through the harness too,
# as the control.
#
# Results go to results/e8-format/ and results/e7-errors/, logs to logs/.
set -uo pipefail
HARNESS=${1:?the Python of an environment with lm-evaluation-harness}
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE" || exit 1
mkdir -p logs results/e8-format results/e7-errors
OUT=results/e7-errors
P0=specs/e1-precision/p0-llamacpp-fp16.toml
P5=specs/e1-precision/p5-ollama-fp16.toml
M=$HERE/models
TOKENIZER=$M/Qwen2.5-1.5B-Instruct
SERVED=qwen2.5-1.5b-instruct
export OLLAMA_MODELS=${OLLAMA_MODELS:-/workspace/ollama-models}

say() { echo "=== $(date -u +%H:%M:%S) $*"; }

say "begin: $(git -C "$HERE/../.." log --oneline -1); hermeval $(hermeval --version 2>&1 | tail -1); lm-eval $("$HARNESS" -c 'import importlib.metadata as m; print(m.version("lm_eval"))')"

# --- E8 -----------------------------------------------------------------
for spec in specs/e8-format/*.toml; do
  name=$(basename "$spec" .toml)
  ./run.sh --check-only "$spec" >/dev/null 2>&1
  for field in text_sha256 tokens_sha256; do
    value=$(sed -nE "s/.*Add to \[prompt\]: $field = \"([0-9a-f]{64})\".*/\1/p" "results/e8-format/$name.check.txt" | head -1)
    [ -n "$value" ] && sed -i "s/^$field = \"\".*$/$field = \"$value\"/" "$spec" && echo "$name: pinned $field = $value"
  done
  ./run.sh "$spec"
done

# --- E7 -----------------------------------------------------------------
wait_ready() {  # port
  for _ in $(seq 300); do
    curl -sf "127.0.0.1:$1/v1/models" >/dev/null && return 0
    kill -0 "$SERVER" 2>/dev/null || return 1
    sleep 2
  done
  return 1
}
stop_engine() {
  kill -- -"$SERVER" 2>/dev/null
  for _ in $(seq 30); do kill -0 "$SERVER" 2>/dev/null || break; sleep 1; done
  kill -9 -- -"$SERVER" 2>/dev/null
  sleep 3
}
llama() {  # log, model file, context
  setsid llama-server -m "$2" --host 127.0.0.1 --port 8080 --alias "$SERVED" -c "$3" -np 1 -ngl 99 >"$1" 2>&1 &
  SERVER=$!
  wait_ready 8080
}
ollama_with() {  # log, Modelfile
  setsid env OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NUM_PARALLEL=1 ollama serve >"$1" 2>&1 &
  SERVER=$!
  wait_ready 11434 || return 1
  (cd "$(dirname "$2")" && OLLAMA_HOST=127.0.0.1:11434 ollama create "$SERVED" -f "$(basename "$2")") >>"$1" 2>&1
}
harness() {  # case, base URL, extra model arguments (optional)
  "$HARNESS" -m lm_eval --model local-completions \
    --model_args "model=$SERVED,base_url=$2/v1/completions,tokenizer=$TOKENIZER${3:+,$3},num_concurrent=1,max_retries=3" \
    --tasks gsm8k --limit 250 --batch_size 1 --log_samples \
    --output_path "$OUT/harness-$1" >"logs/e7-harness-$1.log" 2>&1
  echo "harness $1 exit $?"; grep -E "gsm8k|exact_match" "logs/e7-harness-$1.log" | tail -3
}
case_() {  # case, spec, base URL, run the harness (yes or no), extra harness model arguments
  hermeval check "$2" >"$OUT/$1.check.txt" 2>&1
  echo "check $1 exit $?"; grep -E "^blocked|^warning|^level" "$OUT/$1.check.txt"
  [ "$4" = yes ] && harness "$1" "$3" "${5:-}"
}

say "E7 control: llama.cpp started as p0 declares"
llama logs/e7-control.server.log "$M/qwen2.5-1.5b-instruct-fp16.gguf" 4096 && case_ control "$P0" http://127.0.0.1:8080 yes
say "E7: a dataset file that differs from the declared one (one number changed)"
sed '1s/16 eggs/17 eggs/' data/gsm8k-test.jsonl >data/gsm8k-test-changed.jsonl
sed 's#dataset_path = "../../data/gsm8k-test.jsonl"#dataset_path = "../../data/gsm8k-test-changed.jsonl"#' "$P0" >specs/e1-precision/.e7-changed-dataset.toml
case_ changed-dataset specs/e1-precision/.e7-changed-dataset.toml http://127.0.0.1:8080 no
rm -f specs/e1-precision/.e7-changed-dataset.toml data/gsm8k-test-changed.jsonl
stop_engine

say "E7: the wrong weights (q8_0 where the spec says fp16)"
llama logs/e7-wrong-weights.server.log "$M/qwen2.5-1.5b-instruct-q8_0.gguf" 4096 && case_ wrong-weights "$P0" http://127.0.0.1:8080 yes
stop_engine

say "E7: a shorter context than declared (2048 where the spec says 4096)"
llama logs/e7-short-context.server.log "$M/qwen2.5-1.5b-instruct-fp16.gguf" 2048 && case_ short-context "$P0" http://127.0.0.1:8080 yes
stop_engine

say "E7: Ollama's default repetition penalty (no repeat_penalty in the Modelfile)"
mkdir -p /workspace/e7-ollama
printf 'FROM %s\n' "$M/qwen2.5-1.5b-instruct-fp16.gguf" >/workspace/e7-ollama/Modelfile.default-penalty
ollama_with logs/e7-ollama-default-penalty.server.log /workspace/e7-ollama/Modelfile.default-penalty && case_ ollama-default-penalty "$P5" http://127.0.0.1:11434 yes tokenized_requests=False
stop_engine
say "done"
