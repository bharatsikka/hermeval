# hermeval, explained simply

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/logo-dark.svg">
  <img alt="hermeval" src="images/logo.svg" height="48">
</picture>

This page is for anyone who uses AI chat models and has wondered how people
decide one model is "better" than another. No programming knowledge is
needed.

## The short version

AI models are compared by giving them an exam and counting right answers.
Researchers have found that the same model, on the same exam, can get a
noticeably different score depending on the program that runs it and on
settings nobody wrote down. hermeval is a tool that writes down every one
of those things, checks them before the exam starts, and shows exactly
where two results differ.

## What is an "LLM evaluation"?

A large language model (LLM) is the kind of AI behind chat assistants. To
measure how good one is, people use an **evaluation**: a fixed list of
questions with known answers, such as school maths problems. The model
answers every question and gets a score, like "80% right". These scores
appear on leaderboards and in research papers, and they are how a new
model is shown to be better than an old one.

Think of it as a school exam. If two students sit the same exam and one
scores higher, we assume that student knows more.

## The problem: the exam room matters

Imagine the same student sitting the same exam twice and getting different
marks, just because the room was different, or the clock ran slightly fast,
or an invigilator quietly changed a rule. You could no longer trust the
mark to tell you about the student.

That is what happens with AI models. A model is a large file of numbers. To
answer questions it needs a program to run it, called an **inference
engine**. There are many such programs (llama.cpp, Ollama, vLLM, SGLang and
about two hundred others), and they are not exactly alike. Recent research
measured how much this matters:

- **The program alone can move the score a lot.** A 2026 study by
  researchers at CISPA ran the same models, with the same questions and
  settings, on five different engines. The score changed by up to 16.6
  percentage points depending on the engine, and some models switched
  places in the ranking. Most of that gap came from one engine's own
  settings (below); with those fixed, the engines were much closer. [1]
- **Hidden settings cause the biggest surprises.** In that study, the
  largest gaps came from settings the researchers had not asked for. One
  engine, Ollama, quietly discouraged the model from repeating words (a
  "repetition penalty"), which hurt its step-by-step reasoning; it also
  added an invisible marker at the start of every question. Turning these
  off recovered up to 12 points. [1]
- **Even the computer's arithmetic matters.** Computers round numbers
  slightly, and the rounding changes with how many questions are answered
  at once, how many graphics cards are used and which kind. A 2025 study
  found this alone could change a reasoning model's accuracy by up to 9%,
  even when the model was told to always pick its most likely answer, with
  numbers stored in the compact "bf16" format; more precise arithmetic
  varied much less. [2]
- **The program is a large share of the variation.** A third study, of
  three small models on one computer, estimated that the differences
  between programs were roughly 39% of the variation people see with each
  program's own settings; the rest came from randomness and from those
  settings. The authors call this an approximation. [3]
- **Few papers write this down.** Among research papers that ran models
  themselves and shared no code, only about a third (820 of 2,257) said
  which engine they used. [1]

So when one model beats another by a point or two, the difference may come
from the exam room, not the student.

## What hermeval does

hermeval treats an evaluation like a careful experiment. "Hermetic" means
sealed, and that is the aim: nothing that changes the result should get in
unnoticed. hermeval says how close a run gets, in four steps:

- **Declared**: everything is written down and nothing stops the run.
- **Verified**: the question list, the model file the program says it
  loaded, and the exact question text the model receives all match their
  fingerprints.
- **Hermetic**: also the computer's graphics card is the one written down,
  the program's exact build is known, nothing in the settings lets answers
  change by chance, and asking every question twice gave the same answers.
- **Reproduced**: the same exam on a second computer gave the same answers,
  letter for letter.

Some settings can only be taken on trust, because the program does not
report them; hermeval says when it has done that ("declared, not
verified"). No step says the score is right, only that it is known what
produced it.

1. **It writes everything down.** Before a run, you describe it in a small
   file: which program, which version, which model, which questions, every
   setting. hermeval records all of it with the results, along with the
   computer it ran on.
2. **It checks instead of trusting, where it can.** It asks the running
   program which model file it loaded, and compares a fingerprint of that file
   (a "hash", like a seal on an envelope) with the one you wrote down. It
   does the same for the question list. If anything differs, it stops and
   says what.
3. **It warns about hidden settings.** It reads the settings the program
   would apply on its own, such as Ollama's repetition penalty, and tells
   you how to switch them off. Where the program can say how it was
   started, hermeval compares that with what you wrote down, and warns
   about shortcuts that can change answers, such as reusing work from an
   earlier question.
4. **It can prepare the question itself.** Each model expects its
   questions wrapped in its own format. Normally the program does that
   wrapping, and different programs can do it differently. hermeval can do
   the wrapping itself, from instructions stored inside the model file, and
   give every program exactly the same finished text.
5. **It repeats the exam.** Running the same thing twice should give the
   same answers. hermeval checks whether it does.
6. **It marks many kinds of exam.** Some questions have a number for an
   answer, some a word or a sentence, some are multiple choice. hermeval
   can mark each kind: by the number, by the exact words, by how many words
   overlap with the model answer, or by the letter of the choice. For
   multiple choice it can also do what the big benchmark tools do: ask the
   model how likely it finds each choice, without letting it write
   anything, and take the most likely one. Not every program can say how
   likely a choice is; when one cannot, hermeval says so and stops, rather
   than marking the exam some other way. It can also read the exam papers
   of the best-known benchmark tool (lm-evaluation-harness), so the same
   benchmark runs with hermeval's checks around it, and it notes each
   question set's licence, warning when that set may not be used
   commercially.
7. **It compares carefully.** Given two results, it does not just compare
   the scores. It counts how many individual answers changed, finds the
   exact word where two answers first went different, and measures how
   much the model's confidence had already shifted before that. It says
   whether a difference is bigger than the normal uncertainty of the score.

It also pins down the software itself: the whole set of programs hermeval
uses comes from one recorded version (using a tool called Nix), so someone
else can rebuild exactly the same set later.

## What we found with it

We first tried hermeval on a laptop with a tiny model and twenty school
maths questions. Then we rented a proper graphics card (an NVIDIA RTX 4090)
for two days and ran two real models (Qwen2.5, a small 1.5B one and a
larger 7B one) on 500 maths questions, with four of the programs people
use to run models: llama.cpp, Ollama, vLLM and SGLang. That came to thirty
runs. A review (by an AI model, asked to read hermeval as an evaluation
expert would; see [Background](background.md#about-the-reviews)) then
asked for more, and a second round of
57 runs added a second kind of graphics card (an A40), two more models
(Mistral, and DeepSeek's reasoning model), a plain "reference" way of
running a model, and a second kind of question (multiple choice). That is
still two cards, three model families and two kinds of question, so treat
the results as strong examples rather than general laws. The details are
in the [GPU results](../experiments/feasibility/GPU-RESULTS.md) and the
[review's GPU results](../experiments/review-gpu/RESULTS.md).

- **Doing many questions at once makes answers unrepeatable.** Fast
  programs answer many questions at the same time. With 32 at once, vLLM
  and SGLang gave different wording for about 80–90% of the questions each
  time we repeated the very same run, and changed right-or-wrong on up to
  one question in five. Both have a "deterministic" switch. With it on, ten
  repeats came out identical, letter for letter. (They cost some speed
  with the larger model, 8 to 11% more time per answer, and their makers
  report that they can cost more. In the second round, they also gave the
  same answers with 1, 8 or 32 questions at once.)
- **Reused work is the other cause.** With one question at a time, answers
  only changed when the program reused work from earlier questions
  (llama.cpp's prompt cache, vLLM's prefix cache, or Ollama keeping the
  model loaded). With that turned off, every answer repeated exactly. Even
  the first run differs depending on what was reused. In the second round,
  shuffling the questions changed 17% of vLLM's answers with reuse on, and
  none with it off.
- **The hidden repetition penalty mattered, as the research said, though
  less.** On the same model file, Ollama's default setting changed a third
  of its answers and one verdict in five compared with llama.cpp. The score
  fell by 3 points, against nearly 12 in the study, which used a model that
  writes much longer reasoning; on 500 questions, 3 points is not clearly
  more than chance. With the setting
  switched off and nothing reused, Ollama gave exactly llama.cpp's
  answers, word for word.
- **The score hides how much changes.** Across programs and model file
  sizes, the scores stayed within a few points of each other: too close to
  tell apart on 500 questions, where a difference needs to be about 4
  points to stand out from chance, and about 6 to be found reliably. (The faster programs also stored the model's numbers in a
  different format, bf16, so program and format are mixed in these
  comparisons.) But underneath, up to one question in five was marked
  right by one setup and wrong by another. Two setups can have the same
  score and still not agree on which questions they got right. hermeval
  shows both.
- **Wrapping the question ourselves works on every program.** With
  hermeval wrapping the questions, all four programs received exactly the
  same prompt, down to the last token.
- **On one small model, on one computer, it marks exactly as the
  best-known tool does.** We ran three standard benchmarks (school maths,
  science questions and a broad general-knowledge test, 16,533 questions
  in all) through hermeval and through lm-evaluation-harness, on the same
  small model and the same plain way of running it. The two marked every
  single question the same way and gave the same scores, and each of
  hermeval's runs, done twice, gave the same answers both times.
- **The checks catch mistakes.** When we deliberately told hermeval to
  expect the wrong model file or the wrong prompt, it refused to start and
  said what to fix. It also caught a real case: Ollama's copy of the larger
  model looked different from the file we gave it, which led us to improve
  how hermeval recognises the same model in different packaging. In the
  second round, of five deliberate mistakes in how a program was started,
  hermeval stopped or warned on every one, while another popular tool
  (lm-evaluation-harness) gave a score each time without a word.
- **It also missed two things, now fixed.** vLLM had quietly applied a
  repetition penalty taken from the model's own settings file, which cost
  it up to 4 points; and llama.cpp and Ollama added a second "start" marker
  to some models' questions. Neither program reports these where hermeval
  looked. hermeval 0.5.0 checks for both.
- **A different graphics card changes some answers, not the score.** The
  deterministic setups gave identical answers on both kinds of card; the
  others changed right-or-wrong on up to 7 questions in 100, with scores
  that were the same within the uncertainty.
- **How the question is worded matters more than the program.** Moving
  the instructions or dropping "step by step" changed right-or-wrong on
  about one question in five, and cost up to 8 points; changing the
  program changed about one in eight.

## Words you will see

| Word | Meaning |
|---|---|
| Model | the AI itself: a large file of numbers |
| Engine | the program that runs a model and answers questions |
| Evaluation, eval | an exam for a model: questions with known answers, and a score |
| Spec | hermeval's description of one evaluation: everything it depends on |
| Hash | a short fingerprint of a file; any change to the file changes it |
| Level | how far a run is checked: declared, verified, hermetic (sealed: everything pinned and the answers repeat) or reproduced (the same answers on another computer) |
| Token | a piece of a word; models read and write in tokens |
| Chat template | the format a model expects its questions in |
| Repeat, seed | running the exam again; a seed is a number that fixes the program's randomness |
| Confidence interval | the range the score would probably fall in if the exam were repeated with similar questions |
| Disagreement | how often two runs give a different answer to the same question |

## Where to go next

- To see hermeval for yourself, with [Nix](https://nixos.org/download/)
  installed, type `nix run github:bharatsikka/hermeval#ui` in a terminal:
  the screens below open in your browser.
- Once it is installed, `hermeval guide` (or the **Start here** tab in the
  browser) explains the steps and what *hermetic* means in a few minutes.
- The [README](../README.md) shows how to install hermeval and run an
  evaluation.
- [The UI guide](ui.md) walks through the browser screens, with pictures.
- [What a run records](outputs.md) explains every file and number, for
  readers who want the details.

## The studies, in one line each

1. D. Pape, J. Evertz, L. Schönherr (CISPA, 2026), "The Silent
   Hyperparameter": the choice of engine moved scores by up to 16.6 points,
   most of it from one engine's hidden defaults; computing shortcuts cause
   smaller differences.
2. J. Yuan and others (2025), "Understanding and Mitigating Numerical
   Sources of Nondeterminism in LLM Inference": rounding differences from
   the hardware setup change answers, most of all for reasoning models;
   more precise arithmetic fixes much of it.
3. S. Masoudian, P. Shafaei, M. Swain, M. Schedl (Johannes Kepler
   University Linz, 2026), "What We Observe as LLM Behavior Can Be a
   Side-effect of Inference Backend": in three small models, differences
   between engines were roughly 39% of the variation seen with each
   engine's own settings.

Full references are in [Background](background.md#references).
