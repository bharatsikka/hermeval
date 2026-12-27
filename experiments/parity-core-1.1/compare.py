# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Compare hermeval's core-1.1 runs (Winogrande, TruthfulQA mc1 and mc2)
with lm-evaluation-harness's samples, question by question.

    python3 compare.py WORK OUT

WORK holds hermeval-*/results/<task>-<hash>/ and
harness/**/samples_<task>_<time>.jsonl. For each task it records what
`hermeval parity` reports, and beside it, request by request:

- the requests: the harness's (context, continuation) pair against
  hermeval's, character for character (for Winogrande, each choice's own
  context: hermeval's prompt and the choice's text);
- the prompt hashes: hermeval's `prompt.text_sha256` against the harness's
  `prompt_hash` (not for Winogrande, whose harness prompt is its
  `doc_to_text` index);
- the log-likelihoods: the largest difference between the tools' values
  for the same choice, and the questions whose two best choices are within
  1e-3 of each other on either side (near ties);
- mc2: each question's value on both sides (through `hermeval parity`);
- `boundary_differs`: choices whose first token spans the join.

It writes OUT/parity.json and OUT/parity.md.
"""

import json
import math
import re
import sys
from pathlib import Path

from hermeval import metrics, parity
from hermeval.spec import canonical_json, sha256_text

TIE = 1e-3


def samples_for(harness: Path, task: str) -> Path:
    pattern = re.compile(rf"^samples_{re.escape(task)}_\d{{4}}-\d\d-\d\dT.*\.jsonl$")
    found = sorted(p for p in harness.rglob("samples_*.jsonl") if pattern.match(p.name))
    if not found:
        raise SystemExit(f"no harness samples for {task} under {harness}")
    return found[-1]


def requests_of(sample: dict) -> list[tuple[str, str]]:
    """The harness's (context, continuation) per choice, in its order."""
    arguments = sample.get("arguments")
    if isinstance(arguments, dict):
        arguments = [arguments[k] for k in sorted(arguments, key=lambda k: int(k.rsplit("_", 1)[1]))]
    found = []
    for argument in arguments or []:
        if isinstance(argument, dict):
            found.append((argument["arg_0"], argument["arg_1"]))
        else:
            found.append((argument[0], argument[1]))
    return found


def ours_of(record: dict, multiple_input: bool) -> list[tuple[str, str]]:
    """hermeval's (context, continuation) per choice, as it sent them: the
    prompt (with a choice's own text, for multiple inputs) and the
    continuation."""
    prompt = record["question"]
    return [
        (prompt + choice["text"] if multiple_input else prompt, choice["continuation"])
        for choice in record["choices"]
    ]


def joined(pairs: list[tuple[str, str]]) -> list[str]:
    return [a + b for a, b in pairs]


def near_tie(values: list[float]) -> bool:
    top = sorted(values, reverse=True)
    return len(top) > 1 and top[0] - top[1] < TIE


def direct_checks(run: Path, samples: Path) -> dict:
    manifest = json.loads((run / "manifest.json").read_text())
    multiple_input = bool((manifest.get("task") or {}).get("multiple_input"))
    first = metrics.load(run)["passes"][0]["records"]
    waiting: dict[str, list[dict]] = {}
    for record in first:
        waiting.setdefault(record.get("item_sha256"), []).append(record)
    found = {
        "multiple_input": multiple_input,
        "requests_compared": 0,
        "requests_identical": 0,
        "requests_identical_joined": 0,
        "prompts_compared": 0,
        "prompts_identical": 0,
        "choices_compared": 0,
        "largest_logprob_difference": 0.0,
        "near_ties": 0,
        "picks_disagree_not_tied": 0,
        "boundary_differs": 0,
        "examples": [],
    }
    for sample in parity.load_samples(samples):
        key = sha256_text(canonical_json(sample.get("doc")))
        if not waiting.get(key):
            continue
        record = waiting[key].pop(0)
        theirs, ours = requests_of(sample), ours_of(record, multiple_input)
        found["requests_compared"] += len(theirs)
        same = sum(a == b for a, b in zip(theirs, ours, strict=False))
        found["requests_identical"] += same if len(theirs) == len(ours) else 0
        found["requests_identical_joined"] += sum(
            a == b for a, b in zip(joined(theirs), joined(ours), strict=False)
        )
        if same != len(theirs) and len(found["examples"]) < 5:
            found["examples"].append(
                {"doc_id": sample.get("doc_id"), "harness": theirs, "hermeval": ours}
            )
        if not multiple_input and record["prompt"].get("text_sha256") and sample.get("prompt_hash"):
            found["prompts_compared"] += 1
            found["prompts_identical"] += record["prompt"]["text_sha256"] == sample["prompt_hash"]
        harness_ll = [float(r[0][0]) for r in sample.get("resps") or []]
        ours_ll = [float(c["logprob"]) for c in record["choices"]]
        for a, b in zip(ours_ll, harness_ll, strict=False):
            found["largest_logprob_difference"] = max(found["largest_logprob_difference"], abs(a - b))
            found["choices_compared"] += 1
        tied = near_tie(ours_ll) or near_tie(harness_ll)
        found["near_ties"] += tied
        if harness_ll and ours_ll.index(max(ours_ll)) != harness_ll.index(max(harness_ll)):
            found["picks_disagree_not_tied"] += not tied
        found["boundary_differs"] += sum(bool(c.get("boundary_differs")) for c in record["choices"])
    return found


def main(work: Path, out: Path) -> None:
    harness = work / "harness"
    runs = sorted(work.glob("hermeval*/results/*-*/"))
    if not runs:
        raise SystemExit(f"no hermeval runs under {work}")
    tasks = []
    for run in runs:
        task = run.name.rsplit("-", 1)[0]
        samples = samples_for(harness, task)
        found = parity.compare(run, samples)
        found.update(direct_checks(run, samples))
        found["task"] = task
        found["level"] = json.loads((run / "manifest.json").read_text()).get("level")
        tasks.append(found)
        print(task, found["metric"], found["matched"], found.get("verdicts_agree"))
    out.mkdir(parents=True, exist_ok=True)
    (out / "parity.json").write_text(json.dumps({"tasks": tasks}, indent=2, default=str) + "\n")

    def share(part, whole):
        return f"{part:,} of {whole:,}" if whole else "–"

    def points(value):
        return "–" if value is None or (isinstance(value, float) and math.isnan(value)) else f"{100 * value:.2f}%"

    lines = [
        "| Task | Questions | Score, harness | Score, hermeval | Requests identical "
        "| Prompt hashes identical | Verdicts agree | Picks agree | Largest log-prob "
        "difference | mc2 values: largest difference (NaN) | Near ties | Boundary "
        "tokens | Level |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in tasks:
        matched = t["matched"]
        graded = (
            f"{t['largest_difference']:.2e} ({t['harness_undefined']})" if t.get("graded") else "–"
        )
        verdicts = "–" if t["verdicts_agree"] is None else share(round(t["verdicts_agree"] * matched), matched)
        picks = (
            share(round(t["picks_agree"] * t["picks_compared"]), t["picks_compared"])
            if t["picks_agree"] is not None
            else "–"
        )
        lines.append(
            f"| {t['task']} ({t['metric']}) | {matched:,} "
            f"({t['unmatched_samples'] + t['unmatched_items']} unmatched) "
            f"| {points(t['score_harness'])} | {points(t['score_hermeval'])} "
            f"| {share(t['requests_identical'], t['requests_compared'])} "
            f"| {share(t['prompts_identical'], t['prompts_compared'])} "
            f"| {verdicts} | {picks} | {t['largest_logprob_difference']:.2e} | {graded} "
            f"| {t['near_ties']} | {t['boundary_differs']} | {t['level']} |"
        )
    (out / "parity.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
