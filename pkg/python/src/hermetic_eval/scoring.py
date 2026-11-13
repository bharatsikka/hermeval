"""Scoring: compare a model's answer with the reference answer."""

import re

_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _to_number(text: str) -> float | None:
    matches = _NUMBER.findall(text)
    if not matches:
        return None
    return float(matches[-1].replace(",", ""))


def reference_number(answer: str) -> float | None:
    """The reference value: in GSM8K it follows `####` at the end."""
    return _to_number(answer.rsplit("####", 1)[-1])


def last_number(response: str, answer: str) -> bool:
    """True when the last number in the response equals the reference."""
    predicted = _to_number(response)
    expected = reference_number(answer)
    if predicted is None or expected is None:
        return False
    return abs(predicted - expected) < 1e-6


METHODS = {"last_number": last_number}
