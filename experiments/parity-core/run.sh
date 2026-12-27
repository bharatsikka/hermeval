#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# The parity runs: hermeval's `suite core` against lm-evaluation-harness
# 0.4.13 on the reference engine (Qwen2.5-0.5B, fp32, CPU), compared
# question by question with `hermeval parity` (see README.md).
#
# Run from a clone of the repository, inside `nix develop`, after:
#   (cd engines/transformers && uv sync --locked)
#   (cd experiments/parity-core/harness && uv sync --locked)
#
#   experiments/parity-core/run.sh             # everything
#   LIMIT=3 experiments/parity-core/run.sh     # the first 3 questions per task
#
# The work runs in four lanes at once, each with its own reference server
# (the same build, weights and settings) on its own CPU cores, on ports
# 9100-9103 (some machine images keep 8000-8100 for their own proxies):
#
#   lane 0: hermeval GSM8K
#   lane 1: hermeval MMLU
#   lane 2: the harness's GSM8K, ARC (both tools) and MMLU humanities
#   lane 3: the harness's other MMLU groups (STEM, social sciences, other)
#
# THREADS (default: the machine's CPUs / 4) sets each server's threads;
# PROGRESS (default 300) the seconds between lines of each lane's progress.
# Resumable: run it again after a stop and each lane continues where it
# was. Work goes in experiments/parity-core/work (not in git); the
# comparison is written to experiments/parity-core/results.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
work="${WORK:-$here/work}"
limit="${LIMIT:-}"
lanes=4
cpus="$(nproc)"
threads="${THREADS:-$((cpus / lanes))}"
model_revision="060db6499f32faf8b98477b0a26969ef7d8b9987"
reference="$root/engines/transformers/.venv/bin"
harness="$here/harness/.venv/bin"
model="$work/models/Qwen2.5-0.5B"
mkdir -p "$work/logs"
cd "$work"

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

# 1. The model at its pinned commit, and the suite's data, checked against
#    the suite's lock.
if [ ! -f "$model/model.safetensors" ]; then
  say "downloading Qwen2.5-0.5B at $model_revision"
  "$reference/hf" download Qwen/Qwen2.5-0.5B --revision "$model_revision" \
    --local-dir "$model"
fi
# This experiment is core-1.0's: every command names it, so a newer default
# suite (core-1.1, from hermeval 0.8.0) does not change what it runs.
if [ ! -f data/core.lock.toml ]; then
  say "fetching core-1.0's data"
  hermeval suite fetch core-1.0 --out data
fi
hermeval suite verify core-1.0 --data data

# 2. One engine spec per lane: engine.toml with the lane's port, the model
#    path from here, the version the reference server will report (the
#    hermeval it is installed from), and this machine's hardware.
engine_version="hermeval-reference-$("$reference/python" -c 'import hermeval; print(hermeval.__version__)')"
for lane in $(seq 0 $((lanes - 1))); do
  port=$((9100 + lane))
  sed -e "s#127.0.0.1:[0-9]*#127.0.0.1:$port#" \
      -e "s#^model_path = .*#model_path = \"models/Qwen2.5-0.5B\"#" \
      -e "s#^version = \"hermeval-reference-.*\"#version = \"$engine_version\"#" \
      "$here/engine.toml" >"engine-$lane.toml"
  python3 - "engine-$lane.toml" <<'EOF'
import json, sys
from hermeval import preflight
seen = preflight.observed_hardware()
lines = ["", "[hardware]", "gpu_count = 0"]
if seen["cpu"]:
    lines.append(f"cpu = {json.dumps(seen['cpu'])}")
if seen.get("cpu_features"):
    lines.append(f"cpu_features = {json.dumps(seen['cpu_features'])}")
with open(sys.argv[1], "a") as spec:
    spec.write("\n".join(lines) + "\n")
EOF
done

# 3. The servers: lane N on port 9100+N, on CPUs N*THREADS..(N+1)*THREADS-1.
for lane in $(seq 0 $((lanes - 1))); do
  port=$((9100 + lane))
  if ! curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null; then
    first=$((lane * threads))
    say "reference server $lane: port $port, CPUs $first-$((first + threads - 1))"
    OMP_NUM_THREADS="$threads" MKL_NUM_THREADS="$threads" \
      taskset -c "$first-$((first + threads - 1))" \
      "$reference/hermeval" reference-server "$model" --port "$port" \
      --dtype float32 --device cpu --served-name qwen2.5-0.5b \
      >"logs/server-$lane.log" 2>&1 &
  fi
done
for lane in $(seq 0 $((lanes - 1))); do
  for _ in $(seq 1 120); do
    curl -sf "http://127.0.0.1:$((9100 + lane))/v1/models" >/dev/null && break
    sleep 5
  done
done

suite() { # lane benchmark
  hermeval suite core "engine-$1.toml" --suite core-1.0 --data data \
    --out "hermeval-$2" --only "$2" --repeats 2 ${limit:+--limit "$limit"}
}
harness_run() { # lane tasks
  local name="${2%%,*}"
  [ -f "harness-$name.done" ] && return 0
  HF_HOME="$work/hf-home" "$harness/lm_eval" --model local-completions \
    --model_args "model=qwen2.5-0.5b,base_url=http://127.0.0.1:$((9100 + $1))/v1/completions,tokenizer=$model,num_concurrent=1,max_retries=3,tokenized_requests=True" \
    --tasks "$2" --batch_size 1 --log_samples \
    --output_path "harness/$name" ${limit:+--limit "$limit"}
  touch "harness-$name.done"
}

# 4. The lanes, at once.
say "starting the lanes ($threads threads each)"
pids=()
(suite 0 gsm8k >logs/lane-0.log 2>&1) & pids+=($!)
(suite 1 mmlu >logs/lane-1.log 2>&1) & pids+=($!)
(harness_run 2 gsm8k && suite 2 arc_challenge && harness_run 2 arc_challenge &&
  harness_run 2 mmlu_humanities) >logs/lane-2.log 2>&1 & pids+=($!)
(harness_run 3 mmlu_stem && harness_run 3 mmlu_social_sciences &&
  harness_run 3 mmlu_other) >logs/lane-3.log 2>&1 & pids+=($!)
# Every PROGRESS seconds (default 300), each lane's latest line, so a long
# run (in CI, say) shows it is moving; the lanes write to their own logs.
(
  while sleep "${PROGRESS:-300}"; do
    for lane in 0 1 2 3; do
      line="$(tail -c 2000 "logs/lane-$lane.log" 2>/dev/null | tr '\r' '\n' | grep -v '^[[:space:]]*$' | tail -1 | cut -c1-160 || true)"
      say "lane $lane: ${line:-(no output yet)}"
    done
  done
) & progress=$!
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
kill "$progress" 2>/dev/null || true
[ "$failed" = 0 ] || { say "a lane failed: see $work/logs"; exit 1; }

# 5. The comparison, task by task.
say "comparing"
python3 "$here/compare.py" "$work" "$here/results${limit:+-limit$limit}"
say "done"
