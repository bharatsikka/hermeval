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
    assert f"| {first.name} | 4 | 2 | accuracy | 25.0% |" in report


def test_clustered_interval_keeps_a_questions_passes_together():
    # Identical passes: the same mean as one pass.
    one = [True] * 70 + [False] * 30
    mean, low, high = stats.clustered_interval([one, one, one])
    assert mean == pytest.approx(0.7) and low < 0.7 < high
    # Passes that disagree on some questions: the mean is over every answer.
    other = [True] * 60 + [False] * 40
    mean, low, high = stats.clustered_interval([one, other])
    assert mean == pytest.approx(0.65) and low < 0.65 < high


def test_paired_mean_difference_over_every_pass():
    base = [[True] * 50 + [False] * 50] * 2
    other = [[True] * 60 + [False] * 40, [True] * 70 + [False] * 30]
    difference, low, high = stats.paired_mean_difference(base, other)
    assert difference == pytest.approx(0.15) and 0 < low < 0.15 < high
    with pytest.raises(ValueError):
        stats.paired_mean_difference(base, [[True] * 10])


def test_minimum_detectable_difference():
    # A fifth of 500 verdicts differ: about 5.7 points at 80% power.
    assert stats.minimum_detectable(0.206, 500) == pytest.approx(0.0569, abs=5e-4)
    # More questions, smaller detectable difference.
    assert stats.minimum_detectable(0.206, 2000) < stats.minimum_detectable(0.206, 500)
    assert stats.minimum_detectable(0.0, 500) is None


def test_pairwise_changed_does_not_grow_with_repeats():
    # Each pair differs on one of three items: the union grows, the pairs do not.
    three = [[1, 1, 1], [0, 1, 1], [1, 0, 1]]
    assert stats.changed_share(three) == pytest.approx(2 / 3)
    assert stats.pairwise_changed(three) == pytest.approx((1 / 3 + 1 / 3 + 2 / 3) / 3)
    assert stats.pairwise_changed([[1, 2]]) is None


def test_interval_of_mean():
    low, high = stats.interval_of_mean([1.0, 2.0, 3.0, 4.0, 5.0] * 20)
    assert low < 3.0 < high
    assert stats.interval_of_mean([1.0]) is None
    assert stats.interval_of_mean([1.0, float("nan")]) is None


def test_report_gives_equivalence_detectable_difference_and_within_run_noise(
    engine, write_spec, tmp_path
):
    engine.answer = lambda question, count: "5"
    first = run(write_spec("first", repeats=2), tmp_path / "results")
    again = run(
        write_spec("again", repeats=2, engine_version="2"), tmp_path / "results"
    )
    engine.answer = lambda question, count: str(count)
    noisy = run(
        write_spec("noisy", repeats=3, engine_version="3"), tmp_path / "results"
    )

    found = analyse([first, again, noisy], margin=0.02)
    same, other = found["comparisons"]
    # The same answers: equivalent within 2 points, nothing detectable.
    assert same["equivalent"] is True and same["interval_excludes_zero"] is False
    assert same["minimum_detectable_difference"] is None
    assert same["agreement"] == 1.0
    assert same["verdicts_changed_within_baseline"] == 0.0
    assert "exceeds_interval_width" not in same
    # A run that never repeats itself shows its own noise.
    assert other["verdicts_changed_within"] is not None
    assert found["p_adjustment"] == {
        "method": "Benjamini-Hochberg",
        "family": "each comparable run against the baseline, in this report",
        "comparisons": 2,
    }
    runs = {r["name"]: r for r in found["runs"]}
    assert runs[first.name]["repeats_compared"] == 2
    assert runs[noisy.name]["repeats_compared"] == 3
    assert runs[noisy.name]["answers_changed_pairwise"] == 1.0
    # Identical passes: pass@k says nothing and is left out of the table.
    assert runs[first.name]["pass_at_k_informative"] is False
    assert runs[first.name]["temperature"] == 0.0
    # Answers carry when they arrived, so throughput is known.
    assert runs[first.name]["throughput"] is not None

    text = table([first, again, noisy], margin=0.02)
    assert "Equivalent within the margin" in text and "±2 points" in text
    assert "Larger than the baseline interval's width" not in text
    assert "Benjamini-Hochberg over the 2 comparable comparisons" in text
    assert "Within-run verdict changes" in text
    assert "Verdicts changed, per pair" in text
    pass_k = text.split("Pass@k over the passes of each run:")
    assert len(pass_k) == 1 or first.name not in pass_k[1]


def test_reports_still_read_answers_without_arrival_times(engine, write_spec, tmp_path):
    import json

    engine.answer = lambda question, count: "5"
    directory = run(write_spec("old", repeats=2), tmp_path / "results")
    path = directory / "responses.jsonl"
    records = [json.loads(line) for line in path.read_text().splitlines()]
    for record in records:
        record.pop("finished_at")
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    found = analyse([directory])
    assert found["runs"][0]["throughput"] is None
    assert "Throughput (tokens/s)" in table([directory])


def test_wilson_matches_the_formula():
    low, high = stats.wilson(3, 10)
    assert round(low, 4) == 0.1078 and round(high, 4) == 0.6032


def test_paired_mean_test_uses_wilcoxon():
    same = stats.paired_mean_test([0.5, 0.2, 0.9], [0.5, 0.2, 0.9])
    assert same[0] == 0.0 and same[3] == 1.0
    better = stats.paired_mean_test([0.1] * 20, [0.1 + 0.02 * i for i in range(1, 21)])
    assert better[0] > 0 and better[1] > 0 and better[3] < 0.001


def test_statistic_interval_and_paired_test_for_a_non_mean():
    values = [0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0]

    def share(indices):
        return sum(values[i] for i in indices) / len(indices)

    value, low, high = stats.statistic_interval(share, len(values))
    assert value == 0.625 and low < value < high
    difference, low, high, p = stats.paired_statistic_test(share, share, len(values))
    assert difference == 0.0 and p == 1.0


def test_the_all_pass_test_is_the_single_pass_test_when_passes_agree():
    from hermeval import metrics

    def run(verdicts, passes):
        records = [
            {"item": i, "correct": v, "text": str(v)} for i, v in enumerate(verdicts)
        ]
        return {
            "name": "x",
            "manifest": {},
            "passes": [
                {"seed": 0, "repeat": r, "records": records} for r in range(passes)
            ],
        }

    base = [True] * 50 + [False] * 50
    other = [True] * 44 + [False] * 6 + [True] * 6 + [False] * 44
    one = metrics.compare(run(base, 1), run(other, 1))
    five = metrics.compare(run(base, 5), run(other, 5))
    assert five["p_value_mean"] == one["p_value"] == one["p_value_mean"]


def test_permutation_test():
    same = stats.paired_permutation_test([0.5, 0.5], [0.5, 0.5])
    assert same[3] == 1.0
    found = stats.paired_permutation_test([0.0] * 30, [0.5] * 30)
    assert found[0] == 0.5 and found[3] < 0.001
