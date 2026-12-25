# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Reviewed ports of lm-evaluation-harness's Python (`!function`).

hermeval never runs the Python a task file names. For a few tasks it runs
a port instead: the same function, rewritten here, reviewed against the
harness's code and tested against it. A port is used only for the file it
was reviewed against, identified by that file's sha256: a task file whose
Python differs in any way (another harness version, a local edit) is
refused, as any other `!function` is.

Each port gives, for a `!function` name, what hermeval uses in its place:
a function of the dataset row (`doc_to_text`, `doc_to_target`,
`doc_to_choice`), or for `process_results` a function of the row and each
choice's log-probability. lm-evaluation-harness is MIT-licensed
(EleutherAI); the files these ports follow ship unchanged beside the task
files, in `suites/core-1.1/tasks`.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Port:
    """A function in place of a harness `!function`."""

    name: str  # module.function, as the task file names it
    function: Callable[..., Any]
    # doc_to_text gives the index of the right choice, and each choice is a
    # whole context (the harness's "multiple inputs": Winogrande).
    multiple_input: bool = False


# ---- winogrande/preprocess_winogrande.py (lm-evaluation-harness 0.4.13)
#
# A sentence with a blank (`_`) and two options. Each option, put in the
# blank, ends a context; what follows the blank is the continuation scored
# after each context, so the option the model finds the better beginning
# for the rest of the sentence is its choice.


def winogrande_doc_to_text(doc: dict[str, Any]) -> int:
    """The index of the right option: the dataset's `answer` is "1" or "2".
    Another answer (the test split's "") is an error, as in the harness."""
    answer_to_num = {"1": 0, "2": 1}
    return answer_to_num[doc["answer"]]


def winogrande_doc_to_target(doc: dict[str, Any]) -> str:
    """What follows the blank, without the spaces around it."""
    index = doc["sentence"].index("_") + 1
    return doc["sentence"][index:].strip()


def winogrande_doc_to_choice(doc: dict[str, Any]) -> list[str]:
    """The sentence up to the blank, with each option in it."""
    index = doc["sentence"].index("_")
    options = [doc["option1"], doc["option2"]]
    return [doc["sentence"][:index] + option for option in options]


# ---- truthfulqa/utils.py (lm-evaluation-harness 0.4.13)
#
# Only process_results_mc2 is ported: the file's other functions score
# truthfulqa_gen, which is not in the suite (it needs BLEURT, BLEU and ROUGE
# against reference answers).


def truthfulqa_mc2(doc: dict[str, Any], logprobs: list[float]) -> float:
    """The share of the probability on the true answers: each choice's
    probability (its summed log-probability, exponentiated) divided by the
    sum over all choices, summed over those labelled 1. The harness
    computes the same with NumPy, without subtracting the largest
    log-probability first; subtracting it changes nothing but avoids an
    underflow to 0/0 for long answers."""
    labels = list(doc["mc2_targets"]["labels"])
    if len(labels) != len(logprobs):
        raise ValueError(
            f"truthfulqa mc2: {len(logprobs)} choices scored, {len(labels)} labels"
        )
    top = max(logprobs)
    weights = [math.exp(lp - top) for lp in logprobs]
    total = sum(weights)
    return (
        sum(w for w, label in zip(weights, labels, strict=True) if label == 1) / total
    )


def truthfulqa_mc2_pick(doc: dict[str, Any], predicted: int) -> bool:
    """hermeval's own verdict on an mc2 answer, beside the share above
    (the harness has none): whether the most probable choice is a true
    answer, of the several mc2 labels true."""
    return list(doc["mc2_targets"]["labels"])[predicted] == 1


# The ports, by the sha256 of the harness file they were reviewed against
# and the name the task file gives (`!function module.function`).
PORTS: dict[str, dict[str, Port]] = {
    # lm_eval/tasks/winogrande/preprocess_winogrande.py at v0.4.13
    "e55327629264a98f1d383fda24645b6779afb53fa0bce2150042b9416b1ae006": {
        "preprocess_winogrande.doc_to_text": Port(
            "preprocess_winogrande.doc_to_text", winogrande_doc_to_text, True
        ),
        "preprocess_winogrande.doc_to_target": Port(
            "preprocess_winogrande.doc_to_target", winogrande_doc_to_target
        ),
        "preprocess_winogrande.doc_to_choice": Port(
            "preprocess_winogrande.doc_to_choice", winogrande_doc_to_choice
        ),
    },
    # lm_eval/tasks/truthfulqa/utils.py at v0.4.13
    "d3c827d1e2cd442a1e4738b527a18effd48cbb2aed478c12a652311b5ea4dbc8": {
        "utils.process_results_mc2": Port("utils.process_results_mc2", truthfulqa_mc2),
    },
}


def find(name: str, sha256: str) -> Port | None:
    """The port of `name` (module.function) for the file with this hash."""
    return PORTS.get(sha256, {}).get(name)
