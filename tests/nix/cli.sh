# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# The installed `hermeval` command, used as a user would, without any engine.
# Run by the flake's `cli` check with the repository as the working directory.
set -eu

fail() { echo "FAIL: $*" >&2; exit 1; }

hermeval --version | grep -q '^hermeval [0-9]' || fail "--version"
hermeval --help | grep -q 'check' || fail "--help"
hermeval --help | grep -q 'hermeval COMMAND --help' || fail "--help's examples"
hermeval guide | grep -q 'What hermetic means' || fail "guide"
hermeval --help | grep -q 'hermeval guide' || fail "--help points to the guide"
for command in guide run check ui weights report parity reference-server hash; do
  hermeval "$command" --help > /dev/null || fail "$command --help"
done
# Without the UI's packages, `ui` says how to get them, in one line.
hermeval ui 2> ui.txt && fail "ui without Shiny should fail" || true
grep -q 'nix run github:bharatsikka/hermeval#ui' ui.txt || fail "ui without Shiny"

# A typo in a spec is named, with the key meant, and blocks the checklist.
sed 's/^temperature = /temprature = /' experiments/feasibility/specs/example.toml > typo.toml
sed -i.orig 's|"../data/|"experiments/feasibility/data/|' typo.toml
if hermeval check typo.toml > typo.txt; then fail "a typo should block"; fi
grep -q 'Did you mean temperature?' typo.txt || fail "typo suggestion"
if hermeval run typo.toml --out typo-results 2> typo-run.txt; then fail "run with a typo"; fi
grep -q 'Did you mean temperature?' typo-run.txt || fail "run names the typo"

# A folder of runs, given where a run is expected, gets a hint.
if hermeval report experiments/feasibility/results 2> folder.txt; then fail "report on a folder"; fi
grep -q 'holds runs, but is not one' folder.txt || fail "report folder hint"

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
# A model directory, as vLLM and SGLang load: one hash over its model files,
# and the hash of every file that versions before 0.4.0 pinned.
mkdir -p model-dir/sub && echo '{}' > model-dir/config.json && cp plain.bin model-dir/sub/
hermeval weights model-dir > dir.txt || fail "weights of a directory"
grep -Eq '^sha256 +[0-9a-f]{64}$' dir.txt && grep -Eq '^all files +[0-9a-f]{64} ' dir.txt \
  && [ "$(wc -l < dir.txt)" -eq 2 ] || fail "weights of a directory"

# A stopped run from another hermeval build is refused unless asked for.
hermeval run --help | grep -q -- '--resume-anyway' || fail "run --resume-anyway"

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

# The checklist ends with the run's level; blocked, there is none.
grep -q '^level: none (1 to fix before a run)' check.txt || fail "check prints the level"
python3 -c 'import json; d = json.load(open("check.json")); assert d["level"] is None, d["level"]' || fail "check --json level"

# A run against it fails in one line, not a traceback.
if hermeval run spec.toml --out results 2> run.txt; then fail "run should fail"; fi
grep -q '^hermeval: the checklist has 1 item(s) to fix' run.txt && grep -q 'engine: cannot reach' run.txt || fail "run error"
if grep -q Traceback run.txt; then fail "traceback"; fi

# Every result stored in the repository still reads, whatever version of
# hermeval wrote it, in every report format.
for run_dir in experiments/*/results/*/ experiments/*/results/*/*/; do
  [ -e "$run_dir/manifest.json" ] || continue
  if [ -e "$run_dir/responses.jsonl" ]; then
    hermeval report "$run_dir" > /dev/null || fail "report $run_dir"
  else
    # GPU runs keep their answers in the v0.2.0 release assets; their
    # manifest and summary are in the repository and must stay readable.
    python3 -c 'import json,sys; [json.load(open(sys.argv[1] + f)) for f in ("/manifest.json", "/summary.json")]' "$run_dir" \
      || fail "manifest or summary of $run_dir"
  fi
done
hermeval report experiments/feasibility/results/penalty-*/ --format json > report.json
python3 -c 'import json; d = json.load(open("report.json")); assert len(d["runs"]) == 3 and len(d["comparisons"]) == 2 and d["across"]' || fail "report json"
hermeval report experiments/feasibility/results/render-*/ --format csv | head -1 | grep -q '^name,' || fail "report csv"
hermeval report experiments/feasibility/results/smoke-*/ > /dev/null || fail "old results together"

# A stopped run is not reported as a finished one: a copy of a stored run
# cut to 14 of its 20 answers is refused, saying it is unfinished.
cp -r experiments/feasibility/results/penalty-llamacpp-a5d6c5289203 partial
head -14 experiments/feasibility/results/penalty-llamacpp-a5d6c5289203/responses.jsonl > partial/responses.jsonl
if hermeval report partial 2> partial.txt; then fail "report of an unfinished run"; fi
grep -q 'the run is unfinished' partial.txt || fail "report names an unfinished run"
if grep -q Traceback partial.txt; then fail "traceback for an unfinished run"; fi

# Extracted answers are compared only when both runs record them: the smoke
# run predates that, so its comparison gives none (it was 95% before 0.4.0,
# although the texts are identical), and the texts are compared instead.
hermeval report experiments/feasibility/results/smoke-llamacpp-no-prompt-cache-*/ experiments/feasibility/results/penalty-llamacpp-*/ --format json > kinds.json
python3 -c 'import json; c = json.load(open("kinds.json"))["comparisons"][0]; assert c["disagreement"] is None and c["disagreement_note"] and c["texts_differ"] == 0, c' || fail "answers of different kinds"

# An equivalence test within a margin, from the command line.
hermeval report experiments/feasibility/results/penalty-*/ --margin 5 --format json > margin.json
python3 -c 'import json; c = json.load(open("margin.json"))["comparisons"][0]; assert c["equivalence_margin"] == 0.05 and isinstance(c["equivalent"], bool), c' || fail "report --margin"
hermeval report experiments/feasibility/results/penalty-*/ | grep -q 'How to read this' || fail "report legend"

# Specs and results from before tasks existed keep their hashes and their
# scores: the example spec's hash is pinned, and every stored answer that
# recorded its reference is scored again through the task and must get the
# same verdict and value (the smoke runs predate recording it).
[ "$(hermeval hash experiments/feasibility/specs/example.toml | head -1)" = \
  "742e6fef737a5a0f0466054db9bd64c80094554634d6f48ce8bde076342721df" ] || fail "the example spec's hash changed"
python3 - <<'PY' || fail "stored results score differently"
import glob, json
from pathlib import Path
from hermeval import task as tasks
from hermeval.spec import spec_hash
count = 0
for directory in sorted(glob.glob("experiments/*/results/*/")):
    if not Path(directory, "responses.jsonl").exists():
        continue  # a folder of GPU runs, whose answers are release assets
    manifest = json.loads(Path(directory, "manifest.json").read_text())
    assert spec_hash(manifest["spec"]) == manifest["spec_hash"], directory
    task = tasks.from_spec(manifest["spec"])
    if task.method not in ("last_number", "gsm8k"):
        continue  # scored from their choices below (experiments/mc-live)
    for line in Path(directory, "responses.jsonl").read_text().splitlines():
        record = json.loads(line)
        if "expected" not in record:
            continue
        item = {"question": "", "answer": f"#### {record['expected']}"}
        again = task.score(record["text"], item)
        assert (again["correct"], again["predicted"]) == (record["correct"], record["predicted"]), (directory, record["item"])
        count += 1
assert count >= 100, count
PY
# The live multiple-choice runs (experiments/mc-live): every verdict follows
# again from the stored choices (the highest log-probability, in total and
# per character; the letter read from the answer), and the report gives the
# numbers experiments/mc-live/README.md quotes.
python3 - <<'PY' || fail "the multiple-choice results score differently"
import glob, json
from pathlib import Path
from hermeval import scoring
from hermeval.spec import spec_hash
runs = {}
for directory in sorted(glob.glob("experiments/mc-live/results/*/")):
    manifest = json.loads(Path(directory, "manifest.json").read_text())
    assert spec_hash(manifest["spec"]) == manifest["spec_hash"], directory
    records = [json.loads(line) for line in Path(directory, "responses.jsonl").read_text().splitlines()]
    assert len(records) == 100, directory
    method = manifest["spec"]["scoring"]["method"]
    for r in records:
        if method == "choice_logprob":
            totals = [c["logprob"] for c in r["choices"]]
            norms = [c["logprob_per_character"] for c in r["choices"]]
            assert r["predicted"] == totals.index(max(totals)), (directory, r["item"])
            assert r["predicted_norm"] == norms.index(max(norms)), (directory, r["item"])
            assert r["correct"] == (r["predicted"] == r["expected"]), (directory, r["item"])
        else:
            again = scoring.judge_letter(r["text"], r["expected"], r["choices"], list(scoring.LETTERS))
            assert (again["correct"], again["predicted"]) == (r["correct"], r["predicted"]), (directory, r["item"])
    runs[manifest["spec"]["run"]["name"]] = records
first = {name: [r for r in rs if r["repeat"] == 0] for name, rs in runs.items()}
score = {name: sum(r["correct"] for r in rs) / len(rs) for name, rs in first.items()}
assert score == {"mc-vllm-logprob": 0.66, "mc-sglang-logprob": 0.64, "mc-vllm-letter": 0.68}, score
same = sum(a["predicted"] == b["predicted"] for a, b in zip(first["mc-vllm-logprob"], first["mc-sglang-logprob"]))
assert same == 49, same
PY
hermeval report experiments/mc-live/results/mc-vllm-logprob-*/ experiments/mc-live/results/mc-sglang-logprob-*/ --format json > mc.json
python3 -c 'import json; c = json.load(open("mc.json"))["comparisons"][0]; assert round(c["choice_logprob_rmse"], 3) == 0.087 and c["verdicts_differ"] == 0.02, c' || fail "multiple-choice report"

# Every spec in the repository still validates, and its hash is still the
# SHA-256 of its canonical JSON without [run] and [local], computed here
# independently of hermeval.
python3 - <<'PY' || fail "a stored spec no longer validates or hashes the same"
import glob, hashlib, json, tomllib
from hermeval.spec import problems, spec_hash
specs = sorted(glob.glob("experiments/*/specs/**/*.toml", recursive=True))
assert len(specs) > 10, specs
for path in specs:
    spec = tomllib.load(open(path, "rb"))
    errors, _ = problems(spec)
    assert not errors, (path, errors)
    declared = {k: v for k, v in spec.items() if k not in ("run", "local")}
    text = json.dumps(declared, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert spec_hash(spec) == hashlib.sha256(text.encode()).hexdigest(), path
PY

echo "cli: all good"
