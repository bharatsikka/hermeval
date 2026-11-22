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
from hermeval.spec import spec_hash


def _answers(run: dict) -> dict[tuple, str]:
    return {
        (one["seed"], one["repeat"], record["item"]): record["text"]
        for one in run["passes"]
        for record in one["records"]
    }


def _identity(manifest: dict) -> str | None:
    """What two runs must share to reproduce each other: the spec without
    its [hardware], so that the same evaluation on another GPU type can be
    a reproduction (the strongest kind). Runs without the spec recorded
    fall back to the spec hash."""
    spec = manifest.get("spec")
    if not isinstance(spec, dict):
        return manifest.get("spec_hash")
    return spec_hash({k: v for k, v in spec.items() if k != "hardware"})


def _gpu_models(manifest: dict) -> tuple:
    return tuple(
        sorted({line.split(",")[0].strip() for line in manifest.get("gpus") or []})
    )


def _reproduced(runs: list[dict], measured: list[dict]) -> None:
    """Award *reproduced* to hermetic runs of the same spec (apart from its
    [hardware]), made by two installations of hermeval (their random ids
    differ), that gave byte-identical answers in every pass. What the
    manifests show decides the words: "on other hardware (A40 and RTX
    4090)" when the GPU models (or, without GPUs, the processors) differ,
    the strongest kind; "on another machine" when other recorded hardware
    differs (driver, processor, memory); otherwise "on another installation
    (same hardware type)", since two installations can be on one machine.
    Also note, for each run, whether its hardware differs from the
    baseline's."""
    rank = {
        None: 0,
        "another installation (same hardware type)": 1,
        "another machine": 2,
    }
    for one in measured:
        one["reproduced_with"] = []
        one["reproduced_on"] = None
    for i, first in enumerate(runs):
        for j in range(i + 1, len(runs)):
            second = runs[j]
            a, b = first["manifest"], second["manifest"]
            if (
                measured[i]["level"] in ("hermetic", "reproduced")
                and measured[j]["level"] in ("hermetic", "reproduced")
                and _identity(a) == _identity(b)
                and a.get("machine")
                and b.get("machine")
                and a["machine"] != b["machine"]
                and _answers(first) == _answers(second)
            ):
                models_a, models_b = _gpu_models(a), _gpu_models(b)
                cpu_a = (a.get("host") or {}).get("cpu")
                cpu_b = (b.get("host") or {}).get("cpu")
                if models_a != models_b or (not models_a and cpu_a != cpu_b):
                    where = (
                        "other hardware ("
                        + " and ".join(
                            ", ".join(m) or c or "unknown"
                            for m, c in ((models_a, cpu_a), (models_b, cpu_b))
                        )
                        + ")"
                    )
                elif _hardware(a) != _hardware(b):
                    where = "another machine"
                else:
                    where = "another installation (same hardware type)"
                for one, other in ((i, j), (j, i)):
                    measured[one]["level"] = "reproduced"
                    measured[one]["hermetic"] = True
                    measured[one]["reproduced_with"].append(measured[other]["name"])
                    # Other hardware wins over another machine, which wins
                    # over another installation, when a run is reproduced
                    # by several.
                    current = measured[one]["reproduced_on"]
                    if rank.get(where, 3) > rank.get(current, 3 if current else 0):
                        measured[one]["reproduced_on"] = where
    base = runs[0]["manifest"]
    for run, one in zip(runs, measured, strict=True):
        one["hardware"] = _describe_hardware(run["manifest"])
        one["hardware_differs"] = run is not runs[0] and (
            _hardware(run["manifest"]) != _hardware(base)
        )


def _describe_hardware(manifest: dict) -> str:
    gpus, cpu, memory = _hardware(manifest)
    parts = [", ".join(g.replace(",", " driver ") for g in gpus) or "no NVIDIA GPU"]
    if cpu:
        parts.append(cpu)
    if memory:
        parts.append(f"{round(memory / 1024)} GiB")
    return "; ".join(parts)


def _hardware(manifest: dict) -> tuple:
    """The hardware as the manifest recorded it: GPUs (model and driver),
    processor model and memory. None of these identifies a machine; two
    machines of one type look the same."""
    gpus = tuple(
        ",".join(part.strip() for part in line.split(",")[:2])
        for line in manifest.get("gpus") or []
    )
    host = manifest.get("host") or {}
    return gpus, host.get("cpu"), host.get("memory_mib")


def _unit(run: dict[str, Any]) -> str:
    """A share right is shown with %, a mean or corpus BLEU as points."""
    return "%" if run.get("metric", "accuracy") in ("accuracy", "acc_norm") else ""


def analyse(
    directories: list[str | Path],
    margin: float | None = None,
    adjustment: str = "bh",
) -> dict[str, Any]:
    """Every measure for the runs in `directories`; the first is the baseline.

    `margin` (a share: 0.02 for 2 points) adds an equivalence test to each
    comparison. `adjustment` is "bh" (Benjamini-Hochberg over the runs
    compared with the baseline in this report) or "none"."""
    runs = [metrics.load(directory) for directory in directories]
    # The same spec run in two places has the same directory name.
    names = [run["name"] for run in runs]
    for run in runs:
        if names.count(run["name"]) > 1:
            path = Path(run["directory"])
            run["name"] = f"{path.parent.name}/{path.name}"
    measured = [metrics.measure(run) for run in runs]
    for run, one in zip(runs, measured, strict=True):
        one["comparable"] = run["manifest"].get("comparable", True) is not False
    _reproduced(runs, measured)
    compared = [metrics.compare(runs[0], run, margin) for run in runs[1:]]
    for one, run in zip(compared, measured[1:], strict=True):
        # A run on other data than its pin, or a baseline on other data:
        # the test's p says nothing about the pinned data.
        one["comparable"] = measured[0]["comparable"] and run["comparable"]
    # Adjusted over the comparable comparisons only: one with a run on other
    # data than its pin has no p that says anything about the pinned data.
    family = [one for one in compared if one["comparable"]]
    for key, adjusted_key in (
        ("p_value", "p_adjusted"),
        ("p_value_mean", "p_adjusted_mean"),
    ):
        values = [one[key] for one in family]
        adjusted = metrics.adjust(values) if adjustment == "bh" else values
        for one in compared:
            one[adjusted_key] = None
        for one, p_value in zip(family, adjusted, strict=True):
            one[adjusted_key] = p_value
    scores = [one["score"] for one in measured]
    warnings = []
    for one in measured:
        if one.get("retried"):
            warnings.append(
                f"{one['name']}: {one['retried']} streamed answer"
                f"{'s were' if one['retried'] != 1 else ' was'} cut off before the "
                "engine finished and asked again; the stored answers are the "
                "complete ones."
            )
    for run, one in zip(runs, measured, strict=True):
        if not one["finished"]:
            warnings.append(
                f"{one['name']} is unfinished: {one['passes']} of "
                f"{one['expected_passes'] or '?'} passes complete; it is measured "
                "on those, and its comparisons are not final."
            )
    for run in runs:
        if run["manifest"].get("comparable") is False:
            reasons = "; ".join(run["manifest"].get("not_comparable_because") or [])
            warnings.append(
                f"{run['name']} is not comparable: it ran with --allow-mismatch on "
                f"other data than its pin ({reasons}). Its differences from other "
                "runs say nothing about the pinned data."
            )
    base = runs[0]["manifest"]
    for run in runs[1:]:
        other = run["manifest"]
        a, b = base.get("dataset") or {}, other.get("dataset") or {}
        same_rows = a.get("content_sha256_observed") and a.get(
            "content_sha256_observed"
        ) == b.get("content_sha256_observed")
        if same_rows and a.get("sha256_observed") != b.get("sha256_observed"):
            warnings.append(
                f"{run['name']} read another file than the baseline with the same "
                "rows (their content hashes match): the same data."
            )
        elif not same_rows and a.get("sha256_observed") != b.get("sha256_observed"):
            warnings.append(
                f"{run['name']} read another dataset file than the baseline "
                "(their hashes differ)."
            )
        task_a, task_b = base.get("task") or {}, other.get("task") or {}
        if task_a.get("method") != task_b.get("method") or task_a.get(
            "name"
        ) != task_b.get("name"):
            warnings.append(
                f"{run['name']} scores answers differently from the baseline "
                f"({task_a.get('method')} against {task_b.get('method')}): verdicts "
                "are compared, extracted answers are not."
            )
    return {
        "warnings": warnings,
        "runs": measured,
        "comparisons": compared,
        # The family the adjusted p-values are corrected over: every run in
        # this report against the baseline, and nothing else. A different
        # set of runs gives different adjusted p-values.
        "p_adjustment": {
            "method": "Benjamini-Hochberg" if adjustment == "bh" else "none",
            "family": "each comparable run against the baseline, in this report",
            "comparisons": len(family),
        },
        "across": metrics.across(runs),
        # The largest gap between any two runs.
        "score_range": max(scores) - min(scores),
    }


def _points(value: float | None, suffix: str = "") -> str:
    return "–" if value is None else f"{100 * value:.1f}{suffix}"


def _number(value: float | None, digits: int = 1) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def _p(comparison: dict, key: str, fallback: str | None = None) -> str:
    """A comparison's p, or "–" when a run in it is not comparable."""
    if comparison.get("comparable") is False:
        return "–"
    value = comparison.get(key, comparison.get(fallback) if fallback else None)
    return "–" if value is None else f"{value:.3f}"


def _yes(value: bool | None) -> str:
    return "–" if value is None else ("yes" if value else "no")


def _level(run: dict) -> str:
    """A run's level; for a run from before 0.4.0, which has none, what its
    `hermetic` meant then."""
    if run.get("level"):
        return run["level"]
    return "inputs verified (0.3)" if run.get("hermetic") else "– (0.3)"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return lines + ["| " + " | ".join(row) + " |" for row in rows]


def _range(low: float | None, high: float | None, digits: int = 1) -> str:
    """An interval of shares, in points."""
    if low is None or high is None:
        return "–"
    return f"{100 * low:.{digits}f} to {100 * high:.{digits}f}"


def _with_interval(value, low, high, digits: int = 1) -> str:
    """A number with its 95% interval in brackets, when there is one."""
    if value is None:
        return "–"
    if low is None or high is None:
        return f"{value:.{digits}f}"
    return f"{value:.{digits}f} ({low:.{digits}f}–{high:.{digits}f})"


def table(
    directories: list[str | Path], margin: float | None = None, adjustment: str = "bh"
) -> str:
    """The report as Markdown. Scores and shares are percentages."""
    found = analyse(directories, margin, adjustment)
    runs, compared = found["runs"], found["comparisons"]
    lines = [f"Warning: {text}" for text in found["warnings"]]
    if lines:
        lines.append("")
    lines += [
        "Scores (score and its 95% interval from the first pass; mean and its "
        "interval over all passes, resampling questions with their passes; "
        "range over all passes). The metric is what the score is: accuracy "
        "and acc_norm a share right (Wilson interval); mean the mean of each "
        "answer's 0-1 number and corpus_bleu BLEU over all answers, both x100 "
        "(bootstrap interval):",
        "",
    ]
    lines += _table(
        [
            "Run",
            "Items",
            "Passes",
            "Metric",
            "Score",
            "95% interval",
            "Width",
            "Mean over passes",
            "Its 95% interval",
            "Score range",
            "Spread",
            "Level",
            "Comparable",
        ],  # fmt: skip
        [
            [
                r["name"],
                str(r["items"]),
                str(r["passes"]),
                r.get("metric", "accuracy"),
                _points(r["score"], _unit(r)),
                f"{_points(r['interval_low'], _unit(r))} to "
                f"{_points(r['interval_high'], _unit(r))}",
                _points(r["interval_width"]),
                _points(r["score_mean"], "%"),
                _range(r.get("score_mean_low"), r.get("score_mean_high")),
                f"{_points(r['score_min'])} to {_points(r['score_max'])}",
                _points(r["score_spread"]),
                _level(r),
                "yes" if r.get("comparable", True) else "no: other data than the pin",
            ]  # fmt: skip
            for r in runs
        ],
    )
    for r in runs:
        if r.get("reproduced_with"):
            others = {o["name"]: o for o in runs}
            lines += [
                "",
                f"{r['name']} is reproduced: the same spec on {r['reproduced_on']} "
                f"({', '.join(r['reproduced_with'])}) gave byte-identical answers. "
                f"Hardware: {r['hardware']}; "
                + "; ".join(
                    f"{name}: {others[name]['hardware']}"
                    for name in r["reproduced_with"]
                )
                + ".",
            ]
        elif r.get("level_reason"):
            lines += ["", f"{r['name']} is {r['level']}: {r['level_reason']}."]
    other = [r["name"] for r in runs if r.get("hardware_differs")]
    if other:
        lines += [
            "",
            "Different hardware from the baseline (GPU, driver or processor): "
            + ", ".join(other)
            + ". Their differences include the hardware's: in hermeval's GPU "
            "runs, setups with a deterministic mode (vLLM batch-invariant, "
            "SGLang deterministic, the transformers reference) gave identical "
            "answers on an RTX 4090 and an A40, and the others differed on "
            "0.4-7.4% of verdicts, most in bf16, with no score difference "
            "detected within ±5 points.",
        ]
    lines += [
        "",
        "Repeatability (repeats of the same seed: changed in any of the N "
        "repeats, which grows with N, and the mean over pairs of repeats) and "
        "answers:",
        "",
    ]
    lines += _table(
        [
            "Run",
            "Repeats",
            "Answers changed",
            "Verdicts changed",
            "Answers changed, per pair",
            "Verdicts changed, per pair",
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
                "–"
                if r.get("repeats_compared") is None
                else str(r["repeats_compared"]),
                _points(r["answers_changed"], "%"),
                _points(r["verdicts_changed"], "%"),
                _points(r.get("answers_changed_pairwise"), "%"),
                _points(r.get("verdicts_changed_pairwise"), "%"),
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
            [
                "Run",
                "Share judged right",
                "Mean graded score",
                "Score by probability per character",
            ],
            [
                [
                    r["name"],
                    _points(r.get("share_correct"), "%"),
                    _points(r["graded_mean"]),
                    _points(r["score_norm"], "%"),
                ]
                for r in runs
            ],
        )
    lines += [
        "",
        "Timing (first token and between tokens: streamed runs only; seconds "
        "per answer is latency, throughput counts answers made in parallel):",
        "",
    ]
    lines += _table(
        [
            "Run",
            "Seconds per answer",
            "95th percentile",
            "First token (s)",
            "First token, 95th percentile",
            "Between tokens (ms)",
            "Tokens per second, per answer",
            "After the first token",
            "Throughput (tokens/s)",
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
                _number(r.get("throughput")),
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
        header = [
            "Run",
            "Difference",
            "95% interval",
            "Interval excludes 0",
            "p",
            "Adjusted p",
            "Detectable difference",
        ]
        if margin is not None:
            header += ["Equivalent within the margin", "90% interval"]
        header += [
            "Difference over all passes",
            "Its 95% interval",
            "Its p",
            "Its adjusted p",
        ]
        rows = []
        for c in compared:
            row = [
                c["name"],
                _points(c["difference"]),
                f"{_points(c['interval_low'])} to {_points(c['interval_high'])}",
                _yes(c["interval_excludes_zero"]),
                _p(c, "p_value"),
                _p(c, "p_adjusted"),
                _points(c["minimum_detectable_difference"]),
            ]
            if margin is not None:
                row += [
                    _yes(c["equivalent"]),
                    _range(c["equivalence_low"], c["equivalence_high"]),
                ]
            row += [
                _points(c["difference_mean"]),
                _range(c["difference_mean_low"], c["difference_mean_high"]),
                _p(c, "p_value_mean", "p_value"),
                _p(c, "p_adjusted_mean", "p_adjusted"),
            ]
            rows.append(row)
        lines += [
            "",
            f"Against {base}, the score (first pass of each, same items):",
            "",
        ]
        lines += _table(header, rows)
        family = found["p_adjustment"]
        adjusted_text = (
            f"Adjusted p: {family['method']} over the {family['comparisons']} "
            f"comparable comparison{'s' if family['comparisons'] != 1 else ''} in "
            "this report (each run against the baseline; none with a run on other "
            "data than its pin); another set of runs gives other "
            "values (`--adjust none` reports p unadjusted). "
            if family["method"] != "none"
            else "Adjusted p: not adjusted (`--adjust none`). "
        )
        lines += [
            "",
            "p: McNemar's exact test for a share right, Wilcoxon's signed-rank "
            "test for a mean, a paired bootstrap for corpus BLEU; over all passes, "
            "on each question's mean over its passes: McNemar's test again when "
            "every pass gave each question the same verdict, otherwise a "
            "sign-flip permutation test (Wilcoxon's for a mean). "
            + adjusted_text
            + "Detectable difference (a share right only): the smallest difference "
            "a paired test on these questions would find with 80% power at the 5% "
            "level, for the share of verdicts that differ here (computed after the "
            "runs, so it describes this comparison). "
            "A difference that is not significant is not shown to be zero"
            + (
                f"; equivalence within the margin of ±{100 * margin:g} points holds "
                "when the 90% interval lies inside it."
                if margin is not None
                else "; `--margin` tests equivalence."
            ),
        ]
        lines += ["", f"Against {base}, answers and verdicts (first pass of each):", ""]
        lines += _table(
            [
                "Run",
                "Extracted answers differ",
                "Texts differ",
                "Verdicts differ",
                "Within-run verdict changes",
                "Severe",
                "Agreement",
                "Kappa",
            ],  # fmt: skip
            [
                [
                    c["name"],
                    _points(c["disagreement"], "%"),
                    _points(c.get("texts_differ"), "%"),
                    _points(c["verdicts_differ"], "%"),
                    f"{_points(c.get('verdicts_changed_within_baseline'), '%')} / "
                    f"{_points(c.get('verdicts_changed_within'), '%')}",
                    _yes(c["severe"]),
                    _points(c["agreement"], "%"),
                    _number(c["kappa"], 2),
                ]  # fmt: skip
                for c in compared
            ],
        )
        notes = sorted(
            {c["disagreement_note"] for c in compared if c.get("disagreement_note")}
        )
        if notes:
            lines += ["", "Extracted answers " + "; ".join(notes) + "."]
        lines += [
            "",
            "Within-run verdict changes: how often the baseline and this run "
            "change verdicts between their own repeats, per pair of repeats "
            "(– without repeats). Verdicts differ by at least that much from "
            "noise alone.",
        ]
        token_keys = (
            "answers_parted", "parted_at_token", "divergence_score", "logprob_rmse",
            "top5_overlap", "length_bias", "length_magnitude", "length_within_zone",
            "prompt_tokens_differ",
        )  # fmt: skip
        # Runs that generated no text (multiple choice by probability) have no
        # token-level measures; leave the table out rather than print dashes.
        generated = any(c[k] is not None for c in compared for k in token_keys)
        if generated:
            lines += [
                "",
                f"Token level, against {base} (95% intervals in brackets):",
                "",
            ]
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
                        _with_interval(
                            c["parted_at_token"],
                            c.get("parted_at_token_low"),
                            c.get("parted_at_token_high"),
                        ),
                        _number(c["divergence_score"], 3),
                        _with_interval(
                            c["logprob_rmse"],
                            c.get("logprob_rmse_low"),
                            c.get("logprob_rmse_high"),
                            4,
                        ),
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
            f"Across all {whole['runs']} runs (first pass of each, as reference 2 "
            "measures; *in any run* grows with the number of runs, *per pair* "
            "does not; *variance between runs* uses every pass):",
            "",
        ]
        lines += _table(
            [
                "Score spread",
                "Score range",
                "Verdicts differ in any run",
                "Verdicts differ, per pair",
                "Variance between runs",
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
                    _points(whole.get("verdicts_differ_pairwise"), "%"),
                    _points(whole.get("share_between_runs"), "%"),
                    _points(whole["answers_parted"], "%"),
                    _number(whole["parted_at_token"]),
                    _number(whole["top1_probability_spread"], 5),
                    _number(whole["output_tokens_spread"]),
                ]  # fmt: skip
            ],
        )
    # pass@k only where passes differ: over identical passes it equals the
    # score, and at temperature 0 it measures how much answers change.
    with_k = [
        r
        for r in runs
        if sum(k.startswith("pass@") for k in r) > 1
        and r.get("pass_at_k_informative", True)
    ]
    if with_k:
        keys = [k for k in with_k[0] if k.startswith("pass@")]
        greedy = [r["name"] for r in with_k if r.get("temperature") == 0]
        lines += ["", "Pass@k over the passes of each run:", ""]
        lines += _table(
            ["Run", *keys],
            [[r["name"], *[_points(r.get(k)) for k in keys]] for r in with_k],
        )
        if greedy:
            lines += [
                "",
                "At temperature 0 ("
                + ", ".join(greedy)
                + "), pass@k above 1 counts answers that change between passes: "
                "it measures nondeterminism, not ability.",
            ]
    return "\n".join(lines)


def as_json(
    directories: list[str | Path], margin: float | None = None, adjustment: str = "bh"
) -> str:
    return json.dumps(analyse(directories, margin, adjustment), indent=2)


def as_csv(
    directories: list[str | Path], margin: float | None = None, adjustment: str = "bh"
) -> str:
    """Tables one after the other: the runs, the comparisons, and the
    measures across all runs.
    A list (the fingerprints a run saw) is joined with semicolons."""
    found = analyse(directories, margin, adjustment)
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
