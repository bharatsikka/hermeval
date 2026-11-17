#!/bin/sh
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# Regenerate the GPU reports in reports/ from the results (which need the
# answers, responses.jsonl, from the v0.2.0 release assets; see GPU-RESULTS.md).
# Run from the repository root inside a hermeval shell:
#   sh experiments/feasibility/make-gpu-reports.sh
set -eu
R=experiments/feasibility/results
OUT=experiments/feasibility/reports
mkdir -p "$OUT"

report() {  # name, then runs (the first is the baseline)
  name=$1; shift
  hermeval report "$@" > "$OUT/$name.md"
  hermeval report "$@" --format json > "$OUT/$name.json"
  echo "$OUT/$name.md"
}

for size in 1.5b 7b; do
  if [ $size = 1.5b ]; then d=$R/rtx4090; p=""; else d=$R/rtx4090-7b; p="7b-"; fi
  report $size-engines        $d/${p}01-llamacpp-fp16-* $d/${p}05-ollama-fp16-* $d/${p}06-vllm-bf16-[0-9a-f]* $d/${p}09-sglang-bf16-*
  report $size-quantisation   $d/${p}01-llamacpp-fp16-* $d/${p}02-llamacpp-q8-* $d/${p}03-llamacpp-q4-*
  report $size-batching       $d/${p}01-llamacpp-fp16-* $d/${p}04-llamacpp-fp16-batch8-* $d/${p}06-vllm-bf16-[0-9a-f]* $d/${p}07-vllm-bf16-batch32-[0-9a-f]* $d/${p}08-vllm-bf16-batch32-invariant-* $d/${p}10-sglang-bf16-batch32-[0-9a-f]* $d/${p}11-sglang-bf16-batch32-deterministic-*
  report $size-token-level    $d/${p}01b-llamacpp-fp16-tokens-* $d/${p}06b-vllm-bf16-tokens-*
done
# The runs that test the main runs' assumptions (1.5B only), each against the
# run with that setting fixed.
d=$R/rtx4090
report 1.5b-prompt-cache      $d/01-llamacpp-fp16-* $d/01c-llamacpp-fp16-prompt-cache-*
report 1.5b-ollama-reuse      $d/05-ollama-fp16-* $d/05b-ollama-fp16-warm-*
report 1.5b-repetition-penalty $d/01-llamacpp-fp16-* $d/05-ollama-fp16-* $d/05c-ollama-fp16-default-penalty-*
report 1.5b-vllm-prefix-cache $d/06-vllm-bf16-[0-9a-f]* $d/06c-vllm-bf16-no-prefix-cache-*
