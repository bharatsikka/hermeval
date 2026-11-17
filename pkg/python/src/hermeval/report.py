# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The report: each run on its own, then each run against the first.

`analyse` computes everything once; `table`, `as_json` and `as_csv` only
present it. The measures are defined in `metrics.py`.
"""

import csv
import io
import json
from pathlib import Path
from typing import Any

from hermeval import metrics


def analyse(directories: list[str | Path]) -> dict[str, Any]:
    """Every measure for the runs in `directories`; the first is the baseline."""
    runs = [metrics.load(directory) for directory in directories]
    # The same spec run in two places has the same directory name.
    names = [run["name"] for run in runs]
    for run in runs:
        if names.count(run["name"]) > 1:
            path = Path(run["directory"])
            run["name"] = f"{path.parent.name}/{path.name}"
    measured = [metrics.measure(run) for run in runs]
    compared = [metrics.compare(runs[0], run) for run in runs[1:]]
    adjusted = metrics.adjust([one["p_value"] for one in compared])
    for one, p_value in zip(compared, adjusted, strict=True):
        one["p_adjusted"] = p_value
        one["exceeds_interval_width"] = (
            abs(one["difference"]) > measured[0]["interval_width"]
        )
    scores = [one["score"] for one in measured]
    return {
        "runs": measured,
        "comparisons": compared,
        "across": metrics.across(runs),
        # The largest gap between any two runs.
        "score_range": max(scores) - min(scores),
    }


def _points(value: float | None, suffix: str = "") -> str:
    return "–" if value is None else f"{100 * value:.1f}{suffix}"


def _number(value: float | None, digits: int = 1) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def _yes(value: bool | None) -> str:
    return "–" if value is None else ("yes" if value else "no")


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def table(directories: list[str | Path]) -> str:
    """The report as Markdown. Scores and shares are percentages."""
    found = analyse(directories)
    runs, compared = found["runs"], found["comparisons"]
    lines = ["Scores (95% interval from the first pass; range over all passes):", ""]
    lines += _table(
        [
            "Run",
            "Items",
            "Passes",
            "Score",
            "95% interval",
            "Width",
            "Score range",
            "Spread",
            "Hermetic",
        ],  # fmt: skip
        [
            [
                r["name"],
                str(r["items"]),
                str(r["passes"]),
                _points(r["score"], "%"),
                f"{_points(r['interval_low'], '%')} to {_points(r['interval_high'], '%')}",
                _points(r["interval_width"]),
                f"{_points(r['score_min'])} to {_points(r['score_max'])}",
                _points(r["score_spread"]),
                _yes(r["hermetic"]),
            ]  # fmt: skip
            for r in runs
        ],
    )
    lines += ["", "Repeatability (repeats of the same seed) and answers:", ""]
    lines += _table(
        [
            "Run",
            "Answers changed",
            "Verdicts changed",
            "Parted at token",
            "Top-1 probability spread",
            "Output tokens",
            "Length spread",
            "Cut off",
            "No answer found",
        ],  # fmt: skip
        [
            [
                r["name"],
                _points(r["answers_changed"], "%"),
                _points(r["verdicts_changed"], "%"),
                _number(r["parted_at_token"]),
                _number(r["top1_probability_spread"], 5),
                _number(r["output_tokens_mean"]),
                _number(r["output_tokens_spread"]),
                _points(r["truncated"], "%"),
                _points(r["unparsed"], "%"),
            ]  # fmt: skip
            for r in runs
        ],
    )
    if any(r["graded_mean"] is not None or r["score_norm"] is not None for r in runs):
        lines += ["", "Task measures (first pass):", ""]
        lines += _table(
            ["Run", "Mean graded score", "Score by probability per character"],
            [
                [r["name"], _points(r["graded_mean"]), _points(r["score_norm"], "%")]
                for r in runs
            ],
        )
    lines += ["", "Timing (first token and between tokens: streamed runs only):", ""]
    lines += _table(
        [
            "Run",
            "Seconds per answer",
            "95th percentile",
            "First token (s)",
            "First token, 95th percentile",
            "Between tokens (ms)",
            "Tokens per second",
            "After the first token",
        ],  # fmt: skip
        [
            [
                r["name"],
                _number(r["seconds_mean"], 2),
                _number(r["seconds_p95"], 2),
                _number(r["first_token_mean"], 3),
                _number(r["first_token_p95"], 3),
                "–"
                if r["between_tokens_mean"] is None
                else f"{1000 * r['between_tokens_mean']:.1f}",
                _number(r["tokens_per_second"]),
                _number(r["decoding_tokens_per_second"]),
            ]  # fmt: skip
            for r in runs
        ],
    )
    lines += ["", "Prompt and who answered:", ""]
    lines += _table(
        [
            "Run",
            "Prompt tokens",
            "Unexplained prompt tokens",
            "System fingerprints",
            "Models reported",
            "Providers reported",
        ],  # fmt: skip
        [
            [
                r["name"],
                "–" if r["prompt_tokens"] is None else str(r["prompt_tokens"]),
                "–"
                if r["prompt_tokens_unexplained"] is None
                else f"{r['prompt_tokens_unexplained']} items",
                ", ".join(r["system_fingerprints"]) or "–",
                ", ".join(r["models_reported"]) or "–",
                ", ".join(r["providers_reported"]) or "–",
            ]
            for r in runs
        ],
    )
    changed = [r["name"] for r in runs if len(r["system_fingerprints"]) > 1]
    if changed:
        lines += [
            "",
            "The system fingerprint changed during: "
            + ", ".join(changed)
            + ". Something behind the endpoint changed within the run.",
        ]
    if compared:
        base = runs[0]["name"]
        lines += ["", f"Against {base} (first pass of each, same items):", ""]
        lines += _table(
            [
                "Run",
                "Difference",
                "95% interval",
                "McNemar p",
                "Adjusted p",
                "Larger than the baseline interval's width",
                "Answers differ",
                "Verdicts differ",
                "Severe",
                "Kappa",
            ],  # fmt: skip
            [
                [
                    c["name"],
                    _points(c["difference"]),
                    f"{_points(c['interval_low'])} to {_points(c['interval_high'])}",
                    f"{c['p_value']:.3f}",
                    f"{c['p_adjusted']:.3f}",
                    _yes(c["exceeds_interval_width"]),
                    _points(c["disagreement"], "%"),
                    _points(c["verdicts_differ"], "%"),
                    _yes(c["severe"]),
                    _number(c["kappa"], 2),
                ]  # fmt: skip
                for c in compared
            ],
        )
        token_keys = (
            "answers_parted", "parted_at_token", "divergence_score", "logprob_rmse",
            "top5_overlap", "length_bias", "length_magnitude", "length_within_zone",
            "prompt_tokens_differ",
        )  # fmt: skip
        # Runs that generated no text (multiple choice by probability) have no
        # token-level measures; leave the table out rather than print dashes.
        generated = any(c[k] is not None for c in compared for k in token_keys)
        if generated:
            lines += ["", f"Token level, against {base}:", ""]
            lines += _table(
                [
                    "Run",
                    "Answers parted",
                    "Parted at token",
                    "Divergence score",
                    "Log-probability error",
                    "Top-5 overlap",
                    "Length bias",
                    "Length magnitude",
                    "Within 25 tokens",
                    "Prompt tokens differ",
                ],  # fmt: skip
                [
                    [
                        c["name"],
                        _points(c["answers_parted"], "%"),
                        _number(c["parted_at_token"]),
                        _number(c["divergence_score"], 3),
                        _number(c["logprob_rmse"], 4),
                        _number(c["top5_overlap"], 3),
                        _number(c["length_bias"]),
                        _number(c["length_magnitude"]),
                        _points(c["length_within_zone"], "%"),
                        "–"
                        if c["prompt_tokens_differ"] is None
                        else f"{c['prompt_tokens_differ']} items",
                    ]  # fmt: skip
                    for c in compared
                ],
            )
        if any(c["choice_logprob_rmse"] is not None for c in compared):
            lines += ["", f"Choices by probability, against {base}:", ""]
            lines += _table(
                [
                    "Run",
                    "Choice log-probability error",
                    "Largest choice log-probability change",
                    "Per-character picks differ",
                ],  # fmt: skip
                [
                    [
                        c["name"],
                        _number(c["choice_logprob_rmse"], 4),
                        _number(c["choice_logprob_max"], 4),
                        _points(c["picks_differ_norm"], "%"),
                    ]
                    for c in compared
                ],
            )
        lines += [
            "",
            f"Largest gap between any two runs: {_points(found['score_range'])} points.",
        ]
    whole = found["across"]
    if whole:
        lines += [
            "",
            f"Across all {whole['runs']} runs (first pass of each, as reference 2 measures):",
            "",
        ]
        lines += _table(
            [
                "Score spread",
                "Score range",
                "Verdicts differ",
                "Answers parted",
                "Parted at token",
                "Top-1 probability spread",
                "Length spread",
            ],  # fmt: skip
            [
                [
                    _points(whole["score_spread"]),
                    _points(whole["score_range"]),
                    _points(whole["verdicts_differ"], "%"),
                    _points(whole["answers_parted"], "%"),
                    _number(whole["parted_at_token"]),
                    _number(whole["top1_probability_spread"], 5),
                    _number(whole["output_tokens_spread"]),
                ]  # fmt: skip
            ],
        )
    with_k = [r for r in runs if sum(k.startswith("pass@") for k in r) > 1]
    if with_k:
        keys = [k for k in with_k[0] if k.startswith("pass@")]
        lines += ["", "Pass@k over the passes of each run:", ""]
        lines += _table(
            ["Run", *keys],
            [[r["name"], *[_points(r.get(k)) for k in keys]] for r in with_k],
        )
    return "\n".join(lines)


def as_json(directories: list[str | Path]) -> str:
    return json.dumps(analyse(directories), indent=2)


def as_csv(directories: list[str | Path]) -> str:
    """Tables one after the other: the runs, the comparisons, and the
    measures across all runs.
    A list (the fingerprints a run saw) is joined with semicolons."""
    found = analyse(directories)
    output = io.StringIO()
    blocks = [found["runs"], found["comparisons"]]
    if found["across"]:
        blocks.append([found["across"]])
    for rows in blocks:
        if not rows:
            continue
        rows = [
            {k: ";".join(v) if isinstance(v, list) else v for k, v in row.items()}
            for row in rows
        ]
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        output.write("\n")
    return output.getvalue().rstrip("\n") + "\n"
