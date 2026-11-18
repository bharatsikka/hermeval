#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
#
# Run specs from this folder on the GPU machine, one engine at a time:
#
#   nix develop .#gpu -c experiments/review-gpu/run.sh specs/e1-precision/p0-llamacpp-fp16.toml ...
#   nix develop .#sglang -c experiments/review-gpu/run.sh specs/e4-batch-invariance/b-sglang-*.toml
#
# For each spec it starts the engine the spec names, with the spec's flags,
# on the spec's model, waits until it answers, runs `hermeval check` (kept
# beside the results as <name>.check.txt), then `hermeval run`, and stops
# the engine. A spec whose results are complete is skipped, so the script
# can be run again after an interruption. With --check-only it starts each
# engine, runs `hermeval check` and stops: the live test of the checks that
# read the engine's process.
#
# Paths are relative to this folder. Results go to results/<experiment>/,
# logs to logs/. Engines: llama.cpp, Ollama (models made from ollama/
# Modelfile.<served name>, in $OLLAMA_MODELS), vLLM and SGLang (their
# locked environments under engines/), and hermeval's reference server
# (engines/transformers).
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
cd "$HERE" || exit 1
mkdir -p logs results
CHECK_ONLY=0
if [ "${1:-}" = "--check-only" ]; then CHECK_ONLY=1; shift; fi
export OLLAMA_MODELS=${OLLAMA_MODELS:-/workspace/ollama-models}

say() { echo "=== $(date -u +%H:%M:%S) $*"; }
field() {  # spec table.key
  python3 -c 'import sys, tomllib; t, k = sys.argv[2].split("."); print(tomllib.load(open(sys.argv[1], "rb")).get(t, {}).get(k, ""))' "$1" "$2"
}

wait_ready() {  # port
  for _ in $(seq 900); do
    curl -sf "127.0.0.1:$1/v1/models" >/dev/null && return 0
    kill -0 "$SERVER" 2>/dev/null || return 1
    sleep 2
  done
  return 1
}

stop_engine() {
  # Each engine runs in its own process group (setsid), workers included.
  kill -- -"$SERVER" 2>/dev/null
  for _ in $(seq 30); do kill -0 "$SERVER" 2>/dev/null || break; sleep 1; done
  kill -9 -- -"$SERVER" 2>/dev/null
  sleep 3
}

start_engine() {  # spec log
  local spec=$1 log=$2 engine flags model served port env=() args=() word
  engine=$(field "$spec" engine.name)
  flags=$(field "$spec" engine.flags)
  served=$(field "$spec" model.served_name)
  model=$(field "$spec" local.model_path)
  model=$(cd "$(dirname "$spec")" && realpath -s "$model")
  [ -e "$model" ] || { echo "no model at $model"; return 1; }
  port=$(field "$spec" local.endpoint | sed -E 's#.*:([0-9]+)/.*#\1#')
  for word in $flags; do
    if [[ $word == *=* && $word != -* && ${#args[@]} -eq 0 ]]; then env+=("$word"); else args+=("$word"); fi
  done
  case $engine in
    llama.cpp)
      setsid env "${env[@]}" llama-server -m "$model" --host 127.0.0.1 --port "$port" --alias "$served" "${args[@]}" >"$log" 2>&1 & ;;
    ollama)
      setsid env "${env[@]}" OLLAMA_HOST="127.0.0.1:$port" ollama serve >"$log" 2>&1 & ;;
    vllm)
      setsid env "${env[@]}" "$ROOT/engines/vllm/.venv/bin/vllm" serve "$model" --served-model-name "$served" --host 127.0.0.1 --port "$port" "${args[@]}" >"$log" 2>&1 & ;;
    sglang)
      setsid env "${env[@]}" "$ROOT/engines/sglang/.venv/bin/python" -m sglang.launch_server --model-path "$model" --served-model-name "$served" --host 127.0.0.1 --port "$port" "${args[@]}" >"$log" 2>&1 & ;;
    transformers)
      # flags = "hermeval reference-server --dtype ...": the words after the command.
      setsid env "${env[@]}" "$ROOT/engines/transformers/.venv/bin/hermeval" reference-server "$model" --served-name "$served" --host 127.0.0.1 --port "$port" "${args[@]:2}" >"$log" 2>&1 & ;;
    *) echo "no launcher for engine $engine"; return 1 ;;
  esac
  SERVER=$!
  wait_ready "$port" || return 1
  if [ "$engine" = ollama ]; then
    (cd ollama && OLLAMA_HOST="127.0.0.1:$port" ollama create "$served" -f "Modelfile.$served") >>"$log" 2>&1 || return 1
  fi
}

run_spec() {  # spec
  local spec name experiment out label hash status
  spec=$(realpath -s "$1")
  name=$(basename "$spec" .toml)
  experiment=$(basename "$(dirname "$spec")")
  out=results/$experiment
  label=$(field "$spec" run.name)
  hash=$(hermeval hash "$spec" | head -1 | cut -c1-12)
  if [ "$CHECK_ONLY" = 0 ] && [ -e "$out/$label-$hash/summary.json" ]; then say "skip $name (complete)"; return; fi
  say "start $name"
  if ! start_engine "$spec" "logs/$name.server.log"; then
    say "ENGINE FAILED $name"; tail -20 "logs/$name.server.log"; stop_engine; return
  fi
  mkdir -p "$out"
  hermeval check "$spec" >"$out/$name.check.txt" 2>&1
  echo "check exit $?"
  if [ "$CHECK_ONLY" = 1 ]; then cat "$out/$name.check.txt"; stop_engine; return; fi
  hermeval run "$spec" --out "$out" >"logs/$name.log" 2>&1
  status=$?
  say "end $name (exit $status)"
  tail -3 "logs/$name.log"
  stop_engine
}

say "begin: $(git -C "$ROOT" log --oneline -1); hermeval $(hermeval --version 2>&1 | tail -1)"
for spec in "$@"; do run_spec "$spec"; done
say "done"
