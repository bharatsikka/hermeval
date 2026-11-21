# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The scorers, one by one, and how the spec declares them."""

import math

import pytest

from hermeval import scoring
from hermeval.spec import problems


def test_the_numeric_scorers_are_unchanged():
    # What runs stored before tasks existed were scored with.
    assert scoring.METHODS["last_number"]("so 5, then 18", "#### 18") == {
        "correct": True,
        "predicted": 18.0,
        "expected": 18.0,
    }
    found = scoring.METHODS["gsm8k"]("#### 7 but the last is 9", "x #### 7")
    assert found == {"correct": True, "predicted": 7.0, "expected": 7.0}
    assert scoring.METHODS["last_number"]("none", "#### 1")["predicted"] is None


def test_normalise_applies_the_listed_steps_in_order():
    text = "  The Answer, is: AN apple!  "
    assert scoring.normalise(text, []) == text
    assert scoring.normalise(text, ["strip"]) == "The Answer, is: AN apple!"
    assert scoring.normalise(text, scoring.SQUAD) == "answer is apple"
    assert scoring.normalise("1,000$", ["strip"], [",", r"\$"]) == "1000"


def test_extract_takes_the_first_group_of_the_first_or_last_match():
    assert scoring.extract("A: 1. A: 2.", r"A: (\d)") == "2"
    assert scoring.extract("A: 1. A: 2.", r"A: (\d)", "first") == "1"
    assert scoring.extract("x 12 y", r"\d+") == "12"
    assert scoring.extract("(-3)", r"(-?[$0-9.,]{2,})|(-?[0-9]+)") == "-3"
    assert scoring.extract("nothing", r"\d") is None


def test_exact_match_and_regex():
    judge = scoring.judge_text
    assert judge(" Paris ", "Paris", "exact_match", ["strip"])["correct"]
    assert not judge("paris", "Paris", "exact_match", ["strip"])["correct"]
    assert judge("paris", "Paris", "exact_match", ["strip", "case"])["correct"]
    # Several acceptable references: any one will do.
    assert judge("NYC", ["New York", "NYC"], "exact_match", ["strip"])["correct"]
    found = judge(
        "I think. Answer: Rome", "rome", "regex", ["case"], pattern=r"Answer: (\w+)"
    )
    assert found == {"expected": "rome", "predicted": "rome", "correct": True}
    missing = judge("no idea", "rome", "regex", [], pattern=r"Answer: (\w+)")
    assert missing["predicted"] is None and not missing["correct"]
    assert "graded" not in missing


def test_token_f1_is_squads():
    assert scoring.token_f1("the cat sat", "the cat sat") == 1.0
    assert scoring.token_f1("cat", "dog") == 0.0
    # 2 of 3 predicted words, 2 of 4 reference words.
    assert scoring.token_f1("a b c", "a b d e") == pytest.approx(
        2 * (2 / 3) * 0.5 / (2 / 3 + 0.5)
    )
    found = scoring.judge_text(
        "The Cat!", "cat", "token_f1", scoring.SQUAD, threshold=0.5
    )
    assert found["graded"] == 1.0 and found["correct"]


def test_rouge_l_uses_the_longest_common_subsequence():
    assert scoring.rouge_l(
        "police killed the gunman", "police kill the gunman"
    ) == pytest.approx(0.75)
    assert scoring.rouge_l("a b c d", "a b c d") == 1.0
    assert scoring.rouge_l("x", "y") == 0.0
    assert scoring.rouge_l("", "") == 0.0


def test_bleu():
    assert scoring.bleu(
        "the cat is on the mat", ["the cat is on the mat"]
    ) == pytest.approx(1.0)
    assert scoring.bleu("", ["the cat"]) == 0.0
    partial = scoring.bleu("the cat sat on the mat", ["the cat is on the mat"])
    assert 0 < partial < 1
    # Brevity: a short answer scores less than a full one with the same words.
    assert scoring.bleu("the cat", ["the cat is on the mat"]) < partial
    # No 4-gram in common still scores above 0, by sacrebleu's smoothing.
    assert scoring.bleu("cat mat the on", ["the cat is on the mat"]) > 0
    found = scoring.judge_text(
        "the cat sat on the mat", "the cat is on the mat", "bleu", [], threshold=0.3
    )
    assert found["correct"] and 0.3 <= found["graded"] < 1


@pytest.mark.parametrize(
    "response,letter",
    [
        ("B", "B"),
        ("(C)", "C"),
        ("D.", "D"),
        ("A. Paris is right", "A"),
        ("Let me think. The answer is C.", "C"),
        ("Answer: (B)", "B"),
        ("I would pick **D** here.", "D"),
        ("It must be B, because the others are wrong", "B"),
        ("A cat has four legs, so the answer is: D", "D"),
        ("The capital is Rome.", "C"),
        ("I am not sure.", None),
        ("A or B, maybe", None),
    ],
)
def test_the_letter_a_response_picks(response, letter):
    choices = ["Paris", "Berlin", "Rome", "Madrid"]
    assert scoring.chosen_letter(response, list(scoring.LETTERS), choices) == letter


def test_the_reference_of_a_multiple_choice_question():
    choices, labels = ["x", "y", "z"], list(scoring.LETTERS)
    assert scoring.reference_index(1, choices, labels) == 1
    assert scoring.reference_index("C", choices, labels) == 2
    assert scoring.reference_index("y", choices, labels) == 1
    assert scoring.reference_index("2", choices, labels) == 2
    assert scoring.reference_index(5, choices, labels) is None
    assert scoring.reference_index(True, choices, labels) is None
    found = scoring.judge_letter("The answer is B", 1, choices, labels)
    assert found == {"correct": True, "predicted": "B", "expected": "B"}
    assert scoring.format_choices(["x", "y"], labels) == "A. x\nB. y"


def test_choices_by_log_probability_give_acc_and_acc_norm():
    # The long choice has the highest total but not per character.
    scored = [
        {"logprob": -2.0, "characters": 2},
        {"logprob": -1.5, "characters": 1},
        {"logprob": -1.0, "characters": 10},
    ]
    found = scoring.judge_choices(scored, 1)
    assert found["predicted"] == 2 and not found["correct"]
    assert found["predicted_norm"] == 2 and not found["correct_norm"]
    found = scoring.judge_choices(
        [{"logprob": -3.0, "characters": 30}, {"logprob": -2.0, "characters": 2}], 0
    )
    assert (found["predicted"], found["predicted_norm"]) == (1, 0)
    assert found["correct_norm"] and not found["correct"]
    assert math.isclose(-3.0 / 30, -0.1)


def _spec(scoring_table: dict, prompt: dict | None = None, **more) -> dict:
    return {
        "engine": {"name": "vllm"},
        "model": {"name": "m"},
        "dataset": {"name": "d"},
        "prompt": prompt or {"template": "{question}"},
        "settings": {"temperature": 0.0},
        "scoring": scoring_table,
        **more,
    }


@pytest.mark.parametrize(
    "table,prompt,message",
    [
        ({"method": "exact_mach"}, None, "Did you mean exact_match?"),
        ({"method": "exact_match", "normalise": ["lowercase"]}, None, "normalise"),
        (
            {"method": "exact_match", "normalise": ["punctuaton"]},
            None,
            "Did you mean punctuation?",
        ),
        ({"method": "regex"}, None, "needs scoring.pattern"),
        ({"method": "regex", "pattern": "(unclosed"}, None, "not a valid pattern"),
        ({"method": "multiple_choice"}, None, "needs the choices"),
        (
            {"method": "multiple_choice", "choices_field": "c", "choice_fields": ["a"]},
            None,
            "not both",
        ),
        (
            {"method": "last_number", "pattern": "x"},
            None,
            "does not apply to method last_number",
        ),
        ({"method": "exact_match", "threshold": 0.5}, None, "does not apply"),
        ({"method": "token_f1", "threshold": 2}, None, "from 0 to 1"),
        (
            {"method": "choice_logprob", "choices_field": "c"},
            None,
            "needs prompt.render",
        ),
        (
            {"method": "multiple_choice", "choices_field": "c", "labels": ["A", "A"]},
            None,
            "must all differ",
        ),
        (
            {"method": "exact_match", "match": "final"},
            None,
            "must be one of last, first",
        ),
        (
            {"method": "choice_logprob", "choices_field": "c"},
            {"template": "{question}", "render": "plain", "system": "Be brief."},
            "prompt.system needs a chat template",
        ),
        (
            {"method": "exact_match"},
            {"template": "x", "render": "plan"},
            "Did you mean plain?",
        ),
    ],
)
def test_the_spec_names_what_is_wrong_with_scoring(table, prompt, message):
    errors, _ = problems(_spec(table, prompt))
    assert any(message in e for e in errors), errors


def test_valid_scoring_tables_have_no_problems():
    for table, prompt in [
        (
            {"method": "exact_match", "normalise": ["strip", "case"], "ignore": [","]},
            None,
        ),
        ({"method": "regex", "pattern": r"Answer: (\w+)", "match": "first"}, None),
        ({"method": "token_f1", "threshold": 0.5}, None),
        ({"method": "rouge_l"}, None),
        ({"method": "bleu", "normalise": []}, None),
        (
            {
                "method": "multiple_choice",
                "choice_fields": ["A", "B"],
                "labels": ["1", "2"],
            },
            None,
        ),
        (
            {
                "method": "choice_logprob",
                "choices_field": "c",
                "choice_continuation": "label",
                "target_delimiter": " ",
            },
            {"template": "{question}", "render": "plain"},
        ),
        ({"method": "gsm8k"}, None),
    ]:
        assert problems(_spec(table, prompt)) == ([], []), table


def test_a_harness_task_decides_scoring():
    spec = _spec(
        {"method": "exact_match"}, local={"endpoint": "x", "dataset_path": "d"}
    )
    spec["task"] = {"source": "lm-evaluation-harness", "name": "arc_easy"}
    errors, _ = problems(spec)
    assert any("remove scoring.method" in e for e in errors), errors
    assert any("needs local.task_path" in e for e in errors), errors
    spec["task"]["sorce"] = "x"
    errors, _ = problems(spec)
    assert any("Did you mean source?" in e for e in errors), errors


@pytest.mark.parametrize(
    ("wrong", "right"),
    [
        ("完全错误的回答", "正确答案是北京"),  # Chinese
        ("पेरिस", "बर्लिन"),  # Hindi
        ("Париж", "Берлин"),  # Russian
        ("باريس", "برلين"),  # Arabic
    ],
)
def test_rouge_l_scores_other_scripts(wrong, right):
    # A wrong answer in a script outside a-z once scored 1.0 (no words on
    # either side counted as equal).
    assert scoring.rouge_l(wrong, right) < 0.5
    assert scoring.rouge_l(right, right) == 1.0
    found = scoring.judge_text(wrong, right, "rouge_l", [], threshold=0.5)
    assert not found["correct"]


def test_rouge_l_with_no_words_scores_zero():
    assert scoring.rouge_l("...", "Paris") == 0.0
    assert scoring.rouge_l("Paris", "") == 0.0


def test_words_keep_indic_vowel_signs_and_split_unspaced_scripts():
    assert scoring.words("पेरिस") == ["पेरिस"]
    assert scoring.words("東京") == ["東", "京"]
    assert scoring.words("Don't panic") == ["don", "t", "panic"]


def test_corpus_bleu_sums_counts_before_the_precisions():
    counts = [
        scoring.bleu_counts("the cat sat on the mat", ["the cat is on the mat"]),
        scoring.bleu_counts("the cat is on the mat", ["the cat is on the mat"]),
    ]
    corpus = scoring.corpus_bleu(counts)
    sentences = [
        scoring.bleu("the cat sat on the mat", ["the cat is on the mat"]),
        1.0,
    ]
    assert 0 < corpus < 1
    assert corpus != pytest.approx(sum(sentences) / 2)
    assert scoring.corpus_bleu([]) is None
    # Corpus BLEU is not smoothed: no 4-gram in common anywhere gives 0.
    assert scoring.corpus_bleu([scoring.bleu_counts("a dog", ["a dog runs"])]) == 0.0


def test_judge_text_records_bleu_counts():
    found = scoring.judge_text("the cat", "the cat sat", "bleu", [], threshold=0.1)
    assert found["bleu_counts"]["length"] == 2
    missing = scoring.judge_text("x", "the cat", "bleu", [], pattern=r"(\d+)")
    assert missing["bleu_counts"]["length"] == 0


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ("I believe it is B", "B"),
        ("I think the answer is J", "J"),
        ("A good guess would be C", "C"),
        ("I", "I"),
        ("A", "A"),
        ("(I)", "I"),
    ],
)
def test_ten_option_letters(response, expected):
    labels = list("ABCDEFGHIJ")
    choices = [f"choice {n}" for n in range(10)]
    assert scoring.chosen_letter(response, labels, choices) == expected


@pytest.mark.parametrize(
    ("response", "expected"),
    [("A is correct.", "A"), ("A seems right", "A"), ("A good guess is C", "C"),
     ("A or B, maybe", None)],
)  # fmt: skip
def test_the_letter_a_with_four_labels(response, expected):
    choices = ["Paris", "Berlin", "Rome", "Madrid"]
    assert scoring.chosen_letter(response, list("ABCD"), choices) == expected


def test_rouge_l_in_lao_and_khmer_and_thai_marks():
    assert scoring.rouge_l("ສະບາຍດີຫຼາຍ", "ສະບາຍດີ") > 0.5
    assert scoring.rouge_l("សួស្តី", "សួស្តីបង") > 0.5
    # A Thai vowel above stays with the consonant before it.
    assert scoring.words("ที่") == ["ที่"]


@pytest.mark.parametrize(
    ("response", "expected"),
    [("A describes the capital.", "A"), ("A best describes it.", "A"),
     ("A states it.", "A"), ("A names the capital.", "A"),
     ("A correctly names it.", "A"), ("A clearly.", "A"), ("A definitely.", "A"),
     ("A good guess is B.", "B"), ("A or B, maybe", None),
     ("I think so.", None)],
)  # fmt: skip
def test_a_is_the_label_when_no_other_label_is_found(response, expected):
    choices = ["Paris", "Berlin", "Rome", "Madrid"]
    assert scoring.chosen_letter(response, list("ABCD"), choices) == expected


# Phrasings a chat model writes, with the label a reader should take. The
# table covers both directions of the "A" problem (A missed; A credited for
# an answer that names another choice), so the rule cannot drift either way
# unnoticed.
FOUR = ["Paris", "London", "Rome", "Berlin"]
PHRASINGS_FOUR = [
    ("A", "A"), ("(B)", "B"), ("C.", "C"), ("**D**", "D"),
    ("The answer is B.", "B"), ("Answer: C", "C"), ("answer is (D)", "D"),
    ("B. London", "B"), ("C) Rome", "C"),
    ("A is correct.", "A"), ("A seems right", "A"), ("A best describes it.", "A"),
    ("A describes the capital.", "A"), ("A clearly.", "A"),
    ("A good guess is B.", "B"), ("A or B, maybe", None),
    ("A tricky question. The capital of Italy is Rome.", "C"),
    ("A quick check: the capital is Berlin.", "D"),
    ("A capital city like this is London.", "B"),
    ("The capital is Paris.", "A"), ("It is Rome.", "C"),
    ("I think it is C.", "C"), ("I am not sure.", None),
    ("Either London or Berlin.", None), ("None of them.", None),
    ("Option D", "D"), ("Choice B is right", "B"),
]  # fmt: skip


@pytest.mark.parametrize(("response", "expected"), PHRASINGS_FOUR)
def test_letter_phrasings_with_four_labels(response, expected):
    assert scoring.chosen_letter(response, list("ABCD"), FOUR) == expected


TEN = ["Paris", "London", "Rome", "Berlin", "Madrid", "Lisbon", "Oslo",
       "Vienna", "Prague", "Dublin"]  # fmt: skip
PHRASINGS_TEN = [
    ("I believe it is B", "B"), ("I think the answer is J", "J"),
    ("A good answer: Oslo.", "G"), ("(I)", "I"), ("I", "I"),
    ("I think so.", None), ("The answer is I.", "I"),
    ("A best describes it.", "A"), ("H. Vienna", "H"),
]  # fmt: skip


@pytest.mark.parametrize(("response", "expected"), PHRASINGS_TEN)
def test_letter_phrasings_with_ten_labels(response, expected):
    assert scoring.chosen_letter(response, list("ABCDEFGHIJ"), TEN) == expected


# A choice's text is named as a whole word or number, most specific first.
@pytest.mark.parametrize(
    ("choices", "response", "expected"),
    [
        (["1", "6", "16", "61"], "The answer is 16.", "C"),
        (["2", "12", "20", "22"], "It equals 12.", "B"),
        (["cat", "category", "dog", "bird"], "The word is category.", "B"),
        (["he", "she", "they", "it"], "The pronoun is they.", "C"),
        # Two whole choices named: ambiguous, so no answer, as "Paris or Rome".
        (["Art", "Science", "History", "Math"],
         "Science, clearly; the art of it is secondary.", None),
        (["4", "8", "16", "32"], "A best fits, because 16/4 = 4.", None),
        (["3", "16", "5", "7"], "Pi is about 3.16, so 16.", "B"),
        (["Paris", "London", "Rome", "Berlin"], "Paris or Rome.", None),
    ],
)  # fmt: skip
def test_choice_texts_are_named_as_whole_words(choices, response, expected):
    assert scoring.chosen_letter(response, list("ABCD"), choices) == expected
