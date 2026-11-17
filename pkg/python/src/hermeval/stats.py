# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Statistics for comparing runs: bootstrap intervals and paired tests."""

import math
from collections.abc import Sequence
from statistics import NormalDist

import numpy as np
from scipy.stats import binomtest


def accuracy_interval(
    correct: Sequence[bool], resamples: int = 10_000, level: float = 0.95, seed: int = 0
) -> tuple[float, float, float]:
    """Accuracy with a percentile bootstrap interval over items."""
    values = np.asarray(correct, dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(resamples, len(values)))
    means = values[indices].mean(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(means, [tail, 1 - tail])
    return float(values.mean()), float(low), float(high)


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
    test). None when no verdict differs, since the share is then unknown."""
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
