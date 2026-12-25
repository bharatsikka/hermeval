# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""core-1.0's ARC-Challenge, asked again with this version's code, against
the archived parity run (hermeval 0.6.17, 2026-11-27): the tokenization of
each choice changed (it is now tokenized after its context, as the harness
encodes a pair), which for Qwen2.5's byte-level tokenizer should change
nothing.

    python3 regression.py NEW_RUN ARCHIVED_RUN HARNESS_SAMPLES OUT

Compares every choice's token ids and log-likelihood, and every pick, with
the archived hermeval run, and runs `hermeval parity` against the archived
harness samples. Writes OUT/regression.json.
"""

import json
import sys
from pathlib import Path

from hermeval import metrics, parity


def main(new: Path, old: Path, samples: Path, out: Path) -> None:
    ours = {r["item_sha256"]: r for r in metrics.load(new)["passes"][0]["records"]}
    before = metrics.load(old)["passes"][0]["records"]
    found = {
        "questions": 0,
        "choices": 0,
        "ids_identical": 0,
        "logprobs_identical": 0,
        "largest_logprob_difference": 0.0,
        "picks_identical": 0,
        "boundary_differs": 0,
    }
    for record in before:
        now = ours.get(record["item_sha256"])
        if now is None:
            continue
        found["questions"] += 1
        found["picks_identical"] += now["predicted"] == record["predicted"]
        for a, b in zip(now["choices"], record["choices"], strict=True):
            found["choices"] += 1
            found["ids_identical"] += [t["id"] for t in a["tokens"]] == [t["id"] for t in b["tokens"]]
            found["logprobs_identical"] += a["logprob"] == b["logprob"]
            found["largest_logprob_difference"] = max(
                found["largest_logprob_difference"], abs(a["logprob"] - b["logprob"])
            )
            found["boundary_differs"] += bool(a.get("boundary_differs"))
    found["parity_acc"] = parity.compare(new, samples, "acc")
    found["parity_acc_norm"] = parity.compare(new, samples, "acc_norm")
    out.mkdir(parents=True, exist_ok=True)
    (out / "regression.json").write_text(json.dumps(found, indent=2) + "\n")
    print(json.dumps({k: v for k, v in found.items() if not k.startswith("parity")}, indent=2))
    for name in ("parity_acc", "parity_acc_norm"):
        print(parity.as_text(found[name]))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(*(Path(a) for a in sys.argv[1:]))
