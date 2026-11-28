# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Compare hermeval's `suite core` runs with lm-evaluation-harness's samples,
task by task, and write the parity report's numbers.

    python3 compare.py WORK OUT

WORK holds hermeval-*/results/<task>-<hash>/ (one folder per suite run) and
harness/**/samples_<task>_<time>.jsonl. For each task it records what
`hermeval parity` reports (matched questions, both scores, verdicts and
picks agreeing), and two direct checks beside it:

- multiple choice: the largest difference between the two tools'
  log-likelihoods of the same choice of the same question;
- generation (GSM8K): how many answers are the same text, character for
  character;
- every task: how many prompts are the same text, by hermeval's
  `prompt.text_sha256` against the harness's own `prompt_hash` (the
  SHA-256 of the prompt it sent).

It writes OUT/parity.json (everything) and OUT/parity.md (the tables).
"""

import json
import re
import sys
from pathlib import Path

from hermeval import metrics, parity, stats
from hermeval.spec import canonical_json, sha256_text


def samples_for(harness: Path, task: str) -> Path:
    pattern = re.compile(rf"^samples_{re.escape(task)}_\d{{4}}-\d\d-\d\dT.*\.jsonl$")
    found = sorted(p for p in harness.rglob("samples_*.jsonl") if pattern.match(p.name))
    if not found:
        raise SystemExit(f"no harness samples for {task} under {harness}")
    return found[-1]


def one_filter(samples: Path, out: Path) -> Path:
    """The harness logs a generation task's documents once per filter
    (GSM8K: strict-match, then flexible-extract). The suite scores with
    strict-match, so only those are compared."""
    rows = [json.loads(line) for line in samples.read_text().split("\n") if line]
    if not any(row.get("filter") == "strict-match" for row in rows):
        return samples
    kept = [row for row in rows if row.get("filter") == "strict-match"]
    path = out / "samples" / samples.name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in kept))
    return path


def direct_checks(run: Path, samples: Path) -> dict:
    """Log-likelihood and text differences, question by question."""
    first = metrics.load(run)["passes"][0]["records"]
    waiting: dict[str, list[dict]] = {}
    for record in first:
        waiting.setdefault(record.get("item_sha256"), []).append(record)
    largest, choices, same_text, texts = 0.0, 0, 0, 0
    prompts, same_prompt = 0, 0
    for sample in parity.load_samples(samples):
        key = sha256_text(canonical_json(sample.get("doc")))
        if not waiting.get(key):
            continue
        record = waiting[key].pop(0)
        ours = (record.get("prompt") or {}).get("text_sha256")
        if ours and sample.get("prompt_hash"):
            prompts += 1
            same_prompt += ours == sample["prompt_hash"]
        responses = sample.get("resps") or []
        if isinstance(record.get("choices"), list) and record["choices"]:
            for ours, theirs in zip(record["choices"], responses, strict=False):
                difference = abs(float(ours["logprob"]) - float(theirs[0][0]))
                largest = max(largest, difference)
                choices += 1
        elif responses:
            # A generation: the harness's text before its filters.
            theirs = responses[0][0] if isinstance(responses[0], list) else responses[0]
            texts += 1
            same_text += record.get("text") == theirs
    found = {"prompts_compared": prompts, "prompts_identical": same_prompt}
    if choices:
        found.update(choices_compared=choices, largest_logprob_difference=largest)
    if texts:
        found.update(texts_compared=texts, texts_identical=same_text)
    return found


def norm_checks(run: Path, samples: Path) -> dict:
    """acc_norm verdicts and picks on both sides, computed here rather than
    by `hermeval parity`: an independent check of it. (hermeval 0.6.17's
    `parity` set the harness's acc_norm against hermeval's plain acc
    verdict; fixed in 0.7.0. See RESULTS.md.)"""
    first = metrics.load(run)["passes"][0]["records"]
    waiting: dict[str, list[dict]] = {}
    for record in first:
        waiting.setdefault(record.get("item_sha256"), []).append(record)
    pairs = []
    for sample in parity.load_samples(samples):
        key = sha256_text(canonical_json(sample.get("doc")))
        if waiting.get(key):
            pairs.append((sample, waiting[key].pop(0)))
    theirs = [float(sample["acc_norm"]) >= 0.5 for sample, _ in pairs]
    ours = [bool(record["correct_norm"]) for _, record in pairs]
    # The harness's acc_norm pick: the choice with the largest log-likelihood
    # per character of the choice text (as lm-eval 0.4.13 computes it).
    picks = []
    for sample, record in pairs:
        lengths = [len(choice["text"]) for choice in record["choices"]]
        scores = [
            float(r[0][0]) / n for r, n in zip(sample["resps"], lengths, strict=True)
        ]
        picks.append(scores.index(max(scores)) == record["predicted_norm"])
    difference, low, high, p_value = stats.paired_difference(theirs, ours)
    return {
        "difference": difference,
        "interval_low": low,
        "interval_high": high,
        "p_value": p_value,
        "kappa": metrics.kappa(theirs, ours),
        "score_harness": sum(theirs) / len(pairs),
        "score_hermeval": sum(ours) / len(pairs),
        "verdicts_agree": sum(a == b for a, b in zip(theirs, ours, strict=True))
        / len(pairs),
        "picks_agree": sum(picks) / len(pairs),
        "picks_compared": len(pairs),
    }


def main(work: Path, out: Path) -> None:
    harness = work / "harness"
    runs = sorted(work.glob("hermeval*/results/*-*/"))
    if not runs:
        raise SystemExit(f"no hermeval runs under {work}")
    tasks = []
    for run in runs:
        task = run.name.rsplit("-", 1)[0]
        samples = one_filter(samples_for(harness, task), out)
        metrics_used = ["acc", "acc_norm"] if task == "arc_challenge" else [None]
        for metric in metrics_used:
            found = parity.compare(run, samples, metric)
            if metric == "acc_norm":
                found.update(norm_checks(run, samples))
            found.update(direct_checks(run, samples))
            found["task"] = task
            manifest = json.loads((run / "manifest.json").read_text())
            found["level"] = manifest.get("level")
            tasks.append(found)
            print(task, found["metric"], found["matched"], found["verdicts_agree"])
    out.mkdir(parents=True, exist_ok=True)
    benchmarks = {}
    for found in tasks:
        name = "mmlu" if found["task"].startswith("mmlu_") else found["task"]
        key = f"{name} ({found['metric']})"
        total = benchmarks.setdefault(
            key,
            {
                "tasks": 0,
                "matched": 0,
                "unmatched": 0,
                "right_harness": 0,
                "right_hermeval": 0,
                "verdicts_agree": 0,
                "picks_agree": 0,
                "picks_compared": 0,
                "largest_logprob_difference": 0.0,
                "texts_compared": 0,
                "texts_identical": 0,
                "prompts_compared": 0,
                "prompts_identical": 0,
                "levels": set(),
            },
        )
        matched = found["matched"]
        total["tasks"] += 1
        total["matched"] += matched
        total["unmatched"] += found["unmatched_samples"] + found["unmatched_items"]
        total["right_harness"] += round(found["score_harness"] * matched)
        total["right_hermeval"] += round(found["score_hermeval"] * matched)
        total["verdicts_agree"] += round(found["verdicts_agree"] * matched)
        if found["picks_agree"] is not None:
            total["picks_agree"] += round(
                found["picks_agree"] * found["picks_compared"]
            )
            total["picks_compared"] += found["picks_compared"]
        total["largest_logprob_difference"] = max(
            total["largest_logprob_difference"],
            found.get("largest_logprob_difference", 0.0),
        )
        total["texts_compared"] += found.get("texts_compared", 0)
        total["texts_identical"] += found.get("texts_identical", 0)
        total["prompts_compared"] += found.get("prompts_compared", 0)
        total["prompts_identical"] += found.get("prompts_identical", 0)
        total["levels"].add(found["level"])
    for total in benchmarks.values():
        total["levels"] = sorted(level or "none" for level in total["levels"])
    (out / "parity.json").write_text(
        json.dumps({"benchmarks": benchmarks, "tasks": tasks}, indent=2) + "\n"
    )

    def share(part, whole):
        return f"{part:,} of {whole:,} ({100 * part / whole:.2f}%)" if whole else "–"

    lines = [
        "| Benchmark | Questions matched | Score, harness | Score, hermeval "
        "| Prompts identical | Verdicts agree | Picks agree "
        "| Largest log-prob difference | Texts identical | Level |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, total in benchmarks.items():
        matched = total["matched"]
        lines.append(
            f"| {key} | {matched:,} ({total['unmatched']} unmatched) "
            f"| {100 * total['right_harness'] / matched:.2f}% "
            f"| {100 * total['right_hermeval'] / matched:.2f}% "
            f"| {share(total['prompts_identical'], total['prompts_compared'])} "
            f"| {share(total['verdicts_agree'], matched)} "
            f"| {share(total['picks_agree'], total['picks_compared'])} "
            + (
                f"| {total['largest_logprob_difference']:.2e} "
                if total["picks_compared"]
                else "| – "
            )
            + f"| {share(total['texts_identical'], total['texts_compared'])} "
            f"| {', '.join(total['levels'])} |"
        )
    (out / "parity.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
