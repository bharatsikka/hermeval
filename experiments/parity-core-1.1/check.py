# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Fail unless core-1.1's parity comparison agrees everywhere. Used by the
parity workflow (.github/workflows/parity.yml) on run.sh's results folder:

    python3 experiments/parity-core-1.1/check.py experiments/parity-core-1.1/results-limit1

- parity.json, each task: every question matched both ways, every pick the
  same, every request (context and continuation) and prompt identical, and
  the log-likelihoods identical; for mc2, graded, each question's value
  within 1e-9 and no question the harness left undefined;
- tokens.json: every choice's continuation ids and context length as the
  harness's own `_encode_pair` gives them;
- regression.json, when there: core-1.0's ARC asked again gives the archived
  run's token ids, log-likelihoods and picks, bit for bit.
"""

import json
import sys
from pathlib import Path

TASKS = {"winogrande", "truthfulqa_mc1", "truthfulqa_mc2"}
GRADED_TOLERANCE = 1e-9


def parity_problems(parity: dict) -> list[str]:
    found = []
    tasks = {t["run"].rsplit("-", 1)[0]: t for t in parity.get("tasks") or []}
    for name in sorted(TASKS - set(tasks)):
        found.append(f"{name}: not compared")
    for name, task in sorted(tasks.items()):
        if not task["matched"]:
            found.append(f"{name}: no question matched")
        for key in ("unmatched_samples", "unmatched_items"):
            if task.get(key):
                found.append(f"{name}: {task[key]} {key.replace('_', ' ')}")
        if task.get("picks_agree") != 1.0:
            found.append(f"{name}: picks agree on {task.get('picks_agree')} of them")
        for kind in ("requests", "prompts"):
            compared, same = task.get(f"{kind}_compared"), task.get(f"{kind}_identical")
            if compared is not None and same != compared:
                found.append(f"{name}: {kind} identical for {same} of {compared}")
        if task.get("graded"):
            if task.get("harness_undefined"):
                found.append(f"{name}: {task['harness_undefined']} questions undefined")
            if task["largest_difference"] > GRADED_TOLERANCE:
                found.append(
                    f"{name}: values differ by up to {task['largest_difference']}"
                )
        else:
            if task.get("verdicts_agree") != 1.0:
                found.append(f"{name}: verdicts agree on {task.get('verdicts_agree')}")
        largest = task.get("largest_logprob_difference")
        if largest:
            found.append(f"{name}: log-probabilities differ by up to {largest}")
    return found


def token_problems(tokens: dict) -> list[str]:
    found = []
    for name, task in sorted(tokens.items()):
        for key in ("continuation_ids_identical", "context_lengths_identical"):
            if task[key] != task["choices"]:
                found.append(
                    f"{name}: {key.replace('_', ' ')} for {task[key]} of {task['choices']}"
                )
    return found


def regression_problems(regression: dict) -> list[str]:
    found = []
    if not regression["questions"]:
        found.append("regression: no ARC question matched the archived run")
    for key, total in (
        ("ids_identical", "choices"),
        ("logprobs_identical", "choices"),
        ("picks_identical", "questions"),
    ):
        if regression[key] != regression[total]:
            found.append(
                f"regression: {key.replace('_', ' ')} for {regression[key]} of {regression[total]}"
            )
    return found


def problems(results: Path) -> list[str]:
    found = parity_problems(json.loads((results / "parity.json").read_text()))
    found += token_problems(json.loads((results / "tokens.json").read_text()))
    regression = results / "regression.json"
    if regression.exists():
        found += regression_problems(json.loads(regression.read_text()))
    return found


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    found = problems(Path(sys.argv[1]))
    for line in found:
        print(line)
    if found:
        sys.exit(1)
    print(
        f"parity: {', '.join(sorted(TASKS))}, and core-1.0's ARC again: every question agrees"
    )
