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
            "(llama.cpp, Ollama, vLLM, SGLang, a transformers reference engine or "
            "a hosted service), scores the "
            "answers, and records everything that can change the score: the "
            "weights, the engine and how it was started, the dataset, the "
            "prompt as the model receives it, the settings and the machine. "
            "Where the engine, its process or a file can report one of them "
            "(the weights it loaded, the rendered prompt, how it was started), "
            "hermeval checks the spec against that; the rest are recorded as "
            "declared, and the checklist says which is which.",
        ],
    ),
    (
        "The steps",
        [
            "1. Start an engine with the model.",
            "2. Write a spec: the engine, the model, the dataset, the task (how "
            "an answer is scored), the prompt and the settings. The UI writes "
            "it for you; on the command line it is a TOML file.",
            "3. Check it (`hermeval check`, or the Checklist). Each input the "
            "files or the engine can report is compared with them; the others "
            "are listed as declared. An item to fix stops the "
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
            "A run reaches one of four levels; the checklist ends with the "
            "level and what is missing for the next one.",
            "Declared: the spec is complete and nothing blocks the run. "
            "Verified: the dataset, the weights the engine reports it loaded, "
            "and the prompt as rendered are pinned by their hashes and match. "
            "Hermetic: also the hardware is pinned and matches, the engine's "
            "build is identified (the Nix store, or hermeval's lock file), "
            "hermeval's environment is pinned, nothing in the settings makes "
            "answers unrepeatable, a deterministic mode needed for batching is "
            "seen running (not only declared in engine.flags), and the run's "
            "repeats gave identical answers (so it needs 2 repeats or more). "
            "Reproduced: hermeval report finds the same spec, run hermetically "
            "by another installation of hermeval, with byte-identical answers; "
            "it says on another machine when the recorded hardware differs "
            "(GPU, driver, processor, memory), and on another installation of "
            "the same hardware type otherwise.",
            "Some inputs can only be declared: an engine that does not report "
            "a setting is taken at its spec's word, and the checklist says "
            '"declared, not verified".',
            "Even at hermetic, a level does not mean the answers repeat on "
            "other hardware. In hermeval's GPU runs, setups with a "
            "deterministic mode (vLLM batch-invariant, SGLang deterministic, "
            "the transformers reference) gave identical answers on two GPU "
            "architectures; the others differed on 0.4-7.4% of verdicts, with "
            "no score difference detected within ±5 points, and vLLM in bf16 even "
            "between two machines "
            "with the same GPU. An engine can answer the same "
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
            "Extracted answers differ: the share of questions where the value "
            "read from the answers (the number, the letter) differs, right or "
            "wrong; Texts differ counts answers that are not identical word "
            "for word. With token probabilities "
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
    "Levels: declared (the spec is complete), verified (dataset, weights and "
    "prompt pinned and matching what the engine reports), hermetic (also the "
    "hardware, the engine's build and hermeval's environment pinned, settings "
    "for repeatable answers, and at least 2 repeats identical), reproduced (the "
    "same answers from another installation, found by hermeval report, which "
    "says whether its hardware differs). None of them says "
    "the score is right."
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
