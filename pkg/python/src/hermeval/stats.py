# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Statistics for comparing runs: intervals and paired tests.

A score that is a share of answers right gets a Wilson interval and
McNemar's exact test; a score that is a mean of numbers from 0 to 1 (token
F1, ROUGE-L) a bootstrap interval and Wilcoxon's signed-rank test, as
reference 3 uses for continuous metrics; corpus BLEU, which is not a mean
over answers, a bootstrap over questions for both."""

import math
from collections.abc import Sequence
from statistics import NormalDist

import numpy as np
from scipy.stats import binomtest, wilcoxon


def wilson(right: float, items: int, level: float = 0.95) -> tuple[float, float]:
    """Wilson's score interval for a share right of `right` out of
    `items`. Unlike a bootstrap it does not collapse to a point at 0% or
    100%, and it covers well with few questions."""
    if not items:
        return 0.0, 1.0
    z = NormalDist().inv_cdf(1 - (1 - level) / 2)
    share = right / items
    centre = (share + z * z / (2 * items)) / (1 + z * z / items)
    half = (
        z
        * math.sqrt(share * (1 - share) / items + z * z / (4 * items * items))
        / (1 + z * z / items)
    )
    low = 0.0 if right == 0 else max(0.0, centre - half)
    high = 1.0 if right == items else min(1.0, centre + half)
    return low, high


def accuracy_interval(
    correct: Sequence[bool], resamples: int = 10_000, level: float = 0.95, seed: int = 0
) -> tuple[float, float, float]:
    """Accuracy with Wilson's interval (the arguments `resamples` and
    `seed` are kept for callers; a share right needs no resampling)."""
    values = [bool(v) for v in correct]
    low, high = wilson(sum(values), len(values), level)
    return sum(values) / len(values), low, high


def mean_interval(
    values: Sequence[float], resamples: int = 10_000, level: float = 0.95, seed: int = 0
) -> tuple[float, float, float]:
    """The mean of numbers from 0 to 1 with a percentile bootstrap interval
    over items."""
    data = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(data), size=(resamples, len(data)))
    means = data[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    return float(data.mean()), float(low), float(high)


def paired_mean_test(
    baseline: Sequence[float],
    other: Sequence[float],
    resamples: int = 10_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float, float]:
    """The mean of `other` minus that of `baseline` on the same items, with
    a paired bootstrap interval and the p-value of Wilcoxon's signed-rank
    test (zero differences dropped; 1.0 when every difference is zero)."""
    a = np.asarray(baseline, dtype=float)
    b = np.asarray(other, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired runs must have the same items")
    differences = b - a
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(a), size=(resamples, len(a)))
    means = differences[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    if np.count_nonzero(differences):
        p_value = float(wilcoxon(differences, zero_method="wilcox").pvalue)
    else:
        p_value = 1.0
    return float(differences.mean()), float(low), float(high), p_value


def paired_permutation_test(
    baseline: Sequence[float],
    other: Sequence[float],
    resamples: int = 10_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float, float]:
    """The mean of `other` minus that of `baseline` on the same items, with
    a paired bootstrap interval and the p-value of a sign-flip permutation
    test: under no difference, each item's difference is as likely to have
    either sign. For per-question means over several passes, where neither
    McNemar's test (verdicts) nor a normal approximation fits well."""
    a = np.asarray(baseline, dtype=float)
    b = np.asarray(other, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired runs must have the same items")
    differences = b - a
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(a), size=(resamples, len(a)))
    means = differences[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    if not np.count_nonzero(differences):
        return 0.0, float(low), float(high), 1.0
    observed = abs(differences.mean())
    signs = rng.choice([-1.0, 1.0], size=(resamples, len(a)))
    flipped = np.abs((signs * differences).mean(axis=1))
    p_value = (1 + int(np.sum(flipped >= observed - 1e-12))) / (resamples + 1)
    return float(differences.mean()), float(low), float(high), float(p_value)


def statistic_interval(
    statistic,
    count: int,
    resamples: int = 2_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float]:
    """A statistic of the items that is not a mean over them (corpus BLEU),
    with a percentile bootstrap interval: `statistic` takes a list of item
    indices."""
    value = statistic(list(range(count)))
    rng = np.random.default_rng(seed)
    found = [
        statistic(list(rng.integers(0, count, size=count))) for _ in range(resamples)
    ]
    tail = (1 - level) / 2
    low, high = np.quantile(found, [tail, 1 - tail])
    return float(value), float(low), float(high)


def paired_statistic_test(
    statistic_a,
    statistic_b,
    count: int,
    resamples: int = 2_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float, float]:
    """`statistic_b` minus `statistic_a` over the same items, with a paired
    bootstrap interval and a two-sided bootstrap p-value (twice the share of
    resampled differences on the other side of zero, at most 1)."""
    difference = statistic_b(list(range(count))) - statistic_a(list(range(count)))
    rng = np.random.default_rng(seed)
    found = []
    for _ in range(resamples):
        sample = list(rng.integers(0, count, size=count))
        found.append(statistic_b(sample) - statistic_a(sample))
    tail = (1 - level) / 2
    low, high = np.quantile(found, [tail, 1 - tail])
    found_array = np.asarray(found)
    if difference == 0 and not np.count_nonzero(found_array):
        p_value = 1.0
    else:
        below = float(np.mean(found_array <= 0))
        above = float(np.mean(found_array >= 0))
        p_value = min(1.0, 2 * min(below, above))
    return float(difference), float(low), float(high), p_value


def paired_difference(
    baseline: Sequence[bool],
    other: Sequence[bool],
    resamples: int = 10_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float, float]:
    """Accuracy of `other` minus `baseline` on the same items.

    Returns the difference, its paired bootstrap interval, and the p-value of
    the exact McNemar test (do the two runs disagree in one direction more
    often than chance?).
    """
    a = np.asarray(baseline, dtype=float)
    b = np.asarray(other, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired runs must have the same items")
    differences = b - a
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(a), size=(resamples, len(a)))
    means = differences[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    gained = int(((a == 0) & (b == 1)).sum())
    lost = int(((a == 1) & (b == 0)).sum())
    p_value = binomtest(gained, gained + lost, 0.5).pvalue if gained + lost else 1.0
    return float(differences.mean()), float(low), float(high), float(p_value)


def changed_share(repeats: Sequence[Sequence[object]]) -> float:
    """Share of items whose value is not the same in every repeat. It grows
    with the number of repeats: 1 minus it is TARr@N or TARa@N in Atil et
    al., with N the number of repeats."""
    if len(repeats) < 2:
        return 0.0
    items = list(zip(*repeats, strict=True))
    return sum(len(set(values)) > 1 for values in items) / len(items)


def clustered_interval(
    passes: Sequence[Sequence[bool]],
    resamples: int = 10_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float]:
    """The score over every pass, with a bootstrap interval that resamples
    questions and keeps each question's passes together.

    `passes` holds one list of verdicts per pass, over the same items. Each
    question's share right over the passes is its value; resampling
    questions (not answers) keeps the variation between repeats of one
    question inside the interval, as a clustered standard error does.
    """
    values = np.asarray(passes, dtype=float).mean(axis=0)
    if np.all((values == 0.0) | (values == 1.0)):
        # Every question right in every pass, or wrong: a bootstrap collapses
        # to a point, so take Wilson's interval over the questions.
        low, high = wilson(float(values.sum()), len(values), level)
        return float(values.mean()), low, high
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(resamples, len(values)))
    means = values[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    return float(values.mean()), float(low), float(high)


def paired_mean_difference(
    baseline: Sequence[Sequence[bool]],
    other: Sequence[Sequence[bool]],
    resamples: int = 10_000,
    level: float = 0.95,
    seed: int = 0,
) -> tuple[float, float, float]:
    """The score over every pass of `other` minus that of `baseline`, on the
    same questions, with a bootstrap interval that resamples questions."""
    a = np.asarray(baseline, dtype=float).mean(axis=0)
    b = np.asarray(other, dtype=float).mean(axis=0)
    if a.shape != b.shape:
        raise ValueError("paired runs must have the same items")
    differences = b - a
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(a), size=(resamples, len(a)))
    means = differences[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    return float(differences.mean()), float(low), float(high)


def minimum_detectable(
    discordant: float, items: int, alpha: float = 0.05, power: float = 0.8
) -> float | None:
    """The smallest difference in score a paired test on `items` questions
    would detect with the given power, when a share `discordant` of the
    questions get different verdicts (normal approximation to McNemar's
    test). None when no verdict differs, since the share is then unknown.
    It is computed from the discordance observed in the runs compared, so it
    describes this comparison after the fact ("for this discordance"); it
    is not a power calculation made before the runs."""
    if not discordant or not items:
        return None
    z = NormalDist().inv_cdf
    return (z(1 - alpha / 2) + z(power)) * math.sqrt(discordant / items)


def interval_of_mean(
    values: Sequence[float], resamples: int = 10_000, level: float = 0.95, seed: int = 0
) -> tuple[float, float] | None:
    """A percentile bootstrap interval for the mean of `values`; None with
    fewer than two values."""
    data = np.asarray([v for v in values if v is not None], dtype=float)
    data = data[~np.isnan(data)]
    if len(data) < 2:
        return None
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(data), size=(resamples, len(data)))
    means = data[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    return float(low), float(high)


def pairwise_changed(repeats: Sequence[Sequence[object]]) -> float | None:
    """The mean, over every pair of repeats, of the share of items whose
    value differs between the two: unlike `changed_share`, it does not grow
    with the number of repeats. None with fewer than two repeats."""
    if len(repeats) < 2:
        return None
    shares = []
    for i in range(len(repeats)):
        for j in range(i + 1, len(repeats)):
            pairs = list(zip(repeats[i], repeats[j], strict=True))
            shares.append(sum(x != y for x, y in pairs) / len(pairs))
    return sum(shares) / len(shares)
