#!/bin/sh
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# Regenerate the reports in reports/ from the results. They need the answers
# (responses.jsonl), which are attached to a GitHub release, not kept in git
# (see RESULTS.md). Run from the repository root inside a hermeval shell:
#   sh experiments/review-gpu/make-reports.sh
# Each report compares every run with the first, with an equivalence test
# at the plan's 5-point margin.
set -eu
R=experiments/review-gpu/results
OUT=experiments/review-gpu/reports
mkdir -p "$OUT"

report() {  # name, then runs (the first is the baseline)
  name=$1; shift
  hermeval report --margin 5 "$@" > "$OUT/$name.md"
  hermeval report --margin 5 "$@" --format json > "$OUT/$name.json"
  echo "$OUT/$name.md"
}

e1=$R/e1-precision; e2=$R/e2-reference; e3=$R/e3-models
e4=$R/e4-batch-invariance; e5=$R/e5-order; e6=$R/e6-architecture

# E1: precision against engine, llama.cpp fp16 as the baseline.
report e1-1.5b  $e1/p0-llamacpp-fp16-[0-9a-f]* $e1/p1-vllm-fp16-[0-9a-f]* $e1/p2-sglang-fp16-[0-9a-f]* $e1/p3-llamacpp-bf16-[0-9a-f]* $e1/p4-vllm-bf16-[0-9a-f]* $e1/p5-ollama-fp16-[0-9a-f]*
report e1-7b    $e1/7b-p0-llamacpp-fp16-[0-9a-f]* $e1/7b-p1-vllm-fp16-[0-9a-f]* $e1/7b-p2-sglang-fp16-[0-9a-f]* $e1/7b-p3-llamacpp-bf16-[0-9a-f]* $e1/7b-p4-vllm-bf16-[0-9a-f]*

# E2: each engine against the fp32 reference, on the same GPU.
report e2-1.5b  $e2/r1-reference-fp32-[0-9a-f]* $e2/r2-reference-bf16-[0-9a-f]* $e2/r2-reference-fp16-[0-9a-f]* $e1/p0-llamacpp-fp16-[0-9a-f]* $e1/p5-ollama-fp16-[0-9a-f]* $e1/p1-vllm-fp16-[0-9a-f]* $e1/p4-vllm-bf16-[0-9a-f]* $e1/p2-sglang-fp16-[0-9a-f]*
report e2-7b-a40 $e2/7b-r1-reference-fp32-[0-9a-f]* $e6/7b-x-vllm-fp16-[0-9a-f]* $e6/7b-x-vllm-bf16-[0-9a-f]*

# Change 6: vLLM without the model's sampling defaults (--generation-config
# vllm), so plain greedy decoding like every other engine. The same E1 and E2
# reports with the greedy vLLM runs in place of the penalised ones.
g=greedy-[0-9a-f]*
c1=$R/control-e1-precision; c6=$R/control-e6-architecture
report e1-1.5b-greedy    $e1/p0-llamacpp-fp16-[0-9a-f]* $e1/p1-vllm-fp16-$g $e1/p2-sglang-fp16-[0-9a-f]* $e1/p3-llamacpp-bf16-[0-9a-f]* $e1/p4-vllm-bf16-$g $e1/p5-ollama-fp16-[0-9a-f]*
report e1-7b-greedy      $e1/7b-p0-llamacpp-fp16-[0-9a-f]* $e1/7b-p1-vllm-fp16-$g $e1/7b-p2-sglang-fp16-[0-9a-f]* $e1/7b-p3-llamacpp-bf16-[0-9a-f]* $e1/7b-p4-vllm-bf16-$g
report e2-1.5b-greedy    $e2/r1-reference-fp32-[0-9a-f]* $e2/r2-reference-bf16-[0-9a-f]* $e2/r2-reference-fp16-[0-9a-f]* $e1/p0-llamacpp-fp16-[0-9a-f]* $e1/p5-ollama-fp16-[0-9a-f]* $e1/p1-vllm-fp16-$g $e1/p4-vllm-bf16-$g $e1/p2-sglang-fp16-[0-9a-f]*
report e2-7b-a40-greedy  $e2/7b-r1-reference-fp32-[0-9a-f]* $e6/7b-x-vllm-fp16-$g $e6/7b-x-vllm-bf16-$g
# The penalty itself: the first penalised run, the same spec run again on the
# same day as the greedy runs (the control), and the greedy run.
report vllm-penalty-1.5b    $e1/p4-vllm-bf16-[0-9a-f]* $c1/p4-vllm-bf16-[0-9a-f]* $e1/p4-vllm-bf16-$g
report vllm-penalty-7b-a40  $e6/7b-x-vllm-bf16-[0-9a-f]* $c6/7b-x-vllm-bf16-[0-9a-f]* $e6/7b-x-vllm-bf16-$g

# E3: Mistral (start token) and DeepSeek-R1-Distill (reasoning).
report e3-mistral          $e3/m1-llamacpp-fp16-[0-9a-f]* $e3/m5-llamacpp-fp16-one-start-token-[0-9a-f]* $e3/m2-ollama-fp16-[0-9a-f]* $e3/m3-vllm-bf16-[0-9a-f]* $e3/m4-reference-bf16-[0-9a-f]*
report e3-deepseek         $e3/d1-llamacpp-fp16-[0-9a-f]* $e3/d5-llamacpp-fp16-one-start-token-[0-9a-f]* $e3/d2-ollama-fp16-[0-9a-f]* $e3/d4-vllm-bf16-[0-9a-f]*
report e3-deepseek-penalty $e3/d2-ollama-fp16-[0-9a-f]* $e3/d3-ollama-fp16-default-penalty-[0-9a-f]*
# The engines on the same prompt tokens (one start token): llama.cpp with
# its own start token off, against vLLM and the reference engine. Neither
# model's generation_config.json sets a repetition penalty (README, change 6).
report e3-mistral-same-tokens  $e3/m4-reference-bf16-[0-9a-f]* $e3/m5-llamacpp-fp16-one-start-token-[0-9a-f]* $e3/m3-vllm-bf16-[0-9a-f]*
report e3-deepseek-same-tokens $e3/d5-llamacpp-fp16-one-start-token-[0-9a-f]* $e3/d4-vllm-bf16-[0-9a-f]*

# E8: prompt format on one engine (llama.cpp fp16), against p0's format.
# The engine half is E2's report on p0's format (e2-1.5b).
e8=$R/e8-format
report e8-format $e1/p0-llamacpp-fp16-[0-9a-f]* $e8/f2-system-no-step-[0-9a-f]* $e8/f3-user-step-[0-9a-f]* $e8/f4-user-no-step-[0-9a-f]*

# E4: the deterministic modes at 1, 8 and 32 requests in flight.
report e4-vllm-invariant      $e4/b-vllm-invariant-c1-[0-9a-f]* $e4/b-vllm-invariant-c8-[0-9a-f]* $e4/b-vllm-invariant-c32-[0-9a-f]*
report e4-sglang-deterministic $e4/b-sglang-deterministic-c1-[0-9a-f]* $e4/b-sglang-deterministic-c8-[0-9a-f]* $e4/b-sglang-deterministic-c32-[0-9a-f]*

# E5: shuffled orders against the file order, with reuse on and off. The
# file-order runs without reuse are E1's p4 (vLLM) and p0 (llama.cpp).
report e5-vllm-prefix-cache    $e5/o-vllm-file-order-[0-9a-f]* $e5/o-vllm-prefix-cache-shuffled-1-[0-9a-f]* $e5/o-vllm-prefix-cache-shuffled-2-[0-9a-f]*
report e5-vllm-no-prefix-cache $e1/p4-vllm-bf16-[0-9a-f]* $e5/o-vllm-no-prefix-cache-shuffled-1-[0-9a-f]*
report e5-llamacpp             $e1/p0-llamacpp-fp16-[0-9a-f]* $e5/o-llamacpp-shuffled-1-[0-9a-f]* $e5/o-llamacpp-prompt-cache-shuffled-1-[0-9a-f]*

# E6: each setup on the RTX 4090 against the same setup on the A40. The A40's
# first one-pass runs of Ollama and the reference engine (replaced by
# two-pass runs; see README.md) are left out.
pair() {  # name, RTX 4090 run, A40 run
  name=$1; shift
  report "e6-$name" "$@"
}
pair llamacpp-fp16         $e1/p0-llamacpp-fp16-[0-9a-f]*  $e6/x-llamacpp-fp16-[0-9a-f]*
pair ollama-fp16           $e1/p5-ollama-fp16-[0-9a-f]*    $e6/x-ollama-fp16-ea92495de4c4
pair reference-fp32        $e2/r1-reference-fp32-[0-9a-f]* $e6/x-reference-fp32-46a091c89a83
pair vllm-fp16             $e1/p1-vllm-fp16-[0-9a-f]*      $e6/x-vllm-fp16-[0-9a-f]*
pair vllm-bf16             $e1/p4-vllm-bf16-[0-9a-f]*      $e6/x-vllm-bf16-[0-9a-f]*
pair vllm-invariant-c32    $e4/b-vllm-invariant-c32-[0-9a-f]* $e6/x-vllm-invariant-c32-[0-9a-f]*
pair sglang-deterministic-c32 $e4/b-sglang-deterministic-c32-[0-9a-f]* $e6/x-sglang-deterministic-c32-[0-9a-f]*
pair 7b-vllm-fp16          $e1/7b-p1-vllm-fp16-[0-9a-f]*   $e6/7b-x-vllm-fp16-[0-9a-f]*
pair 7b-vllm-bf16          $e1/7b-p4-vllm-bf16-[0-9a-f]*   $e6/7b-x-vllm-bf16-[0-9a-f]*
pair 7b-vllm-fp16-greedy   $e1/7b-p1-vllm-fp16-$g  $e6/7b-x-vllm-fp16-$g
pair 7b-vllm-bf16-greedy   $e1/7b-p4-vllm-bf16-$g  $e6/7b-x-vllm-bf16-$g
