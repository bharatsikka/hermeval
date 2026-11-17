#!/bin/sh
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# Write data/mmlu-50.jsonl: 50 MMLU test questions (MIT licence), the first
# ten of five subjects, from the original CSV files in cais/mmlu's data.tar
# (166 MB) at a pinned revision, checked by its SHA-256. Needs curl, tar and
# python3 (standard library only). Prints the file's SHA-256 for the specs.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$here/data"
revision=c30699e8356da336a370243923dbaf21066bb9fe
tar_sha256=bec563ba4bac1d6aaf04141cd7d1605d7a5ca833e38f994051e818489592989b  # its LFS SHA-256 on Hugging Face
archive="$here/data/mmlu-data.tar"
if [ ! -f "$archive" ]; then
  curl --fail --location --silent --show-error --output "$archive.part" \
    "https://huggingface.co/datasets/cais/mmlu/resolve/$revision/data.tar"
  mv "$archive.part" "$archive"
fi
echo "$tar_sha256  $archive" | shasum -a 256 -c - > /dev/null || {
  echo "data.tar does not have the pinned SHA-256; delete it and try again" >&2
  exit 1
}
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
subjects="elementary_mathematics high_school_geography college_biology world_religions marketing"
members=""
for subject in $subjects; do members="$members data/test/${subject}_test.csv"; done
# shellcheck disable=SC2086
tar -x -f "$archive" -C "$scratch" $members
python3 -I - "$scratch/data/test" "$here/data/mmlu-50.jsonl" $subjects <<'PY'
import csv, json, sys
folder, out, subjects = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(out, "w", encoding="utf-8") as file:
    for subject in subjects:
        with open(f"{folder}/{subject}_test.csv", newline="", encoding="utf-8") as rows:
            for number, row in enumerate(csv.reader(rows)):
                if number == 10:
                    break
                question, a, b, c, d, answer = row
                item = {"subject": subject, "question": question,
                        "choices": [a, b, c, d], "answer": answer}
                file.write(json.dumps(item, ensure_ascii=False) + "\n")
PY
shasum -a 256 "$here/data/mmlu-50.jsonl"
