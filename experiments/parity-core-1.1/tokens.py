# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The token ids of every choice: hermeval's against lm-evaluation-harness's.

    harness/.venv/bin/python tokens.py WORK TOKENIZER OUT

Run with the harness's Python (it imports lm_eval, not hermeval). For each
choice of each question that both tools asked, the harness's own
`_encode_pair` (its local-completions model, with the tokenizer the run
used) gives the context's and the continuation's ids, as it sent them;
hermeval's are in its records (`choices[].tokens[].id`, and
`context_tokens`, the count of the context's). It also counts the choices
whose ids hermeval 0.7.1 and earlier would have sent instead (the
continuation tokenized alone).

Writes OUT/tokens.json.
"""

import hashlib
import json
import sys
from pathlib import Path


def canonical_json(value) -> str:  # as hermeval.spec.canonical_json
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def records(run: Path) -> dict[str, list[dict]]:
    """The first pass's answers, by the hash of the item."""
    found: dict[str, list[dict]] = {}
    first = None
    for line in (run / "responses.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        key = (record.get("seed"), record["repeat"])
        first = first or key
        if key == first:
            found.setdefault(record["item_sha256"], []).append(record)
    return found


def requests_of(sample: dict) -> list[tuple[str, str]]:
    arguments = sample["arguments"]
    if isinstance(arguments, dict):
        arguments = [arguments[k] for k in sorted(arguments, key=lambda k: int(k.rsplit("_", 1)[1]))]
    return [(a["arg_0"], a["arg_1"]) if isinstance(a, dict) else (a[0], a[1]) for a in arguments]


def main(work: Path, tokenizer: str, out: Path) -> None:
    import os

    from lm_eval.models.openai_completions import LocalCompletionsAPI

    lm = LocalCompletionsAPI(
        model="parity",
        base_url="http://127.0.0.1:1/v1/completions",  # not called
        tokenizer=tokenizer,
        tokenized_requests=True,
        # As the run's --model_args (run-gpu.sh sets it for Mistral).
        add_bos_token=os.environ.get("ADD_BOS_TOKEN") == "1",
    )
    tasks = {}
    for run in sorted(work.glob("hermeval*/results/*-*/")):
        task = run.name.rsplit("-", 1)[0]
        (samples,) = sorted(work.glob(f"harness/**/samples_{task}_*.jsonl"))[-1:]
        waiting = records(run)
        found = {
            "choices": 0,
            "continuation_ids_identical": 0,
            "context_lengths_identical": 0,
            "old_tokenization_would_differ": 0,
            "examples": [],
        }
        for line in samples.read_text().splitlines():
            sample = json.loads(line)
            key = hashlib.sha256(canonical_json(sample["doc"]).encode()).hexdigest()
            if not waiting.get(key):
                continue
            record = waiting[key].pop(0)
            for (context, continuation), choice in zip(requests_of(sample), record["choices"], strict=True):
                context_ids, continuation_ids = lm._encode_pair(context, continuation)
                ours = [t["id"] for t in choice["tokens"]]
                alone = lm.tokenizer(continuation, add_special_tokens=False).input_ids
                found["choices"] += 1
                found["continuation_ids_identical"] += ours == list(continuation_ids)
                found["context_lengths_identical"] += choice["context_tokens"] == len(context_ids)
                found["old_tokenization_would_differ"] += list(alone) != list(continuation_ids)
                if ours != list(continuation_ids) and len(found["examples"]) < 5:
                    found["examples"].append(
                        {
                            "doc_id": sample["doc_id"],
                            "continuation": continuation,
                            "harness": list(continuation_ids),
                            "hermeval": ours,
                        }
                    )
        tasks[task] = found
        print(task, {k: v for k, v in found.items() if k != "examples"})
    out.mkdir(parents=True, exist_ok=True)
    (out / "tokens.json").write_text(json.dumps(tasks, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
