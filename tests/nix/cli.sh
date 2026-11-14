# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# The installed `hermeval` command, used as a user would, without any engine.
# Run by the flake's `cli` check with the repository as the working directory.
set -eu

fail() { echo "FAIL: $*" >&2; exit 1; }

hermeval --version | grep -q '^hermeval [0-9]' || fail "--version"
hermeval --help | grep -q 'check' || fail "--help"
hermeval --help | grep -q 'hermeval COMMAND --help' || fail "--help's examples"
for command in run check ui weights report hash; do
  hermeval "$command" --help > /dev/null || fail "$command --help"
done
# Without the UI's packages, `ui` says how to get them, in one line.
hermeval ui 2> ui.txt && fail "ui without Shiny should fail" || true
grep -q 'nix run github:bharatsikka/hermeval#ui' ui.txt || fail "ui without Shiny"

# A spec's hash, and what it leaves unpinned.
hermeval hash experiments/feasibility/specs/example.toml > hash.txt
head -1 hash.txt | grep -Eq '^[0-9a-f]{64}$' || fail "hash"
grep -q 'not pinned: dataset.sha256' hash.txt || fail "unpinned"

# Hashes of a model file: a small GGUF file written here, and a file that is not one.
python3 - <<'PY'
import struct
def s(text):
    data = text.encode()
    return struct.pack("<Q", len(data)) + data
header = b"GGUF" + struct.pack("<IQQ", 3, 1, 1) + s("general.name") + struct.pack("<I", 8) + s("tiny")
header += s("a.weight") + struct.pack("<IQIQ", 1, 4, 24, 0)
header += b"\0" * (-len(header) % 32)
open("tiny.gguf", "wb").write(header + b"\1\2\3\4" + b"\0" * 28)
open("plain.bin", "wb").write(b"plain")
PY
hermeval weights tiny.gguf | grep -q '^weights_sha256 ' || fail "weights of a GGUF file"
if hermeval weights plain.bin | grep -q weights_sha256; then fail "weights of a plain file"; fi

# The checklist against an engine that is not running: blocked, exit status 1.
cat > questions.jsonl <<'JSONL'
{"question": "What is 2 + 3?", "answer": "#### 5"}
JSONL
cat > spec.toml <<'TOML'
[local]
endpoint = "http://127.0.0.1:9/v1"
dataset_path = "questions.jsonl"
[engine]
name = "llama.cpp"
[model]
name = "m"
[dataset]
name = "d"
[prompt]
template = "{question}"
[settings]
temperature = 0.0
TOML
if hermeval check spec.toml > check.txt; then fail "check should exit 1"; fi
grep -q 'BLOCKED  engine: cannot reach' check.txt || fail "check output"
hermeval check spec.toml --json > check.json || true
python3 -c 'import json; d = json.load(open("check.json")); assert d["blocked"] and not d["hermetic"]' || fail "check --json"

# A run against it fails in one line, not a traceback.
if hermeval run spec.toml --out results 2> run.txt; then fail "run should fail"; fi
grep -q '^hermeval: cannot reach the engine' run.txt || fail "run error"
if grep -q Traceback run.txt; then fail "traceback"; fi

# Every result stored in the repository still reads, whatever version of
# hermeval wrote it, in every report format.
for run_dir in experiments/*/results/*/; do
  hermeval report "$run_dir" > /dev/null || fail "report $run_dir"
done
hermeval report experiments/feasibility/results/penalty-*/ --format json > report.json
python3 -c 'import json; d = json.load(open("report.json")); assert len(d["runs"]) == 3 and len(d["comparisons"]) == 2 and d["across"]' || fail "report json"
hermeval report experiments/feasibility/results/render-*/ --format csv | head -1 | grep -q '^name,' || fail "report csv"
hermeval report experiments/feasibility/results/smoke-*/ > /dev/null || fail "old results together"

echo "cli: all good"
