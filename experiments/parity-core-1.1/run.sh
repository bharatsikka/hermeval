#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# core-1.1's parity runs: hermeval's `suite core --suite core-1.1` against
# lm-evaluation-harness 0.4.13 on Winogrande and TruthfulQA (mc1, mc2), on
# the reference engine (Qwen2.5-0.5B, fp32, CPU), and core-1.0's ARC asked
# again with this code against the archived parity run (see README.md).
#
# Run from a clone of the repository, inside `nix develop`, after:
#   (cd engines/transformers && uv sync --locked)
#   (cd experiments/parity-core/harness && uv sync --locked)
#
#   experiments/parity-core-1.1/run.sh            # everything
#   LIMIT=3 experiments/parity-core-1.1/run.sh    # the first 3 questions per task
#
# Four lanes at once, each with its own reference server (the same build,
# weights and settings) on its own CPU cores, on ports 9100-9103:
#
#   lane 0: hermeval Winogrande and TruthfulQA mc1 (two passes)
#   lane 1: hermeval TruthfulQA mc2 (two passes)
#   lane 2: the harness's Winogrande and TruthfulQA mc1
#   lane 3: hermeval core-1.0 ARC-Challenge (one pass), the harness's mc2
#
# Resumable. Work goes in experiments/parity-core-1.1/work (not in git); the
# comparison in experiments/parity-core-1.1/results.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
work="${WORK:-$here/work}"
limit="${LIMIT:-}"
lanes=4
# The CPUs this process may use (a container's are not always 0..N-1).
read -ra allowed < <(python3 -c 'import os; print(*sorted(os.sched_getaffinity(0)))')
cpus="${#allowed[@]}"
threads="${THREADS:-$((cpus / lanes))}"
model_revision="060db6499f32faf8b98477b0a26969ef7d8b9987"
reference="$root/engines/transformers/.venv/bin"
harness="$root/experiments/parity-core/harness/.venv/bin"
model="$work/models/Qwen2.5-0.5B"
archive_url="https://github.com/bharatsikka/hermeval/releases/download/parity-core-results"
mkdir -p "$work/logs"
cd "$work"

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

# 1. The model at its pinned commit; core-1.1's data, checked against its
#    lock; and core-1.0's archived parity run (for ARC), checked against
#    its published SHA-256.
if [ ! -f "$model/model.safetensors" ]; then
  say "downloading Qwen2.5-0.5B at $model_revision"
  "$reference/hf" download Qwen/Qwen2.5-0.5B --revision "$model_revision" \
    --local-dir "$model"
fi
if [ ! -f data/core.lock.toml ]; then
  say "fetching core-1.1's data"
  hermeval suite fetch core-1.1 --out data
fi
hermeval suite verify core-1.1 --data data
if [ ! -d archive ]; then
  say "downloading core-1.0's archived parity run"
  curl -fsSL -o parity-core-work.tar.zst "$archive_url/parity-core-work.tar.zst"
  curl -fsSL -o SHA256SUMS "$archive_url/SHA256SUMS"
  grep parity-core-work.tar.zst SHA256SUMS | sha256sum -c -
  mkdir -p archive.tmp
  if command -v zstd >/dev/null; then unzstd=(zstd -dc)
  else unzstd=(nix shell --inputs-from "$root" nixpkgs#zstd -c zstd -dc); fi
  "${unzstd[@]}" parity-core-work.tar.zst | tar -x -C archive.tmp \
    --wildcards '*hermeval-arc_challenge/*' '*harness/arc_challenge/*'
  mv archive.tmp archive
fi

# 2. One engine spec per lane (as parity-core's), with this machine's hardware.
engine_version="hermeval-reference-$("$reference/python" -c 'import hermeval; print(hermeval.__version__)')"
for lane in $(seq 0 $((lanes - 1))); do
  port=$((9100 + lane))
  sed -e "s#127.0.0.1:[0-9]*#127.0.0.1:$port#" \
      -e "s#^model_path = .*#model_path = \"models/Qwen2.5-0.5B\"#" \
      -e "s#^version = \"hermeval-reference-.*\"#version = \"$engine_version\"#" \
      "$root/experiments/parity-core/engine.toml" >"engine-$lane.toml"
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

# 3. The servers: lane N on port 9100+N, on the Nth THREADS of the CPUs
#    this process may use.
for lane in $(seq 0 $((lanes - 1))); do
  port=$((9100 + lane))
  if ! curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null; then
    mine="$(IFS=,; echo "${allowed[*]:$((lane * threads)):$threads}")"
    say "reference server $lane: port $port, CPUs $mine"
    OMP_NUM_THREADS="$threads" MKL_NUM_THREADS="$threads" \
      taskset -c "$mine" \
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

suite() { # lane version out benchmarks repeats
  hermeval suite core "engine-$1.toml" --suite "$2" --data data --out "$3" \
    --only "$4" --repeats "$5" ${limit:+--limit "$limit"}
}
harness_run() { # lane task
  [ -f "harness-$2.done" ] && return 0
  HF_HOME="$work/hf-home" "$harness/lm_eval" --model local-completions \
    --model_args "model=qwen2.5-0.5b,base_url=http://127.0.0.1:$((9100 + $1))/v1/completions,tokenizer=$model,num_concurrent=1,max_retries=3,tokenized_requests=True" \
    --tasks "$2" --batch_size 1 --log_samples \
    --output_path "harness/$2" ${limit:+--limit "$limit"}
  touch "harness-$2.done"
}
timed() { # lane command...
  local lane="$1" start
  shift
  start="$(date +%s)"
  "$@"
  echo "$lane $* $(($(date +%s) - start))" >>logs/seconds.txt
}

# 4. The lanes, at once.
say "starting the lanes ($threads threads each)"
pids=()
(timed 0 suite 0 core-1.1 hermeval-a winogrande,truthfulqa_mc1 2) >logs/lane-0.log 2>&1 & pids+=($!)
(timed 1 suite 1 core-1.1 hermeval-b truthfulqa_mc2 2) >logs/lane-1.log 2>&1 & pids+=($!)
(timed 2 harness_run 2 winogrande && timed 2 harness_run 2 truthfulqa_mc1) \
  >logs/lane-2.log 2>&1 & pids+=($!)
(timed 3 suite 3 core-1.0 regression-arc arc_challenge 1 &&
  timed 3 harness_run 3 truthfulqa_mc2) >logs/lane-3.log 2>&1 & pids+=($!)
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

# 5. The comparisons.
results="$here/results${limit:+-limit$limit}"
say "comparing"
python3 "$here/compare.py" "$work" "$results"
"$harness/python" "$here/tokens.py" "$work" "$model" "$results"
python3 "$here/regression.py" \
  "$(ls -d regression-arc/results/arc_challenge-*/)" \
  "$(ls -d archive/*/hermeval-arc_challenge/results/arc_challenge-*/ archive/hermeval-arc_challenge/results/arc_challenge-*/ 2>/dev/null | head -1)" \
  "$(find archive -name 'samples_arc_challenge_*.jsonl' | head -1)" \
  "$results"
cp logs/seconds.txt "$results/"
say "done"
