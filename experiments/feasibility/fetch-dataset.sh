#!/bin/sh
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# Download the GSM8K test set (1,319 items, MIT licence, about 750 kB) from
# its authors' repository and print its SHA-256 for the specs.
set -eu
directory="$(dirname "$0")/data"
mkdir -p "$directory"
curl --fail --location --silent --show-error \
  --output "$directory/gsm8k-test.jsonl" \
  https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl
shasum -a 256 "$directory/gsm8k-test.jsonl"
