# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""Fail unless a parity comparison agrees everywhere: every question
matched, every verdict, pick, prompt and answer text the same, and the
log-probabilities identical. Used by the parity workflow
(.github/workflows/parity.yml) on compare.py's output:

    python3 experiments/parity-core/check.py experiments/parity-core/results-limit3/parity.json
"""

import json
import sys
from pathlib import Path


def problems(parity: dict) -> list[str]:
    found = []
    benchmarks = parity.get("benchmarks") or {}
    if not benchmarks:
        found.append("no benchmark was compared")
    for name, total in benchmarks.items():
        matched = total["matched"]
        if not matched:
            found.append(f"{name}: no question matched")
        if total["unmatched"]:
            found.append(f"{name}: {total['unmatched']} questions unmatched")
        if total["verdicts_agree"] != matched:
            found.append(f"{name}: verdicts agree on {total['verdicts_agree']} of {matched}")
        if total["picks_agree"] != total["picks_compared"]:
            found.append(f"{name}: picks agree on {total['picks_agree']} of {total['picks_compared']}")
        if total["prompts_identical"] != total["prompts_compared"]:
            found.append(
                f"{name}: prompts identical for {total['prompts_identical']} of {total['prompts_compared']}"
            )
        if total["texts_identical"] != total["texts_compared"]:
            found.append(
                f"{name}: answer texts identical for {total['texts_identical']} of {total['texts_compared']}"
            )
        if total["largest_logprob_difference"] != 0:
            found.append(f"{name}: log-probabilities differ by up to {total['largest_logprob_difference']}")
    return found


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    parity = json.loads(Path(sys.argv[1]).read_text())
    found = problems(parity)
    for line in found:
        print(line)
    if found:
        sys.exit(1)
    names = ", ".join(sorted(parity["benchmarks"]))
    print(f"parity: {names}: every question agrees")
