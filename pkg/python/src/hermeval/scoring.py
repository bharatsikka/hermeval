# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Scoring: compare a model's answer with the reference answer.

Two families. Generated answers are read and compared with the reference:
a number (`last_number`, `gsm8k`), text (`exact_match`, `regex`,
`token_f1`, `rouge_l`, `bleu`), or the letter of a choice
(`multiple_choice`). Multiple choice by probability (`choice_logprob`)
generates nothing: each choice is scored by how probable the model finds it
after the question, as lm-evaluation-harness scores MMLU, ARC or HellaSwag.
"""

import math
import re
import string
import unicodedata
from collections import Counter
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


# ---- Text answers: normalisation, extraction and the generic scorers

# What `[scoring] normalise` can list, applied in this order to both the
# answer and the reference before they are compared.
NORMALISE = ("strip", "case", "punctuation", "articles", "whitespace")
# SQuAD's normalisation (lower case, no punctuation, no articles, single
# spaces), the usual one for token F1.
SQUAD = ["case", "punctuation", "articles", "whitespace"]

_ARTICLES = re.compile(r"\b(a|an|the)\b", re.IGNORECASE)
_PUNCTUATION = str.maketrans("", "", string.punctuation)


def normalise(text: str, steps: list[str], ignore: list[str] | None = None) -> str:
    """`text` after removing what each pattern in `ignore` matches, then the
    steps listed, in the order of NORMALISE."""
    for pattern in ignore or []:
        text = re.sub(pattern, "", text)
    if "strip" in steps:
        text = text.strip()
    if "case" in steps:
        text = text.lower()
    if "punctuation" in steps:
        text = text.translate(_PUNCTUATION)
    if "articles" in steps:
        text = _ARTICLES.sub(" ", text)
    if "whitespace" in steps:
        text = " ".join(text.split())
    return text


def extract(response: str, pattern: str, match: str = "last") -> str | None:
    """What `pattern` finds in the response: its first group that matched
    (the whole match when it has no groups), from the first or last match.
    None when it finds nothing."""
    found = list(re.finditer(pattern, response))
    if not found:
        return None
    hit = found[0] if match == "first" else found[-1]
    if hit.re.groups:
        groups = [g for g in hit.groups() if g]
        return groups[0] if groups else hit.group(0)
    return hit.group(0)


def _references(answer: Any) -> list[str]:
    """A reference answer, or several acceptable ones (a list)."""
    if isinstance(answer, list):
        return [str(a) for a in answer]
    return [str(answer)]


def _tokens(text: str) -> list[str]:
    return text.split()


def token_f1(predicted: str, reference: str) -> float:
    """SQuAD's token F1: the overlap of the two texts' words, as the harmonic
    mean of precision and recall. Two empty texts score 1."""
    a, b = _tokens(predicted), _tokens(reference)
    if not a or not b:
        return float(a == b)
    common = sum((Counter(a) & Counter(b)).values())
    if common == 0:
        return 0.0
    precision, recall = common / len(a), common / len(b)
    return 2 * precision * recall / (precision + recall)


# Scripts written without spaces between words: each character is a token,
# as ROUGE and BLEU tokenizers for Chinese, Japanese and Thai usually do.
_UNSPACED = (
    "\u0e00-\u0e7f"  # Thai
    "\u0e80-\u0eff"  # Lao
    "\u1000-\u109f"  # Myanmar
    "\u1780-\u17ff"  # Khmer
    "\u3040-\u30ff"  # Hiragana, Katakana
    "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"  # CJK ideographs
    "\uac00-\ud7af"  # Hangul syllables
)
_UNSPACED_CHAR = re.compile(rf"[{_UNSPACED}]")


def _split(text: str, punctuation: bool) -> list[str]:
    """Runs of letters, digits and combining marks (the vowel signs of
    Devanagari and other Indic scripts are marks, not letters), each
    character of a script written without spaces on its own, and, when
    `punctuation`, each other non-space character on its own."""
    found: list[str] = []
    word = ""
    for ch in text:
        if _UNSPACED_CHAR.match(ch):
            if word:
                found.append(word)
                word = ""
            # A combining mark (a Thai vowel above, a tone mark) belongs to
            # the character before it.
            if (
                unicodedata.category(ch).startswith("M")
                and found
                and _UNSPACED_CHAR.match(found[-1][-1])
            ):
                found[-1] += ch
            else:
                found.append(ch)
        elif ch.isalnum() or (word and unicodedata.category(ch).startswith("M")):
            word += ch
        elif punctuation and ch == "_":
            word += ch
        else:
            if word:
                found.append(word)
                word = ""
            if punctuation and not ch.isspace():
                found.append(ch)
    if word:
        found.append(word)
    return found


def words(text: str) -> list[str]:
    """Words for ROUGE-L: runs of letters and digits in lower case, in any
    script, and each character on its own in scripts written without spaces
    (Chinese, Japanese, Thai, Korean syllables). For English text these are
    the words Google's rouge-score package uses (without its optional
    stemming); unlike it, letters outside a-z are kept rather than dropped."""
    return _split(text.lower(), punctuation=False)


def rouge_l(predicted: str, reference: str) -> float:
    """ROUGE-L F-measure: the longest common subsequence of words, as the
    harmonic mean of its share of each text. A text with no words scores 0,
    as in rouge-score."""
    a, b = words(predicted), words(reference)
    if not a or not b:
        return 0.0
    previous = [0] * (len(b) + 1)
    for x in a:
        current = [0]
        for j, y in enumerate(b):
            current.append(
                previous[j] + 1 if x == y else max(previous[j + 1], current[j])
            )
        previous = current
    lcs = previous[-1]
    if lcs == 0:
        return 0.0
    precision, recall = lcs / len(a), lcs / len(b)
    return 2 * precision * recall / (precision + recall)


def bleu_counts(
    predicted: str, references: list[str], order: int = 4
) -> dict[str, Any]:
    """What BLEU is computed from, for one answer: the clipped n-gram
    matches and the n-gram totals for n = 1 to `order`, the answer's length
    and the closest reference length. Summed over answers, these give
    corpus BLEU (`corpus_bleu`), as sacrebleu and lm-evaluation-harness
    report it."""
    hypothesis = _split(predicted, punctuation=True)
    refs = [_split(r, punctuation=True) for r in references] or [[]]
    matches, totals = [], []
    for n in range(1, order + 1):
        grams = Counter(
            tuple(hypothesis[i : i + n]) for i in range(len(hypothesis) - n + 1)
        )
        most: Counter = Counter()
        for ref in refs:
            most |= Counter(tuple(ref[i : i + n]) for i in range(len(ref) - n + 1))
        matches.append(sum(min(count, most[gram]) for gram, count in grams.items()))
        totals.append(sum(grams.values()))
    length = len(hypothesis)
    closest = min((abs(len(r) - length), len(r)) for r in refs)[1]
    return {
        "matches": matches,
        "totals": totals,
        "length": length,
        "reference_length": closest,
    }


def _bleu_from(matches, totals, length, reference_length, smooth_exp: bool) -> float:
    if length == 0:
        return 0.0
    logs = []
    smooth = 1.0
    for matched, total in zip(matches, totals, strict=True):
        if total == 0 or matched == 0:
            if not smooth_exp:
                return 0.0
            # sacrebleu's "exp" smoothing, its default for sentence BLEU.
            smooth *= 2
            logs.append(math.log(1 / (smooth * max(total, 1))))
        else:
            logs.append(math.log(matched / total))
    penalty = (
        1.0 if length > reference_length else math.exp(1 - reference_length / length)
    )
    return penalty * math.exp(sum(logs) / len(logs))


def bleu(predicted: str, references: list[str], order: int = 4) -> float:
    """Sentence BLEU between 0 and 1: the geometric mean of the clipped
    n-gram precisions for n = 1 to 4, times the brevity penalty, with
    sacrebleu's "exp" smoothing for an n with no match (its default for
    sentence BLEU). Words and punctuation marks are separate tokens."""
    c = bleu_counts(predicted, references, order)
    return _bleu_from(
        c["matches"], c["totals"], c["length"], c["reference_length"], True
    )


def corpus_bleu(counts: list[dict[str, Any]]) -> float | None:
    """Corpus BLEU between 0 and 1 over many answers: their n-gram counts
    and lengths summed before the precisions and brevity penalty are taken,
    without smoothing (sacrebleu's corpus default). None for no answers."""
    if not counts:
        return None
    order = len(counts[0]["matches"])
    return _bleu_from(
        [sum(c["matches"][n] for c in counts) for n in range(order)],
        [sum(c["totals"][n] for c in counts) for n in range(order)],
        sum(c["length"] for c in counts),
        sum(c["reference_length"] for c in counts),
        False,
    )


def judge_text(
    response: str,
    answer: Any,
    method: str,
    steps: list[str],
    ignore: list[str] | None = None,
    pattern: str | None = None,
    match: str = "last",
    threshold: float = 1.0,
    response_steps: list[str] | None = None,
) -> dict[str, Any]:
    """Exact match, regex, token F1, ROUGE-L or BLEU on a text answer.

    The answer is what `pattern` extracts when one is given (None, scored
    wrong, when it finds nothing), else the whole response. Both it and the
    reference are normalised. Exact match and regex give a verdict; the
    others give `graded`, a number from 0 to 1 (the best over several
    references), and the verdict is `graded >= threshold`.
    """
    references = _references(answer)
    predicted = extract(response, pattern, match) if pattern else response
    expected = [normalise(r, steps, ignore) for r in references]
    found: dict[str, Any] = {
        "expected": expected[0] if len(expected) == 1 else expected
    }
    if predicted is None:
        graded = None if method in ("exact_match", "regex") else 0.0
        return {
            **found,
            "correct": False,
            "predicted": None,
            **({"graded": graded} if graded is not None else {}),
            **({"bleu_counts": bleu_counts("", expected)} if method == "bleu" else {}),
        }
    for step in response_steps or []:
        predicted = getattr(predicted, step)()
    predicted = normalise(predicted, steps, ignore)
    found["predicted"] = predicted
    if method in ("exact_match", "regex"):
        return {**found, "correct": predicted in expected}
    if method == "token_f1":
        graded = max(token_f1(predicted, e) for e in expected)
    elif method == "rouge_l":
        graded = max(rouge_l(predicted, e) for e in expected)
    else:
        graded = bleu(predicted, expected)
        found["bleu_counts"] = bleu_counts(predicted, expected)
    return {**found, "correct": graded >= threshold, "graded": round(graded, 6)}


# ---- Multiple choice, by the letter the model writes

LETTERS = tuple(string.ascii_uppercase)


def format_choices(choices: list[str], labels: list[str]) -> str:
    """The choices as they are put into the prompt: `A. text` per line."""
    return "\n".join(
        f"{label}. {text}" for label, text in zip(labels, choices, strict=False)
    )


def reference_index(answer: Any, choices: list[str], labels: list[str]) -> int | None:
    """Which choice the reference names: a whole number counts from 0, a
    label (`B`) names its choice, and otherwise the text of a choice."""
    if isinstance(answer, bool):
        return None
    if isinstance(answer, int):
        return answer if 0 <= answer < len(choices) else None
    text = str(answer).strip()
    if text in labels[: len(choices)]:
        return labels.index(text)
    if text in choices:
        return choices.index(text)
    if text.isdigit() and int(text) < len(choices):
        return int(text)
    return None


def _named_choices(response: str, choices: list[str]) -> list[int]:
    """The choices whose text the response names: as a whole word or number
    ("16" is not in "160" or "3.16", "he" not in "they"), case-folded. When
    several are named, one contained in another named choice's text gives
    way to it ("16" to "160"). Two separate choices named ("Paris or Rome")
    are left ambiguous."""
    text = response.casefold()
    found = []
    for index, choice in enumerate(choices):
        wanted = choice.strip().casefold()
        if not wanted:
            continue
        pattern = rf"(?<!\w)(?<!\d\.){re.escape(wanted)}(?!\w)(?!\.\d)"
        hit = re.search(pattern, text)
        if hit:
            found.append((index, wanted))
    if len(found) > 1:
        found = [
            f for f in found if not any(f[1] != g[1] and f[1] in g[1] for g in found)
        ]
    return [f[0] for f in found]


def _word_not_label(label: str, after: str) -> bool:
    """True when a label that is also an English word is used as the word:
    "I" followed by a lower-case word ("I believe"), and "A" as an article
    ("A good choice"). A label followed by a verb names the label ("A is
    correct", "I seems right"), and one followed by a conjunction still names
    a label ("A or B")."""
    if label not in ("I", "A"):
        return False
    following = re.match(r"\s+([a-z]+)", after)
    if following is None:
        return False
    word = following.group(1)
    if word in _CONJUNCTIONS or word in _VERBS:
        return False
    return True


_CONJUNCTIONS = {"or", "and", "nor", "vs", "versus", "then"}
# Words after a label that make it the subject: the label is named.
_VERBS = {
    "is", "was", "seems", "seem", "looks", "appears", "would", "should",
    "must", "could", "might", "can", "will", "has", "fits", "matches",
    "answers", "remains", "gives", "holds",
}  # fmt: skip


def chosen_letter(response: str, labels: list[str], choices: list[str]) -> str | None:
    """The label the response picks, or None when it does not pick one.

    In order: the last "answer is X" or "Answer: X"; a response that is only
    a label (`B`, `(B)`, `B.`); a first line that starts with one (`B. ...`,
    `B) ...`); the last label in parentheses or bold; then the one label
    standing alone as a word, if exactly one label does ("I" and "A" followed
    by a lower-case word are read as words, not labels); then the one choice
    whose text the response names as a whole word or number, the most
    specific if several are (`_named_choices`); and last, an "A"
    read as the article, when nothing else was found.
    """
    labels = labels[: len(choices)]
    alternatives = "|".join(
        re.escape(label) for label in sorted(labels, key=len, reverse=True)
    )
    one = rf"(?:\(|\[|\*\*)?({alternatives})(?:\)|\]|\*\*)?"
    stated = re.findall(
        rf"(?:answer|option|choice)(?:\s+is)?\s*[:：]?\s*(?:option\s+)?{one}(?![\w])",
        response,
        re.IGNORECASE,
    )
    stated = [s for s in stated if s in labels]
    if stated:
        return stated[-1]
    bare = response.strip().strip(".:*").strip()
    if re.fullmatch(one, bare) and (hit := re.fullmatch(one, bare).group(1)) in labels:
        return hit
    first = response.strip().splitlines()[0] if response.strip() else ""
    if (hit := re.match(rf"\s*{one}\s*[.):]", first)) and hit.group(1) in labels:
        return hit.group(1)
    marked = re.findall(rf"(?:\(({alternatives})\)|\*\*({alternatives})\*\*)", response)
    marked = [a or b for a, b in marked]
    if marked:
        return marked[-1]
    hits = list(re.finditer(rf"(?<![\w'])({alternatives})(?![\w'])", response))
    alone = {
        hit.group(1)
        for hit in hits
        if not _word_not_label(hit.group(1), response[hit.end() :])
    }
    if len(alone) == 1:
        return alone.pop()
    named = _named_choices(response, choices)
    if len(named) == 1:
        return labels[named[0]]
    # Last, and only when no choice is named in words either: an "A" read as
    # the article is the label after all ("A best describes it."). It comes
    # after the choice's text, so that "A tricky question. The capital is
    # Rome." is Rome's label, not A. "I" is never read so, since "I think
    # so" is far more often the pronoun than the tenth label.
    if not alone and not named and "A" in labels:
        if any(hit.group(1) == "A" for hit in hits):
            return "A"
    return None


def judge_letter(
    response: str, answer: Any, choices: list[str], labels: list[str]
) -> dict[str, Any]:
    """Multiple choice where the model writes a letter."""
    index = reference_index(answer, choices, labels)
    expected = labels[index] if index is not None else None
    predicted = chosen_letter(response, labels, choices)
    return {
        "correct": predicted is not None and predicted == expected,
        "predicted": predicted,
        "expected": expected,
    }


# ---- Multiple choice, by the probability of each choice


def judge_choices(scored: list[dict[str, Any]], answer: int | None) -> dict[str, Any]:
    """Multiple choice by log-probability, as lm-evaluation-harness scores
    it: the choice whose continuation has the highest summed
    log-probability (acc), and the highest per character of the choice
    (acc_norm). `scored` has each choice's `logprob` and `characters`."""
    totals = [s["logprob"] for s in scored]
    per_character = [s["logprob"] / max(s["characters"], 1) for s in scored]
    best = max(range(len(totals)), key=totals.__getitem__)
    best_norm = max(range(len(per_character)), key=per_character.__getitem__)
    return {
        "correct": best == answer,
        "correct_norm": best_norm == answer,
        "predicted": best,
        "predicted_norm": best_norm,
        "expected": answer,
    }


# Every method `[scoring] method` takes, with what it needs.
ALL_METHODS = (
    "last_number",
    "gsm8k",
    "exact_match",
    "regex",
    "token_f1",
    "rouge_l",
    "bleu",
    "multiple_choice",
    "choice_logprob",
)
TEXT_METHODS = ("exact_match", "regex", "token_f1", "rouge_l", "bleu")
GRADED_METHODS = ("token_f1", "rouge_l", "bleu")
CHOICE_METHODS = ("multiple_choice", "choice_logprob")

# What the headline score, its interval and the paired tests are computed
# on: `accuracy` the share right; `acc_norm` the share right by probability
# per character (choice_logprob); `mean` the mean of each answer's number
# from 0 to 1 (token F1, ROUGE-L); `corpus_bleu` BLEU over all answers at
# once (bleu). `share_at_threshold` keeps the share with a number at or
# above `[scoring] threshold` for the graded methods.
METRICS = ("accuracy", "acc_norm", "mean", "corpus_bleu")
METRIC_APPLIES = {
    "accuracy": ALL_METHODS,
    "acc_norm": ("choice_logprob",),
    # choice_logprob: a task whose answers carry a number (TruthfulQA mc2's
    # share of the probability on the true answers).
    "mean": (*GRADED_METHODS, "choice_logprob"),
    "corpus_bleu": ("bleu",),
}


def default_metric(method: str) -> str:
    """The metric reported for a method when the spec names none: what
    lm-evaluation-harness and the papers report for it."""
    if method == "bleu":
        return "corpus_bleu"
    if method in GRADED_METHODS:
        return "mean"
    return "accuracy"
