"""The results table: one row per run, then each run against the first."""

import json
from pathlib import Path
from typing import Any

from hermetic_eval import stats


def load_run(directory: str | Path) -> dict[str, Any]:
    """A run's manifest and its complete repeats (texts and verdicts)."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    by_repeat: dict[int, dict[int, dict]] = {}
    with open(directory / "responses.jsonl", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                record = json.loads(line)
                by_repeat.setdefault(record["repeat"], {})[record["item"]] = record
    if not by_repeat:
        raise ValueError(f"{directory}: no responses")
    items = len(by_repeat[0])
    complete = [r for r in sorted(by_repeat) if len(by_repeat[r]) == items]
    return {
        "name": directory.name,
        "manifest": manifest,
        "texts": [[by_repeat[r][i]["text"] for i in range(items)] for r in complete],
        "correct": [
            [by_repeat[r][i]["correct"] for i in range(items)] for r in complete
        ],
    }


def _points(value: float) -> str:
    return f"{100 * value:.1f}"


def table(directories: list[str | Path]) -> str:
    """A Markdown report. Scores are percentages; intervals are 95%."""
    runs = [load_run(directory) for directory in directories]
    lines = [
        "| Run | Items | Repeats | Score | 95% interval | Width "
        "| Score range over repeats | Answers changed | Verdicts changed | Hermetic |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    widths = []
    for run in runs:
        correct = run["correct"]
        mean, low, high = stats.accuracy_interval(correct[0])
        widths.append(high - low)
        scores = [sum(repeat) / len(repeat) for repeat in correct]
        lines.append(
            f"| {run['name']} | {len(correct[0])} | {len(correct)} "
            f"| {_points(mean)} | {_points(low)} to {_points(high)} "
            f"| {_points(high - low)} "
            f"| {_points(min(scores))} to {_points(max(scores))} "
            f"| {_points(stats.changed_share(run['texts']))}% "
            f"| {_points(stats.changed_share(correct))}% "
            f"| {'yes' if run['manifest'].get('hermetic') else 'no'} |"
        )
    if len(runs) > 1:
        baseline = runs[0]
        lines += [
            "",
            f"Against {baseline['name']} (first repeat of each, same items):",
            "",
            "| Run | Difference | 95% interval | McNemar p "
            "| Larger than the baseline interval's width |",
            "|---|---|---|---|---|",
        ]
        for run in runs[1:]:
            difference, low, high, p_value = stats.paired_difference(
                baseline["correct"][0], run["correct"][0]
            )
            lines.append(
                f"| {run['name']} | {_points(difference)} "
                f"| {_points(low)} to {_points(high)} | {p_value:.3f} "
                f"| {'yes' if abs(difference) > widths[0] else 'no'} |"
            )
    return "\n".join(lines)
