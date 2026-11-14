# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

import pytest

from hermeval import run, stats
from hermeval.report import analyse, table


def test_accuracy_interval_contains_the_mean_and_is_repeatable():
    correct = [True] * 70 + [False] * 30
    mean, low, high = stats.accuracy_interval(correct)
    assert mean == pytest.approx(0.7)
    assert 0.58 < low < 0.65 and 0.75 < high < 0.82
    assert stats.accuracy_interval(correct) == (mean, low, high)


def test_paired_difference():
    baseline = [True] * 50 + [False] * 50
    other = [True] * 50 + [True] * 20 + [False] * 30
    difference, low, high, p_value = stats.paired_difference(baseline, other)
    assert difference == pytest.approx(0.2)
    assert low > 0 and p_value < 0.001

    same = stats.paired_difference(baseline, baseline)
    assert same == (0.0, 0.0, 0.0, 1.0)


def test_changed_share():
    assert stats.changed_share([["a", "b"], ["a", "c"], ["a", "b"]]) == 0.5
    assert stats.changed_share([["a", "b"]]) == 0.0


def test_report_compares_two_runs(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    first = run(write_spec("first", repeats=2), tmp_path / "results")
    # A different engine version that answers differently on each call.
    engine.answer = lambda question, count: str(count)
    second = run(
        write_spec("second", repeats=2, engine_version="2"), tmp_path / "results"
    )
    assert first != second

    found = analyse([first, second])
    one, two = found["runs"]
    assert one["score"] == 0.25 and one["passes"] == 2
    # The first engine repeats itself; the second never does.
    assert one["answers_changed"] == 0.0 and one["verdicts_changed"] == 0.0
    assert two["answers_changed"] == 1.0
    assert found["comparisons"][0]["baseline"] == first.name

    report = table([first, second])
    assert f"Against {first.name}" in report
    assert f"| {first.name} | 4 | 2 | 25.0% |" in report
