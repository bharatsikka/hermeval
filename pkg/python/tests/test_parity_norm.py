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
