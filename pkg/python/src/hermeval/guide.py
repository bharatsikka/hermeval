# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Start here: how an evaluation with hermeval goes, what "hermetic" means,
why a run repeats its questions, and how to read a comparison.

One text for `hermeval guide`, the UI's Start here tab and the legend under
`hermeval report`, so that they cannot drift apart. Each section is a title
and a list of paragraphs; a paragraph that starts with a number and a full
stop is a step.
"""

import textwrap

DOCS = "https://github.com/bharatsikka/hermeval/blob/main/docs"

SECTIONS: list[tuple[str, list[str]]] = [
    (
        "What hermeval does",
        [
            "It asks an LLM a set of questions through an inference engine "
            "(llama.cpp, Ollama, vLLM, SGLang or a hosted service), scores the "
            "answers, and records everything that can change the score: the "
            "weights, the engine and how it was started, the dataset, the "
            "prompt as the model receives it, the settings and the machine. "
            "Each of them is checked against the files and what the engine "
            "reports, not taken from what the spec says.",
        ],
    ),
    (
        "The steps",
        [
            "1. Start an engine with the model.",
            "2. Write a spec: the engine, the model, the dataset, the task (how "
            "an answer is scored), the prompt and the settings. The UI writes "
            "it for you; on the command line it is a TOML file.",
            "3. Check it (`hermeval check`, or the Checklist). Every input is "
            "compared with the files and with what the engine reports. An item to fix stops the "
            "run; an item to review leaves something unpinned or unrepeatable, "
            "and gives the line that pins it.",
            "4. Run it (`hermeval run`). It will not start while the checklist "
            "has an item to fix. Every answer is stored as it arrives; a "
            "stopped run continues where it stopped.",
            "5. Compare runs (`hermeval report`, or Compare): the first run is "
            "the baseline, and every other run on the same questions is "
            "compared with it, answer by answer.",
        ],
    ),
    (
        "What hermetic means",
        [
            "Hermetic means the dataset and the weights are pinned by their "
            "hashes and the engine was seen to load those weights, with "
            "nothing left to fix: the inputs that decide the score are known "
            "and checked, so the run can be made again exactly.",
            "It does not mean the answers repeat. An engine can answer the same "
            "question differently from one pass to the next (when it batches "
            "questions, or reuses work from earlier ones); the checklist's "
            "repeatability item warns about the settings that allow it, and a "
            "run with several passes measures it. Nor does it mean the score "
            "is right: only that it is known what produced it.",
        ],
    ),
    (
        "Why a run repeats its questions",
        [
            "One pass cannot show whether the engine answers the same way "
            "twice. With several passes (determinism.repeats) the report gives "
            "Answers changed and Verdicts changed between passes (in any of "
            "them, which grows with the number of repeats, and per pair of "
            "repeats, which does not), and the range of the score over them. A "
            "repeatable setup shows 0% for all of them.",
        ],
    ),
    (
        "Reading a comparison",
        [
            "Score and its 95% interval: the interval is how far the score "
            "could move by chance with this many questions. A difference "
            "between two runs that the paired test (McNemar, adjusted p) does "
            "not find significant is not evidence that one setup is better, "
            "nor that the two are equal. Detectable difference says how large "
            "a difference the test could find; hermeval report --margin tests "
            "whether two scores are equivalent within a margin you choose.",
            "Verdicts differ: the share of questions one run got right and the "
            "other wrong. It can be large when the scores are equal: the two "
            "setups then get different questions right. Above 5% it is marked "
            "severe. Within-run verdict changes show how much of it each run "
            "shows against itself. Agreement is the share with the same verdict; "
            "kappa is that agreement beyond chance (1 means the same verdicts).",
            "Answers differ: the share of questions where the answers "
            "themselves differ, right or wrong. With token probabilities "
            "recorded, the token-level table shows where two runs' answers "
            "part.",
            "For example, in hermeval's GPU runs, llama.cpp and vLLM scored "
            "71.4% and 68.8% on the same 500 questions, a difference the test "
            "cannot tell from chance (it could reliably find about 6 points), "
            "yet one in five questions was right in one and wrong in the "
            "other.",
        ],
    ),
]

MORE = (
    f"More: hermeval, explained simply ({DOCS}/explained.md); every field "
    f"and measure ({DOCS}/outputs.md)."
)

HERMETIC_SHORT = (
    "Hermetic: the dataset and the weights are pinned by their hashes and the "
    "engine was seen to load those weights. It says the inputs are known; it "
    "does not say the answers repeat (the checklist's repeatability item and "
    "a run's passes say that), nor that the score is right."
)

COMPARE_HINT = (
    "Read the score with its 95% interval: a difference the adjusted p does "
    "not find significant is not evidence that one setup is better, nor that "
    "they are equal. Then "
    "Verdicts differ: two setups with the same score can still get different "
    "questions right. Hover a column's name for what it means; Start here "
    "explains more."
)

REPORT_LEGEND = (
    "How to read this: a score's 95% interval is how far it could move by "
    "chance; a difference the adjusted p does not find significant is not "
    "evidence that one setup is better, nor that they are equal (see "
    "Detectable difference, and --margin). Verdicts differ is the share of "
    "questions one run got right and the other wrong; it can be large when "
    "scores are equal. Answers changed (repeats of one run) is 0% when a setup "
    "repeats itself. `hermeval guide` explains more."
)


def _wrap(paragraph: str, width: int) -> str:
    """One paragraph for a terminal; a step's lines hang under its text."""
    indent = "   " if paragraph[:1].isdigit() and paragraph[1:3] == ". " else ""
    return textwrap.fill(paragraph, width, subsequent_indent=indent)


def as_text(width: int = 78) -> str:
    """The guide as plain text, for `hermeval guide`."""
    lines = ["hermeval: start here", ""]
    for title, paragraphs in SECTIONS:
        lines += [title, "-" * len(title)]
        for paragraph in paragraphs:
            lines += [_wrap(paragraph, width), ""]
    lines.append(_wrap(MORE, width))
    return "\n".join(lines)


def report_legend(width: int = 78) -> str:
    """The legend printed under `hermeval report`'s Markdown."""
    return _wrap(REPORT_LEGEND, width)
