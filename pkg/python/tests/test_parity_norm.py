# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""`hermeval parity` on acc_norm (found by the CPU parity run, 0.6.17):
the harness's acc_norm is set against hermeval's acc_norm verdict and pick,
not its plain acc ones."""

import json

import pytest

from hermeval import metrics, parity
from hermeval.spec import canonical_json, sha256_text

# Two choices: "a" (short, more likely in total) and "bbbbbbbbbb" (long,
# more likely per character). acc picks 0, acc_norm picks 1, the answer.
CHOICES = [
    {"text": "a", "logprob": -1.0},
    {"text": "bbbbbbbbbb", "logprob": -2.0},
]


def _setup(tmp_path, monkeypatch, *, with_norm=True, harness_norm=1.0):
    doc = {"question": "q", "choices": ["a", "bbbbbbbbbb"], "answer": 1}
    record = {
        "item_sha256": sha256_text(canonical_json(doc)),
        "choices": CHOICES,
        "correct": False,
        "predicted": 0,
        "expected": 1,
    }
    if with_norm:
        record.update(correct_norm=True, predicted_norm=1)
    monkeypatch.setattr(
        metrics,
        "load",
        lambda directory: {"name": "r", "passes": [{"records": [record]}]},
    )
    sample = {
        "doc": doc,
        "acc": 0.0,
        "acc_norm": harness_norm,
        "resps": [[["-1.0", "False"]], [["-2.0", "False"]]],
    }
    path = tmp_path / "samples.jsonl"
    path.write_text(json.dumps(sample) + "\n")
    return path


def test_acc_norm_is_compared_with_hermevals_acc_norm(tmp_path, monkeypatch):
    samples = _setup(tmp_path, monkeypatch)
    found = parity.compare(tmp_path, samples, "acc_norm")
    assert found["metric"] == "acc_norm"
    assert found["score_harness"] == found["score_hermeval"] == 1.0
    assert found["verdicts_agree"] == 1.0
    # The harness's acc_norm pick (per character) is choice 1, as hermeval's.
    assert found["picks_agree"] == 1.0 and found["picks_compared"] == 1


def test_acc_is_still_compared_with_hermevals_acc(tmp_path, monkeypatch):
    samples = _setup(tmp_path, monkeypatch)
    found = parity.compare(tmp_path, samples, "acc")
    assert found["score_harness"] == found["score_hermeval"] == 0.0
    assert found["verdicts_agree"] == 1.0 and found["picks_agree"] == 1.0


def test_acc_norm_disagreement_is_reported(tmp_path, monkeypatch):
    samples = _setup(tmp_path, monkeypatch, harness_norm=0.0)
    found = parity.compare(tmp_path, samples, "acc_norm")
    assert found["verdicts_agree"] == 0.0


def test_acc_norm_without_norm_verdicts_is_refused(tmp_path, monkeypatch):
    samples = _setup(tmp_path, monkeypatch, with_norm=False)
    with pytest.raises(ValueError, match="no acc_norm verdicts"):
        parity.compare(tmp_path, samples, "acc_norm")


def test_harness_pick_per_character():
    sample = {"resps": [[["-1.0", "False"]], [["-2.0", "False"]]]}
    assert parity._harness_pick(sample) == 0
    assert parity._harness_pick(sample, [1, 10]) == 1
    assert parity._harness_pick(sample, [1]) is None


def _sample_file(tmp_path, monkeypatch, choices, resps, norm, record_norm, **sample):
    doc = {"question": "q", "n": len(choices)}
    record = {
        "item_sha256": sha256_text(canonical_json(doc)),
        "choices": choices,
        "correct": False,
        "predicted": 0,
        **record_norm,
    }
    monkeypatch.setattr(
        metrics,
        "load",
        lambda directory: {"name": "r", "passes": [{"records": [record]}]},
    )
    path = tmp_path / "samples.jsonl"
    row = {"doc": doc, "acc_norm": norm, "resps": resps, **sample}
    path.write_text(json.dumps(row) + "\n")
    return path


def test_a_per_character_tie_takes_the_first_choice_as_the_harness_does(
    tmp_path, monkeypatch
):
    # -1/1 and -2/2: the same per character; numpy's argmax takes the first.
    samples = _sample_file(
        tmp_path,
        monkeypatch,
        [{"text": "a", "logprob": -1.0}, {"text": "bb", "logprob": -2.0}],
        [[["-1.0", "False"]], [["-2.0", "False"]]],
        1.0,
        {"correct_norm": True, "predicted_norm": 0},
    )
    found = parity.compare(tmp_path, samples, "acc_norm")
    assert found["picks_agree"] == 1.0 and found["verdicts_agree"] == 1.0


def test_a_list_wrapped_acc_norm_is_read(tmp_path, monkeypatch):
    samples = _sample_file(
        tmp_path,
        monkeypatch,
        CHOICES,
        [[["-1.0", "False"]], [["-2.0", "False"]]],
        [1.0],
        {"correct_norm": True, "predicted_norm": 1},
    )
    found = parity.compare(tmp_path, samples, "acc_norm")
    assert found["score_harness"] == 1.0 and found["verdicts_agree"] == 1.0


def test_a_choice_without_text_is_left_out_of_the_picks(tmp_path, monkeypatch):
    samples = _sample_file(
        tmp_path,
        monkeypatch,
        [{"logprob": -1.0}, {"logprob": -2.0}],
        [[["-1.0", "False"]], [["-2.0", "False"]]],
        1.0,
        {"correct_norm": True, "predicted_norm": 1},
    )
    found = parity.compare(tmp_path, samples, "acc_norm")
    assert found["picks_compared"] == 0 and found["picks_agree"] is None
    assert found["verdicts_agree"] == 1.0


def test_the_recorded_length_is_used_for_label_continuations(tmp_path, monkeypatch):
    # The continuation is the label ("A", "B"): acc_norm divides by its
    # length (1 each), not by the choice's text (1 and 10 characters).
    samples = _sample_file(
        tmp_path,
        monkeypatch,
        [
            {"text": "a", "logprob": -1.0, "characters": 1},
            {"text": "bbbbbbbbbb", "logprob": -2.0, "characters": 1},
        ],
        [[["-1.0", "False"]], [["-2.0", "False"]]],
        0.0,
        {"correct_norm": False, "predicted_norm": 0},
    )
    found = parity.compare(tmp_path, samples, "acc_norm")
    assert found["picks_agree"] == 1.0


def test_acc_norm_only_samples_without_norm_verdicts_say_what_to_do(
    tmp_path, monkeypatch
):
    samples = _sample_file(
        tmp_path,
        monkeypatch,
        CHOICES,
        [[["-1.0", "False"]], [["-2.0", "False"]]],
        1.0,
        {},
    )
    with pytest.raises(ValueError) as caught:
        parity.compare(tmp_path, samples)
    assert "score the run by answer probability" in str(caught.value)
    assert "--metric acc" not in str(caught.value)


def test_a_dataset_pinned_by_its_content_is_not_unpinned():
    from hermeval.spec import unpinned

    spec = {"model": {"sha256": "a" * 64}, "dataset": {"content_sha256": "b" * 64}}
    assert unpinned(spec) == []
    assert unpinned({"model": {"sha256": "a" * 64}, "dataset": {}}) == [
        "dataset.sha256"
    ]
