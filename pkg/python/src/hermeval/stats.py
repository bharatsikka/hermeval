# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Statistics for comparing runs: bootstrap intervals and paired tests."""

from collections.abc import Sequence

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
    """Share of items whose value is not the same in every repeat."""
    if len(repeats) < 2:
        return 0.0
    items = list(zip(*repeats, strict=True))
    return sum(len(set(values)) > 1 for values in items) / len(items)
