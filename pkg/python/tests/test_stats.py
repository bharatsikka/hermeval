import pytest

from hermetic_eval import run, stats
from hermetic_eval.report import table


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

    report = table([first, second])
    rows = [line for line in report.splitlines() if line.startswith("| ")]
    first_row = next(row for row in rows if row.startswith(f"| {first.name} | 4"))
    second_row = next(row for row in rows if row.startswith(f"| {second.name} | 4"))
    assert "| 25.0 |" in first_row and "| 0.0% | 0.0% |" in first_row
    assert "| 100.0% |" in second_row
    assert f"Against {first.name}" in report
