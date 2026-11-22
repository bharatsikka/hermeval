# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Measures over stored answers.

The definitions follow the studies hermeval builds on (see the README's
references): the disagreement rate, length error, divergence index, top-1
log-probability error and top-5 overlap of [1]; the spread of accuracy,
of output length and of the top-1 probability across repeats of [2]; the
agreement and severity measures of [3].

A *pass* is one trip through the dataset: one seed, one repeat.
"""

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermeval import scoring, stats

# [1]: lengths within this many tokens of the baseline keep an answer's
# structure ("roughly one to two sentences").
LENGTH_ZONE = 25
# [3]: a change of verdict on more than this share of items is severe.
SEVERE = 0.05


def incomplete(record: dict[str, Any]) -> bool:
    """A stored answer that was streamed and has no finish reason: cut off
    before the engine finished (hermeval 0.6.0 stored such answers)."""
    return (
        "first_token_seconds" in record
        and record.get("finish_reason") is None
        and "choices" not in record
    )


def load(directory: str | Path) -> dict[str, Any]:
    """A run: its manifest and its complete passes, in order."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())
    passes: dict[tuple[Any, int], dict[int, dict]] = {}
    with open(directory / "responses.jsonl", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                record = json.loads(line)
                # A streamed answer stored cut off (by 0.6.0) is not an
                # answer: its question counts as unanswered until asked again.
                if incomplete(record):
                    continue
                key = (record.get("seed"), record["repeat"])
                passes.setdefault(key, {})[record["item"]] = record
    if not passes:
        raise ValueError(f"{directory}: no responses")
    expected_items, expected_passes = expected(manifest)
    seen = max(max(found) + 1 for found in passes.values())
    items = expected_items or seen
    complete = [
        {"seed": seed, "repeat": repeat, "records": [found[i] for i in range(items)]}
        for (seed, repeat), found in passes.items()
        if all(i in found for i in range(items))
    ]
    if not complete:
        answered = max(len(found) for found in passes.values())
        raise ValueError(
            f"{directory}: no complete pass through the dataset "
            f"({answered} of {items} questions answered); the run is unfinished: "
            "run its spec again to continue it"
        )
    # A run is finished when every pass its spec asks for is complete (and,
    # for runs whose manifest does not say, when it wrote its summary).
    if expected_passes is None:
        finished = (directory / "summary.json").exists()
    else:
        finished = len(complete) >= expected_passes
    return {
        "name": directory.name,
        "directory": str(directory),
        "manifest": manifest,
        "passes": complete,
        "finished": finished,
        "expected_passes": expected_passes,
    }


def expected(manifest: dict) -> tuple[int | None, int | None]:
    """How many questions and passes the run's spec asks for, from its
    manifest: (None, None) where the manifest does not say (older runs)."""
    spec = manifest.get("spec") or {}
    items = (manifest.get("prompts") or {}).get("items")
    if not spec:
        return items, None
    determinism = spec.get("determinism") or {}
    seeds = determinism.get("seeds") or [(spec.get("settings") or {}).get("seed")]
    return items, len(seeds) * determinism.get("repeats", 1)


# ---- one answer


def tokens(record: dict) -> list[dict] | None:
    """The answer's tokens with their probabilities, when they were recorded.

    A last token with no text (the end-of-answer marker) is left out: some
    engines report it and some do not, and with streaming llama.cpp itself
    does not.
    """
    try:
        found = list(record["raw"]["choices"][0]["logprobs"]["content"] or [])
    except (KeyError, IndexError, TypeError):
        return None
    while found and not found[-1].get("bytes") and not found[-1].get("token"):
        found.pop()
    return found or None


def _identity(token: dict) -> Any:
    """What makes two tokens the same token. Engines disagree on what they
    report (llama.cpp gives ids, Ollama does not), so the token's bytes are
    used, which every engine gives; its text otherwise."""
    if token.get("bytes") is not None:
        return tuple(token["bytes"])
    return token.get("token")


def output_tokens(record: dict) -> int | None:
    count = record.get("completion_tokens")
    if count is None:
        count = (record.get("raw", {}).get("usage") or {}).get("completion_tokens")
    return count


# ---- two answers to the same question


def divergence(a: dict, b: dict) -> tuple[int, float] | None:
    """Where two answers part: the index of the first differing token, and
    that index divided by the longer answer's length (1.0: identical).

    None when token detail was not recorded for both.
    """
    first, second = tokens(a), tokens(b)
    if first is None or second is None:
        return None
    longest = max(len(first), len(second))
    for index, (x, y) in enumerate(zip(first, second, strict=False)):
        if _identity(x) != _identity(y):
            return index, index / longest
    shared = min(len(first), len(second))
    return shared, (shared / longest if longest else 1.0)


def prefix_drift(a: dict, b: dict) -> tuple[float, float] | None:
    """On the tokens two answers share before they part: the root mean
    squared difference of the chosen token's log-probability, and the mean
    overlap (Jaccard) of the five most probable tokens."""
    parted = divergence(a, b)
    if parted is None or parted[0] == 0:
        return None
    first, second = tokens(a)[: parted[0]], tokens(b)[: parted[0]]
    squared = [
        (x["logprob"] - y["logprob"]) ** 2 for x, y in zip(first, second, strict=True)
    ]
    overlaps = []
    for x, y in zip(first, second, strict=True):
        left = {_identity(t) for t in x.get("top_logprobs") or []}
        right = {_identity(t) for t in y.get("top_logprobs") or []}
        if left and right:
            overlaps.append(len(left & right) / len(left | right))
    rmse = math.sqrt(sum(squared) / len(squared))
    return rmse, (sum(overlaps) / len(overlaps) if overlaps else float("nan"))


# ---- helpers


def _mean(values: list[float]) -> float | None:
    values = [v for v in values if v is not None and not math.isnan(v)]
    return sum(values) / len(values) if values else None


def _spread(values: list[float]) -> float | None:
    """Sample standard deviation; None with fewer than two values."""
    values = [v for v in values if v is not None]
    if len(values) < 2:
        return None
    centre = sum(values) / len(values)
    return math.sqrt(sum((v - centre) ** 2 for v in values) / (len(values) - 1))


def _percentile(values: list[float], share: float) -> float | None:
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return values[min(len(values) - 1, math.ceil(share * len(values)) - 1)]


def _repeat_groups(run: dict) -> list[list[dict]]:
    """Passes that should be identical: the repeats of each seed."""
    groups: dict[Any, list[dict]] = {}
    for one in run["passes"]:
        groups.setdefault(one["seed"], []).append(one)
    return [group for group in groups.values() if len(group) > 1]


def _streaming(records: list[dict]) -> dict[str, Any]:
    first = [
        r["first_token_seconds"]
        for r in records
        if r.get("first_token_seconds") is not None
    ]
    gaps = [gap for r in records for gap in r.get("token_gaps") or []]
    decoding = []
    for r in records:
        start, count = r.get("first_token_seconds"), output_tokens(r)
        if start is not None and count and count > 1 and r.get("seconds", 0) > start:
            decoding.append((count - 1) / (r["seconds"] - start))
    return {
        "first_token_mean": _mean(first),
        "first_token_p50": _percentile(first, 0.50),
        "first_token_p95": _percentile(first, 0.95),
        "first_token_p99": _percentile(first, 0.99),
        "between_tokens_mean": _mean(gaps),
        "between_tokens_p95": _percentile(gaps, 0.95),
        "decoding_tokens_per_second": _mean(decoding),
    }


# ---- one run


def metric_of(run: dict) -> str:
    """What a run's score is computed on (scoring.METRICS): the task's
    declared metric, else its method's default. Runs from before 0.6.0
    record none and were scored as a share right."""
    task = run["manifest"].get("task") or {}
    if task.get("metric"):
        return task["metric"]
    return "accuracy"


def _item_values(records: list[dict], metric: str) -> list[float]:
    """Each answer's value under a metric that is a mean over answers."""
    if metric == "acc_norm":
        return [float(bool(r.get("correct_norm"))) for r in records]
    if metric == "mean":
        return [float(r.get("graded") or 0.0) for r in records]
    return [float(bool(r["correct"])) for r in records]


def _corpus(records: list[dict]):
    """corpus BLEU over a subset of answers, given by index."""
    counts = [r.get("bleu_counts") for r in records]
    if any(c is None for c in counts):
        raise ValueError("corpus BLEU needs each answer's bleu_counts (hermeval 0.6.0)")

    def statistic(indices: list[int]) -> float:
        return scoring.corpus_bleu([counts[i] for i in indices]) or 0.0

    return statistic


def score_of(records: list[dict], metric: str) -> tuple[float, float, float]:
    """A pass's score under `metric`, with its 95% interval: Wilson's for a
    share right, a bootstrap over questions otherwise."""
    if metric == "corpus_bleu":
        return stats.statistic_interval(_corpus(records), len(records))
    values = _item_values(records, metric)
    if metric in ("accuracy", "acc_norm"):
        return stats.accuracy_interval([bool(v) for v in values])
    return stats.mean_interval(values)


def _score_all_passes(
    passes: list[list[dict]], metric: str
) -> tuple[float, float, float]:
    """The score over every pass, resampling questions with their passes."""
    if metric == "corpus_bleu":
        statistics = [_corpus(records) for records in passes]

        def pooled(indices: list[int]) -> float:
            return sum(f(indices) for f in statistics) / len(statistics)

        return stats.statistic_interval(pooled, len(passes[0]))
    return stats.clustered_interval([_item_values(r, metric) for r in passes])


def paired_test(
    base: list[dict], other: list[dict], metric: str, level: float = 0.95
) -> tuple[float, float, float, float]:
    """`other` minus `base` on the same questions under `metric`: the
    difference, its paired interval and a p-value (McNemar's exact test for
    a share right, Wilcoxon's signed-rank test for a mean, a paired
    bootstrap for corpus BLEU)."""
    if metric == "corpus_bleu":
        return stats.paired_statistic_test(
            _corpus(base), _corpus(other), len(base), level=level
        )
    a, b = _item_values(base, metric), _item_values(other, metric)
    if metric in ("accuracy", "acc_norm"):
        return stats.paired_difference(
            [bool(v) for v in a], [bool(v) for v in b], level=level
        )
    return stats.paired_mean_test(a, b, level=level)


def _paired_all_passes(
    base: list[list[dict]], other: list[list[dict]], metric: str, level: float = 0.95
) -> tuple[float, float, float, float]:
    """The same over every pass: each question's mean over its passes and a
    bootstrap over questions. The test: McNemar's exact test when every pass
    gave each question the same verdict (so it is the single pass's), else a
    sign-flip permutation test on the per-question differences, or
    Wilcoxon's for a mean (corpus BLEU: the mean over passes, bootstrapped)."""
    if metric == "corpus_bleu":
        fa = [_corpus(r) for r in base]
        fb = [_corpus(r) for r in other]
        return stats.paired_statistic_test(
            lambda i: sum(f(i) for f in fa) / len(fa),
            lambda i: sum(f(i) for f in fb) / len(fb),
            len(base[0]),
            level=level,
        )
    a = [
        sum(v) / len(v)
        for v in zip(*[_item_values(r, metric) for r in base], strict=True)
    ]
    b = [
        sum(v) / len(v)
        for v in zip(*[_item_values(r, metric) for r in other], strict=True)
    ]
    if all(v in (0.0, 1.0) for v in a + b):
        # Every pass gave each question the same verdict: the test is the
        # single pass's, McNemar's exact test, whatever the number of passes.
        return stats.paired_difference(
            [v == 1.0 for v in a], [v == 1.0 for v in b], level=level
        )
    if metric == "mean":
        return stats.paired_mean_test(a, b, level=level)
    # A share right whose verdicts change between passes: a sign-flip
    # permutation test on each question's difference of means (questions as
    # clusters).
    return stats.paired_permutation_test(a, b, level=level)


def measure(run: dict) -> dict[str, Any]:
    """Everything reported about a single run."""
    passes = run["passes"]
    first = passes[0]["records"]
    items = len(first)
    correct = [[r["correct"] for r in one["records"]] for one in passes]
    metric = metric_of(run)
    score, low, high = score_of(first, metric)
    scores = [score_of(one["records"], metric)[0] for one in passes]
    # Over every pass, resampling questions with their passes: for a run
    # whose answers change between passes, the first pass is one draw.
    if len(passes) > 1:
        _, mean_low, mean_high = _score_all_passes(
            [one["records"] for one in passes], metric
        )
    else:
        mean_low, mean_high = low, high

    # Repeats of the same seed should give the same answers.
    groups = _repeat_groups(run)
    changed = verdicts_changed = parted_share = parted_at = top1_spread = None
    pairwise_answers = pairwise_verdicts = None
    repeats_compared = max((len(group) for group in groups), default=None)
    if groups:
        answer_rates, verdict_rates = [], []
        for group in groups:
            texts = [[r["text"] for r in one["records"]] for one in group]
            verdicts = [[r["correct"] for r in one["records"]] for one in group]
            answer_rates.append(stats.pairwise_changed(texts))
            verdict_rates.append(stats.pairwise_changed(verdicts))
        pairwise_answers = _mean(answer_rates)
        pairwise_verdicts = _mean(verdict_rates)
        text_changed = [False] * items
        verdict_changed = [False] * items
        indices, probability_spreads = [], []
        token_detail = True
        for group in groups:
            base = group[0]["records"]
            for i in range(items):
                answers = [one["records"][i] for one in group]
                if len({a["text"] for a in answers}) > 1:
                    text_changed[i] = True
                if len({a["correct"] for a in answers}) > 1:
                    verdict_changed[i] = True
                found = [divergence(base[i], other) for other in answers[1:]]
                if any(f is None for f in found):
                    token_detail = False
                    continue
                earliest = min(f[0] for f in found)
                if any(f[1] < 1.0 for f in found):
                    indices.append(earliest)
                # The spread of the chosen token's probability across the
                # repeats, at each position before they part.
                sequences = [tokens(a)[:earliest] for a in answers]
                for position in zip(*sequences, strict=True):
                    spread = _spread([math.exp(t["logprob"]) for t in position])
                    if spread is not None:
                        probability_spreads.append(spread)
        changed = sum(text_changed) / items
        verdicts_changed = sum(verdict_changed) / items
        if token_detail:
            parted_share = len(indices) / items
            parted_at = _mean(indices)
            top1_spread = _mean(probability_spreads)

    lengths = [output_tokens(r) for r in first]
    length_spreads = [
        _spread([output_tokens(one["records"][i]) for one in passes])
        for i in range(items)
    ]
    seconds = [r.get("seconds") for r in first]
    timed = [
        (output_tokens(r), r.get("seconds")) for one in passes for r in one["records"]
    ]
    timed = [(n, s) for n, s in timed if n is not None and s]
    # Throughput: answer tokens per second of wall-clock time, per pass, from
    # when the first request of the pass started to when its last answer
    # arrived. Unlike tokens per second of each answer, it counts answers
    # produced in parallel. Needs `finished_at` (hermeval 0.4.0 and later).
    throughputs = []
    for one in passes:
        records = one["records"]
        if not all(r.get("finished_at") and r.get("seconds") for r in records):
            throughputs = []
            break
        span = busy_seconds(records)
        counted = [output_tokens(r) for r in records]
        if span > 0 and all(c is not None for c in counted):
            throughputs.append(sum(counted) / span)
    settings = (run["manifest"].get("spec") or {}).get("settings") or {}
    temperature = settings.get("temperature")
    # pass@k over passes that all give the same verdicts says nothing; at
    # temperature 0 it measures how much answers change, not ability.
    identical_passes = all(len(set(verdicts)) == 1 for verdicts in zip(*correct))
    rendered = [
        r
        for r in first
        if r.get("prompt")
        and r["prompt"].get("token_count") is not None
        and r.get("prompt_tokens") is not None
    ]
    reached = final_level(run)
    return {
        "name": run["name"],
        "items": items,
        "seeds": len({one["seed"] for one in passes}),
        "passes": len(passes),
        "score": score,
        "interval_low": low,
        "interval_high": high,
        "interval_width": high - low,
        "score_mean": sum(scores) / len(scores),
        "score_mean_low": mean_low,
        "score_mean_high": mean_high,
        **pass_at_k(correct),
        "temperature": temperature,
        "pass_at_k_informative": len(passes) > 1 and not identical_passes,
        "score_spread": _spread(scores),
        "score_min": min(scores),
        "score_max": max(scores),
        # Changed in any of N repeats (grows with N; 1 minus it is TARr@N
        # and TARa@N in reference 9), and the mean over pairs of repeats
        # (independent of N).
        "repeats_compared": repeats_compared,
        "answers_changed": changed,
        "verdicts_changed": verdicts_changed,
        "answers_changed_pairwise": pairwise_answers,
        "verdicts_changed_pairwise": pairwise_verdicts,
        "answers_parted": parted_share,
        "parted_at_token": parted_at,
        "top1_probability_spread": top1_spread,
        "output_tokens_mean": _mean(lengths),
        "output_tokens_spread": _mean(length_spreads),
        "truncated": sum(r.get("finish_reason") == "length" for r in first) / items,
        "unparsed": (
            sum(r["predicted"] is None for r in first) / items
            if all("predicted" in r for r in first)
            else None
        ),
        "seconds_mean": _mean(seconds),
        "seconds_p95": _percentile(seconds, 0.95),
        "tokens_per_second": (
            sum(n for n, _ in timed) / sum(s for _, s in timed) if timed else None
        ),
        "throughput": _mean(throughputs) if throughputs else None,
        # Streamed runs only ([1], Appendix B): seconds to the first token,
        # seconds between tokens, and tokens per second after the first.
        **_streaming([r for one in passes for r in one["records"]]),
        # Who answered, as the engine or service reported it. More than one
        # value within a run means something changed behind the endpoint.
        "system_fingerprints": sorted(
            {
                str(r["raw"].get("system_fingerprint"))
                for one in passes
                for r in one["records"]
                if r.get("raw", {}).get("system_fingerprint")
            }
        ),
        "models_reported": sorted(
            {
                str(r["raw"].get("model"))
                for one in passes
                for r in one["records"]
                if r.get("raw", {}).get("model")
            }
        ),
        "providers_reported": sorted(
            {
                str(r["raw"].get("provider"))
                for one in passes
                for r in one["records"]
                if r.get("raw", {}).get("provider")
            }
        ),
        "prompt_tokens": sum(r["prompt_tokens"] or 0 for r in first)
        if all(r.get("prompt_tokens") is not None for r in first)
        else None,
        # Items where the engine counted a different number of prompt tokens
        # than the rendered prompt has: a token the engine added on its own.
        "prompt_tokens_unexplained": (
            sum(r["prompt"]["token_count"] != r["prompt_tokens"] for r in rendered)
            if rendered
            else None
        ),
        "token_detail": tokens(first[0]) is not None,
        # The run's level once finished; None for runs from before 0.4.0,
        # whose `hermetic` meant the dataset and weights were verified.
        # Whether every pass the spec asks for is complete; a run stopped
        # part-way is measured on its complete passes only.
        "finished": run.get("finished", True),
        "expected_passes": run.get("expected_passes"),
        "level": reached[0],
        "level_reason": reached[1],
        "hermetic": (
            reached[0] == "hermetic"
            if reached[0] is not None or "level" in run["manifest"]
            else bool(run["manifest"].get("hermetic"))
        ),
        # False for a run made with --allow-mismatch on other data than
        # its pin.
        "comparable": run["manifest"].get("comparable", True),
        # Streamed answers asked again because the stream was cut off.
        "retried": sum(1 for one in passes for r in one["records"] if r.get("retries")),
        # What "score" is: scoring.METRICS.
        "metric": metric,
        # The share of answers judged right, whatever the metric (for a
        # graded method, the share at or above its threshold).
        "share_correct": sum(correct[0]) / items,
        # Token F1, ROUGE-L and BLEU: the mean of each answer's number from
        # 0 to 1 (the score above is the share at or above the threshold).
        "graded_mean": (
            _mean([r["graded"] for r in first])
            if all("graded" in r for r in first)
            else None
        ),
        # Multiple choice by probability: the share right when each choice's
        # log-probability is divided by its length in characters (the
        # harness's acc_norm; the score above is its acc).
        "score_norm": (
            sum(bool(r["correct_norm"]) for r in first) / items
            if all("correct_norm" in r for r in first)
            else None
        ),
    }


# ---- a run against the baseline


def kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa: agreement of two sets of verdicts beyond chance."""
    n = len(a)
    agree = sum(x == y for x, y in zip(a, b, strict=True)) / n
    chance = (sum(a) / n) * (sum(b) / n) + (1 - sum(a) / n) * (1 - sum(b) / n)
    return None if chance == 1 else (agree - chance) / (1 - chance)


def _within(run: dict) -> float | None:
    """How often a run's own verdicts change between repeats of one seed,
    over pairs of repeats: the noise floor for its differences from
    another run. None without repeats."""
    rates = [
        stats.pairwise_changed(
            [[r["correct"] for r in one["records"]] for one in group]
        )
        for group in _repeat_groups(run)
    ]
    return _mean(rates)


def compare(baseline: dict, run: dict, margin: float | None = None) -> dict[str, Any]:
    """A run against the baseline, on the first pass of each, and on every
    pass where either has several.

    `margin`, a share (0.02 for 2 points), asks for an equivalence test: the
    two scores are equivalent within it when the paired 90% interval of the
    difference lies inside plus and minus the margin (two one-sided tests at
    the 5% level)."""
    base, other = baseline["passes"][0]["records"], run["passes"][0]["records"]
    if len(base) != len(other):
        raise ValueError(
            f"{run['name']} has {len(other)} items, {baseline['name']} has {len(base)}"
        )
    hashes = [
        (x.get("item_sha256"), y.get("item_sha256"))
        for x, y in zip(base, other, strict=True)
    ]
    if any(x and y and x != y for x, y in hashes):
        raise ValueError(f"{run['name']} and {baseline['name']} are on different items")
    items = len(base)
    metric = metric_of(baseline)
    if metric_of(run) != metric:
        raise ValueError(
            f"{run['name']} is scored by {metric_of(run)}, {baseline['name']} by "
            f"{metric}; their scores cannot be compared"
        )
    a = [r["correct"] for r in base]
    b = [r["correct"] for r in other]
    difference, low, high, p_value = paired_test(base, other, metric)
    flips = sum(x != y for x, y in zip(a, b, strict=True)) / items
    passes_a = [one["records"] for one in baseline["passes"]]
    passes_b = [one["records"] for one in run["passes"]]
    several = len(passes_a) > 1 or len(passes_b) > 1
    if several:
        mean_difference, mean_low, mean_high, p_value_mean = _paired_all_passes(
            passes_a, passes_b, metric
        )
    else:
        mean_difference, mean_low, mean_high, p_value_mean = (
            difference,
            low,
            high,
            p_value,
        )
    equivalence = {}
    if margin is not None:
        # Over every pass when either run has several: the first pass of a
        # run whose answers change is one draw of it.
        if several:
            _, low90, high90, _ = _paired_all_passes(
                passes_a, passes_b, metric, level=0.90
            )
        else:
            _, low90, high90, _ = paired_test(base, other, metric, level=0.90)
        equivalence = {
            "equivalence_margin": margin,
            "equivalence_low": low90,
            "equivalence_high": high90,
            "equivalent": -margin < low90 and high90 < margin,
        }
    # Extracted answers are compared only when both runs extract the same
    # kind of value (the same scoring method, with `predicted` recorded):
    # a number against a letter, or a verdict against a number, says nothing.
    kind_a = (baseline["manifest"].get("task") or {}).get("method")
    kind_b = (run["manifest"].get("task") or {}).get("method")
    comparable = (
        kind_a == kind_b
        and all("predicted" in x for x in base)
        and all("predicted" in y for y in other)
    )
    disagreement = (
        sum(x["predicted"] != y["predicted"] for x, y in zip(base, other, strict=True))
        / items
        if comparable
        else None
    )
    texts_differ = (
        sum(x.get("text") != y.get("text") for x, y in zip(base, other, strict=True))
        / items
    )
    lengths = [
        (output_tokens(y) - output_tokens(x))
        for x, y in zip(base, other, strict=True)
        if output_tokens(x) is not None and output_tokens(y) is not None
    ]
    parted = [divergence(x, y) for x, y in zip(base, other, strict=True)]
    drift = [prefix_drift(x, y) for x, y in zip(base, other, strict=True)]
    drift = [d for d in drift if d is not None]
    detail = all(p is not None for p in parted)
    parted_positions = [p[0] for p in parted if p and p[1] < 1.0] if detail else []
    parted_interval = stats.interval_of_mean(parted_positions)
    rmse_interval = stats.interval_of_mean([d[0] for d in drift])
    prompts = [
        (x.get("prompt_tokens"), y.get("prompt_tokens"))
        for x, y in zip(base, other, strict=True)
    ]
    counted = [(x, y) for x, y in prompts if x is not None and y is not None]
    return {
        "name": run["name"],
        "baseline": baseline["name"],
        "difference": difference,
        "interval_low": low,
        "interval_high": high,
        # Whether the paired 95% interval leaves out 0: a difference this
        # design can tell from chance.
        "interval_excludes_zero": low > 0 or high < 0,
        # Over every pass (the same as the first pass for single passes).
        "difference_mean": mean_difference,
        "difference_mean_low": mean_low,
        "difference_mean_high": mean_high,
        "p_value": p_value,
        # The test over every pass (questions as clusters), the same as the
        # first pass's for single passes.
        "p_value_mean": p_value_mean,
        "metric": metric,
        # The smallest difference a paired test on these questions would
        # detect with 80% power at the 5% level, given the share of
        # verdicts that differ (for a share right only; computed from the
        # discordance observed, so it describes this comparison).
        "minimum_detectable_difference": (
            stats.minimum_detectable(flips, items)
            if metric in ("accuracy", "acc_norm")
            else None
        ),
        **equivalence,
        # The share of questions whose extracted answers differ (None when the
        # two runs extract different kinds of value), and whose texts differ.
        "disagreement": disagreement,
        "disagreement_note": None
        if comparable
        else (
            f"not compared: the runs score differently ({kind_a} and {kind_b})"
            if kind_a != kind_b
            else "not compared: a run does not record its extracted answers"
        ),
        "texts_differ": texts_differ,
        "verdicts_differ": flips,
        # Each run's own verdict changes between its repeats, over pairs of
        # repeats: the part of "verdicts differ" each run shows against
        # itself.
        "verdicts_changed_within_baseline": _within(baseline),
        "verdicts_changed_within": _within(run),
        "severe": flips > SEVERE,
        "agreement": 1 - flips,
        "kappa": kappa(a, b),
        "length_bias": _mean(lengths),
        "length_magnitude": _mean([abs(v) for v in lengths]),
        "length_within_zone": (
            sum(abs(v) <= LENGTH_ZONE for v in lengths) / len(lengths)
            if lengths
            else None
        ),
        "answers_parted": sum(p[1] < 1.0 for p in parted) / items if detail else None,
        "parted_at_token": _mean([p[0] for p in parted if p[1] < 1.0])
        if detail
        else None,
        "parted_at_token_low": parted_interval[0] if parted_interval else None,
        "parted_at_token_high": parted_interval[1] if parted_interval else None,
        "divergence_score": _mean([p[1] for p in parted]) if detail else None,
        "logprob_rmse": _mean([d[0] for d in drift]) if drift else None,
        "logprob_rmse_low": rmse_interval[0] if rmse_interval else None,
        "logprob_rmse_high": rmse_interval[1] if rmse_interval else None,
        "top5_overlap": _mean([d[1] for d in drift]) if drift else None,
        "prompt_tokens_differ": sum(x != y for x, y in counted) if counted else None,
        **choice_drift(base, other),
    }


def _choice_logprobs(record: dict) -> list[float] | None:
    choices = record.get("choices")
    if not isinstance(choices, list) or not choices:
        return None
    if not all(isinstance(c, dict) and "logprob" in c for c in choices):
        return None
    return [c["logprob"] for c in choices]


def choice_drift(base: list[dict], other: list[dict]) -> dict[str, Any]:
    """Multiple choice by probability, two runs on the same items: how far
    each choice's log-probability moved (root mean square, over every
    choice of every item), the largest move, and how often acc_norm's pick
    differs. None when either run did not score choices."""
    pairs = [
        (_choice_logprobs(x), _choice_logprobs(y))
        for x, y in zip(base, other, strict=True)
    ]
    if not pairs or any(a is None or b is None or len(a) != len(b) for a, b in pairs):
        return {
            "choice_logprob_rmse": None,
            "choice_logprob_max": None,
            "picks_differ_norm": None,
        }
    moves = [x - y for a, b in pairs for x, y in zip(a, b, strict=True)]
    return {
        "choice_logprob_rmse": math.sqrt(sum(m * m for m in moves) / len(moves)),
        "choice_logprob_max": max(abs(m) for m in moves),
        "picks_differ_norm": sum(
            x.get("predicted_norm") != y.get("predicted_norm")
            for x, y in zip(base, other, strict=True)
        )
        / len(base),
    }


def adjust(p_values: list[float]) -> list[float]:
    """Benjamini-Hochberg adjusted p-values, for several comparisons at once."""
    count = len(p_values)
    order = sorted(range(count), key=lambda i: p_values[i])
    adjusted = [0.0] * count
    smallest = 1.0
    for rank, index in reversed(list(enumerate(order, start=1))):
        smallest = min(smallest, p_values[index] * count / rank)
        adjusted[index] = smallest
    return adjusted


def pass_at_k(passes: list[list[bool]]) -> dict[str, float]:
    """The chance that at least one of k answers to a question is right,
    averaged over the questions, for k = 1, 2, 4, ... up to the number of
    passes (the unbiased estimate of Chen et al., used in reference 2).
    pass@1 is the mean score over all passes."""
    count = len(passes)
    items = list(zip(*passes, strict=True))
    found = {}
    k = 1
    while k <= count:
        total = 0.0
        for verdicts in items:
            right = sum(verdicts)
            if count - right < k:
                total += 1.0
            else:
                total += 1.0 - math.comb(count - right, k) / math.comb(count, k)
        found[f"pass@{k}"] = total / len(items)
        k *= 2
    if count not in (2**i for i in range(count.bit_length())):
        total = sum(1.0 if any(v) else 0.0 for v in items)
        found[f"pass@{count}"] = total / len(items)
    return found


def variance_components(runs: list[dict]) -> dict[str, Any] | None:
    """How the verdicts' variation splits between runs and within them.

    For each question, its verdicts (1 right, 0 wrong) over every pass of
    every run. The variance *within* runs is the mean, over runs with
    repeats, of the sample variance of that question's verdicts across one
    run's passes. The variance *between* runs is the sample variance,
    across runs, of each run's share right on that question, less the part
    of it that within-run variation alone produces (the within variance
    divided by the run's number of passes, for each run, averaged): a run's
    mean over few passes varies by itself, and without the correction that
    variation is counted as a difference between runs (the usual one-way
    random-effects estimate; a negative estimate is reported as 0). Runs
    without repeats are taken to vary within as the runs with repeats do,
    on average; with no run repeated, the within variance is unknown and
    nothing is subtracted. Both are averaged over the questions. The share
    between runs is the part of the variation that comes from what differs
    between the runs (engine, precision, settings), against the part each
    run shows on its own when repeated (a one-way decomposition, as in
    reference 3's comparison of engines with their own variation; not a fit
    of several crossed factors). None with fewer than two runs."""
    if len(runs) < 2:
        return None
    items = len(runs[0]["passes"][0]["records"])
    if any(len(one["records"]) != items for run in runs for one in run["passes"]):
        return None
    repeated = [run for run in runs if len(run["passes"]) > 1]
    within, between, raw = [], [], []
    for i in range(items):
        means, variances = [], []
        for run in runs:
            verdicts = [float(one["records"][i]["correct"]) for one in run["passes"]]
            centre = sum(verdicts) / len(verdicts)
            means.append(centre)
            if len(verdicts) > 1:
                variances.append(
                    sum((v - centre) ** 2 for v in verdicts) / (len(verdicts) - 1)
                )
        pooled = sum(variances) / len(variances) if variances else 0.0
        overall = sum(means) / len(means)
        observed = sum((m - overall) ** 2 for m in means) / (len(means) - 1)
        noise = sum(pooled / len(run["passes"]) for run in runs) / len(runs)
        raw.append(observed)
        between.append(max(0.0, observed - noise))
        within.append(pooled)
    between_mean, within_mean = sum(between) / items, sum(within) / items
    total = between_mean + within_mean
    return {
        "variance_between_runs": between_mean,
        # Before subtracting the within-run part: what earlier versions
        # reported as the variance between runs.
        "variance_between_runs_uncorrected": sum(raw) / items,
        "variance_within_runs": within_mean,
        "share_between_runs": between_mean / total if total else None,
        "runs_with_repeats": len(repeated),
    }


def across(runs: list[dict]) -> dict[str, Any] | None:
    """How much the same questions vary across every run given, taking the
    first pass of each: the measures reference 2 computes across its runtime
    configurations. None with fewer than two runs."""
    if len(runs) < 2:
        return None
    firsts = [run["passes"][0]["records"] for run in runs]
    items = len(firsts[0])
    if any(len(f) != items for f in firsts):
        return None
    scores = [sum(r["correct"] for r in f) / items for f in firsts]
    length_spreads = [
        _spread([output_tokens(f[i]) for f in firsts]) for i in range(items)
    ]
    indices, parted, probability_spreads = [], 0, []
    detail = all(tokens(f[0]) is not None for f in firsts)
    if detail:
        for i in range(items):
            answers = [tokens(f[i]) for f in firsts]
            shortest = min(len(a) for a in answers)
            position = shortest
            for index in range(shortest):
                if len({_identity(a[index]) for a in answers}) > 1:
                    position = index
                    break
            longest = max(len(a) for a in answers)
            if position < longest:
                parted += 1
                indices.append(position)
            for index in range(position):
                spread = _spread([math.exp(a[index]["logprob"]) for a in answers])
                if spread is not None:
                    probability_spreads.append(spread)
    return {
        "runs": len(runs),
        # Std@Acc in reference 2: the spread of the score across runs.
        "score_spread": _spread(scores),
        "score_range": max(scores) - min(scores),
        # Avg_Std@Output_Length: each question's answer length, how much it
        # varies across runs, averaged.
        "output_tokens_spread": _mean(length_spreads),
        # Div_Percent and Div_Index: how many questions get answers that
        # are not identical in every run, and where they first part.
        "answers_parted": parted / items if detail else None,
        "parted_at_token": _mean(indices) if detail else None,
        # Avg_Std@top1_prob: before they part, how much the chosen token's
        # probability varies across runs.
        "top1_probability_spread": _mean(probability_spreads) if detail else None,
        # In at least one of the runs: grows with the number of runs.
        "verdicts_differ": sum(
            len({f[i]["correct"] for f in firsts}) > 1 for i in range(items)
        )
        / items,
        **(variance_components(runs) or {}),
        # The mean over pairs of runs: independent of how many are given.
        "verdicts_differ_pairwise": stats.pairwise_changed(
            [[r["correct"] for r in f] for f in firsts]
        ),
    }


def final_level(run: dict) -> tuple[str | None, str | None]:
    """The level a finished run keeps, and why it is lower than the one its
    checks reached. *Hermetic* needs the repeats to show identical answers:
    a run with no seed repeated, or whose answers changed between repeats,
    is *verified*. None for a run from before 0.4.0, which has no level."""
    started = run["manifest"].get("level")
    if started is None and "level" not in run["manifest"]:
        return None, None
    if started != "hermetic":
        return started, None
    if run["manifest"].get("resumed_anyway"):
        # Its answers come from more than one revision or setup.
        return (
            "verified",
            "continued on another hermeval revision, environment or setup "
            "(resumed_anyway)",
        )
    groups = _repeat_groups(run)
    if not groups:
        return (
            "verified",
            "no seed was repeated, so the answers were not seen to repeat",
        )
    for group in groups:
        texts = [[r["text"] for r in one["records"]] for one in group]
        if any(t != texts[0] for t in texts[1:]):
            return "verified", "answers changed between repeats"
    return "hermetic", None


def busy_seconds(records: list[dict]) -> float:
    """The time some request was in flight: the union of the answers'
    intervals (from `finished_at - seconds` to `finished_at`). A pause with
    nothing in flight, such as between a stop and a continuation, does not
    count."""
    spans = sorted((r["finished_at"] - r["seconds"], r["finished_at"]) for r in records)
    total, start, end = 0.0, None, None
    for begin, finish in spans:
        if end is None or begin > end:
            if end is not None:
                total += end - start
            start, end = begin, finish
        else:
            end = max(end, finish)
    if end is not None:
        total += end - start
    return total


def _wall(run: dict) -> float | None:
    """The time the run's requests took, from the first to the last, without
    the pauses where nothing was in flight (between a stop and a
    continuation); None for runs from before answers recorded when they
    arrived."""
    records = [r for one in run["passes"] for r in one["records"]]
    if not records or not all(
        r.get("finished_at") and r.get("seconds") for r in records
    ):
        return None
    return round(busy_seconds(records), 2)


def summarise(directory: str | Path) -> dict[str, Any]:
    """What a finished run amounted to: written beside its answers."""
    run = load(directory)
    measured = measure(run)
    seconds = [r.get("seconds") or 0 for one in run["passes"] for r in one["records"]]
    from hermeval.manifest import gpu_memory_used

    return {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "gpu_memory_used_mib": gpu_memory_used(),
        "answers": sum(len(one["records"]) for one in run["passes"]),
        # The sum of every answer's latency: with several requests in flight
        # it is more than the time the run took (wall_seconds).
        "seconds_total": round(sum(seconds), 2),
        "wall_seconds": _wall(run),
        **measured,
        # False when the run read other data than its pin (--allow-mismatch).
        "comparable": run["manifest"].get("comparable", True),
        "not_comparable_because": run["manifest"].get("not_comparable_because"),
    }
