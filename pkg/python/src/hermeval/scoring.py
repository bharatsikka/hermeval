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


# Each method takes the response and the reference answer and returns
# {"correct", "predicted", "expected"}.
METHODS = {"last_number": judge_last_number}
