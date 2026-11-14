# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Scoring: compare a model's answer with the reference answer."""

import re
from typing import Any

_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _to_number(text: str) -> float | None:
    matches = _NUMBER.findall(text)
    if not matches:
        return None
    return float(matches[-1].replace(",", ""))


def reference_number(answer: str) -> float | None:
    """The reference value: in GSM8K it follows `####` at the end."""
    return _to_number(answer.rsplit("####", 1)[-1])


def judge_last_number(response: str, answer: str) -> dict[str, Any]:
    """The verdict with what it rests on: the number read from the response
    (None when it has none) and the reference number."""
    predicted = _to_number(response)
    expected = reference_number(answer)
    correct = (
        predicted is not None
        and expected is not None
        and abs(predicted - expected) < 1e-6
    )
    return {"correct": correct, "predicted": predicted, "expected": expected}


def last_number(response: str, answer: str) -> bool:
    """True when the last number in the response equals the reference."""
    return judge_last_number(response, answer)["correct"]


_HASHES = re.compile(r"####\s*(-?[\d,]*\.?\d+)")
_BOXED = re.compile(r"\\boxed\{\s*(-?[\d,]*\.?\d+)\s*\}")
_STATED = re.compile(r"The(?: final)? answer is:?\s*\$?(-?[\d,]*\.?\d+)", re.IGNORECASE)


def judge_gsm8k(response: str, answer: str) -> dict[str, Any]:
    """GSM8K as the first study reads answers (reference 1's code): a number
    after `####`, then one in `\\boxed{}`, then after "The answer is", and
    only then the last number in the response."""
    expected = reference_number(answer)
    predicted = None
    for pattern in (_HASHES, _BOXED, _STATED):
        found = pattern.findall(response)
        if found:
            predicted = float(found[-1].replace(",", ""))
            break
    if predicted is None:
        predicted = _to_number(response)
    correct = (
        predicted is not None
        and expected is not None
        and abs(predicted - expected) < 1e-6
    )
    return {"correct": correct, "predicted": predicted, "expected": expected}


# Each method takes the response and the reference answer and returns
# {"correct", "predicted", "expected"}.
METHODS = {"last_number": judge_last_number, "gsm8k": judge_gsm8k}
