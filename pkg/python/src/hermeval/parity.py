# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""hermeval against lm-evaluation-harness, question by question.

Run the same task, model and engine through both tools, the harness with
`--log_samples`, then compare: `hermeval parity RUN SAMPLES.jsonl`. The
harness's samples file has one line per document, with the document
itself (`doc`), what the model returned (`resps`, `filtered_resps`) and
the task's metrics (`acc`, `acc_norm`, `exact_match`, ...).

Each harness document is matched to hermeval's answer to the same item by
the item's hash: hermeval records `item_sha256`, the SHA-256 of the item as
canonical JSON, and the harness records the whole document, so the two
match when they are the same row of the same dataset, in any order.

See docs/parity.md for the procedure.
"""

import json
import math
from pathlib import Path
from typing import Any

from hermeval import metrics, stats
from hermeval.spec import canonical_json, sha256_text

# Harness metrics, in the order they are looked for, that say whether a
# document was answered right.
METRICS = ("acc", "exact_match", "acc_norm")


def load_samples(path: str | Path) -> list[dict[str, Any]]:
    samples = []
    with open(path, encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                samples.append(json.loads(line))
            except ValueError as error:
                raise ValueError(
                    f"{path}, line {number}: not JSON ({error})"
                ) from error
    if not samples:
        raise ValueError(f"{path}: no samples")
    return samples


def _metric(sample: dict, wanted: str | None) -> tuple[str, float]:
    names = [wanted] if wanted else list(METRICS)
    for name in names:
        if name in sample:
            value = sample[name]
            if isinstance(value, list):  # some harness versions wrap it
                value = value[0]
            return name, float(value)
    raise ValueError(
        f"the sample has none of {', '.join(names)}; name the metric with --metric"
    )


def _harness_pick(sample: dict, lengths: list[int] | None = None) -> int | None:
    """For a multiple-choice document: the choice with the highest summed
    log-probability, from `resps` ([[loglikelihood, is_greedy]] per choice).
    With `lengths` (each choice's length in characters), the highest
    log-probability per character, as the harness picks for acc_norm."""
    responses = sample.get("resps")
    try:
        values = [float(r[0][0]) for r in responses]
        if lengths is not None and None in lengths:
            return None
        if lengths is not None:
            if len(lengths) != len(values):
                return None
            values = [v / max(n, 1) for v, n in zip(values, lengths, strict=True)]
    except (TypeError, IndexError, ValueError):
        return None
    return max(range(len(values)), key=values.__getitem__) if values else None


def _characters(choice: dict) -> int | None:
    """The length acc_norm divides a choice's log-probability by: recorded
    since 0.7.0 (`characters`: the choice's text, or its label when the
    label is the continuation), else the length of its text; None when the
    record has neither, so the question is left out of the picks."""
    if isinstance(choice.get("characters"), int):
        return choice["characters"]
    if isinstance(choice.get("text"), str):
        return len(choice["text"])
    return None


def compare(
    run_directory: str | Path, samples_path: str | Path, metric: str | None = None
) -> dict[str, Any]:
    """Every harness document matched to hermeval's first-pass answer to the
    same item, with how often their verdicts (and, for multiple choice, their
    picks) agree."""
    run = metrics.load(run_directory)
    first = run["passes"][0]["records"]
    # A dataset can hold the same item twice (MMLU does): each harness
    # document takes the next unmatched answer to an identical item.
    records: dict[str | None, list[dict]] = {}
    for record in first:
        records.setdefault(record.get("item_sha256"), []).append(record)
    samples = load_samples(samples_path)
    pairs, unmatched, used = [], 0, None
    for sample in samples:
        doc = sample.get("doc")
        key = sha256_text(canonical_json(doc)) if doc is not None else None
        waiting = records.get(key)
        if not waiting:
            unmatched += 1
            continue
        record = waiting.pop(0)
        used, value = _metric(sample, metric)
        pairs.append((sample, record, value))
    if not pairs:
        raise ValueError(
            "no harness document matches an item of the run: are they the same "
            "rows of the same dataset? (matched by the SHA-256 of each item as "
            "canonical JSON)"
        )
    # A metric whose values are numbers, not verdicts (TruthfulQA mc2's acc,
    # the share of the probability on the true answers), is set against
    # each answer's `graded`, value by value.
    if any(not (math.isnan(v) or v in (0.0, 1.0)) for _, _, v in pairs) or (
        all("graded" in record for _, record, _ in pairs)
        and run["manifest"].get("task", {}).get("metric") == "mean"
    ):
        return _compare_graded(run, samples_path, used, pairs, unmatched, len(first))
    pairs = [(sample, record, value >= 0.5) for sample, record, value in pairs]
    # acc_norm is set against hermeval's acc_norm verdict and pick (the
    # choice with the most log-probability per character), not its acc ones.
    norm = used == "acc_norm"
    verdict_field, pick_field = (
        ("correct_norm", "predicted_norm") if norm else ("correct", "predicted")
    )
    if norm and not all(verdict_field in record for _, record, _ in pairs):
        hint = (
            "compare by --metric acc, or score the run by answer probability"
            if any("acc" in sample for sample, _, _ in pairs)
            else "score the run by answer probability"
        )
        raise ValueError(
            "the harness samples are scored by acc_norm, but the run has no "
            f"acc_norm verdicts (correct_norm): {hint}"
        )
    harness = [verdict for _, _, verdict in pairs]
    ours = [bool(record[verdict_field]) for _, record, _ in pairs]
    difference, low, high, p_value = stats.paired_difference(harness, ours)
    picks = [
        (
            _harness_pick(sample, [_characters(c) for c in record["choices"]])
            if norm
            else _harness_pick(sample),
            record.get(pick_field),
        )
        for sample, record, _ in pairs
        if isinstance(record.get("choices"), list)
        and record["choices"]
        and isinstance(record["choices"][0], dict)
    ]
    picks = [(a, b) for a, b in picks if a is not None and isinstance(b, int)]
    return {
        "run": run["name"],
        "samples": str(samples_path),
        "metric": used,
        "matched": len(pairs),
        "unmatched_samples": unmatched,
        "unmatched_items": len(first) - len(pairs),
        "score_harness": sum(harness) / len(harness),
        "score_hermeval": sum(ours) / len(ours),
        "difference": difference,
        "interval_low": low,
        "interval_high": high,
        "p_value": p_value,
        "verdicts_agree": sum(a == b for a, b in zip(harness, ours, strict=True))
        / len(pairs),
        "kappa": metrics.kappa(harness, ours),
        "picks_agree": (sum(a == b for a, b in picks) / len(picks) if picks else None),
        "picks_compared": len(picks),
    }


def _compare_graded(run, samples_path, used, pairs, unmatched, items) -> dict:
    """Parity on a graded metric: each document's harness value against
    hermeval's `graded` for the same item. Where the harness's value is not
    a number (NaN: its NumPy divides 0 by 0 when every choice is very
    unlikely), the document is counted as undefined on the harness's side,
    not as a disagreement."""
    if not all("graded" in record for _, record, _ in pairs):
        raise ValueError(
            f"the harness's {used} is a number per document, but the run has no "
            "graded value per answer to compare it with"
        )
    defined = [(s, r, v) for s, r, v in pairs if not math.isnan(v)]
    if not defined:
        raise ValueError(f"every harness {used} value is undefined (NaN)")
    harness = [v for _, _, v in defined]
    ours = [float(r["graded"]) for _, r, _ in defined]
    differences = [abs(a - b) for a, b in zip(harness, ours, strict=True)]
    difference, low, high, p_value = stats.paired_mean_test(harness, ours)
    picks = [
        (_harness_pick(sample), record.get("predicted"))
        for sample, record, _ in defined
        if isinstance(record.get("choices"), list)
    ]
    picks = [(a, b) for a, b in picks if a is not None and isinstance(b, int)]
    return {
        "run": run["name"],
        "samples": str(samples_path),
        "metric": used,
        "graded": True,
        "matched": len(pairs),
        "harness_undefined": len(pairs) - len(defined),
        "unmatched_samples": unmatched,
        "unmatched_items": items - len(pairs),
        "score_harness": sum(harness) / len(harness),
        "score_hermeval": sum(ours) / len(ours),
        "difference": difference,
        "interval_low": low,
        "interval_high": high,
        "p_value": p_value,
        "largest_difference": max(differences),
        "mean_difference": sum(differences) / len(differences),
        "verdicts_agree": None,
        "kappa": None,
        "picks_agree": (sum(a == b for a, b in picks) / len(picks) if picks else None),
        "picks_compared": len(picks),
    }


def as_text(found: dict[str, Any]) -> str:
    def points(value):
        return "–" if value is None else f"{100 * value:.1f}"

    lines = [
        f"hermeval run {found['run']} against lm-evaluation-harness samples "
        f"{found['samples']} ({found['metric']}):",
        "",
        f"matched           {found['matched']} questions "
        f"({found['unmatched_samples']} harness documents and "
        f"{found['unmatched_items']} hermeval items without a match)",
        f"score             harness {points(found['score_harness'])}%, "
        f"hermeval {points(found['score_hermeval'])}%",
        f"difference        {points(found['difference'])} points "
        f"(95% interval {points(found['interval_low'])} to "
        f"{points(found['interval_high'])}; "
        + ("Wilcoxon" if found.get("graded") else "McNemar")
        + f" p {found['p_value']:.3f})",
    ]
    if found.get("graded"):
        lines += [
            f"values differ     by {found['largest_difference']:.2e} at most, "
            f"{found['mean_difference']:.2e} on average (each document's "
            f"{found['metric']} against hermeval's graded value)",
        ]
        if found["harness_undefined"]:
            lines.append(
                f"undefined         {found['harness_undefined']} harness values "
                "are NaN (left out above)"
            )
    else:
        lines.append(
            f"verdicts agree    {points(found['verdicts_agree'])}% "
            f"(kappa {'–' if found['kappa'] is None else f'{found["kappa"]:.2f}'})"
        )
    if found["picks_agree"] is not None:
        lines.append(
            f"choices agree     {points(found['picks_agree'])}% of "
            f"{found['picks_compared']} multiple-choice questions"
        )
    return "\n".join(lines)
