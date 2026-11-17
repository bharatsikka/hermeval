# hermeval, explained simply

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
  percentage points depending only on the engine. Some models also switched
  places in the ranking. [1]
- **Hidden settings cause the biggest surprises.** In that study, the
  largest gaps came from settings the researchers had not asked for. One
  engine, Ollama, quietly discouraged the model from repeating words (a
  "repetition penalty"), which hurt its step-by-step reasoning; it also
  added an invisible marker at the start of every question. Turning these
  off recovered up to 12 points. [1]
- **Even the computer's arithmetic matters.** Computers round numbers
  slightly, and the rounding changes with how many questions are answered
  at once, how many graphics cards are used and which kind. A 2025 study
  found this alone could change a reasoning model's score by up to 9 points,
  even when the model was told to always pick its most likely answer. [2]
- **About two fifths of the variation is the program.** A third study
  estimated that roughly 39% of the variation people see comes from the
  program running the model; the rest comes from randomness and from each
  program's default settings. [3]
- **Few papers write this down.** Among research papers that ran models
  themselves and shared no code, only about a third said which engine they
  used. [1]

So when one model beats another by a point or two, the difference may come
from the exam room, not the student.

## What hermeval does

hermeval treats an evaluation like a careful experiment. "Hermetic" means
sealed: nothing can get in or change without being noticed.

1. **It writes everything down.** Before a run, you describe it in a small
   file: which program, which version, which model, which questions, every
   setting. hermeval records all of it with the results, along with the
   computer it ran on.
2. **It checks instead of trusting.** It asks the running program which
   model file it actually loaded, and compares a fingerprint of that file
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
runs. They are still one card, one model family and one kind of question,
so treat them as strong examples rather than general laws. The details are
in the [GPU results](../experiments/feasibility/GPU-RESULTS.md).

- **Doing many questions at once makes answers unrepeatable.** Fast
  programs answer many questions at the same time. With 32 at once, vLLM
  and SGLang gave different wording for about 80–90% of the questions each
  time we repeated the very same run, and changed right-or-wrong on up to
  one question in five. Both have a "deterministic" switch. With it on, ten
  repeats came out identical, letter for letter, and no slower.
- **Reused work is the other cause.** With one question at a time, answers
  only changed when the program reused work from earlier questions
  (llama.cpp's prompt cache, vLLM's prefix cache, or Ollama keeping the
  model loaded). With that turned off, every answer repeated exactly. Even
  the first run differs depending on what was reused, so the order of the
  questions matters.
- **The hidden repetition penalty mattered, as the research said.** On the
  same model file, Ollama's default setting changed a third of its answers
  and one verdict in five compared with llama.cpp. With the setting
  switched off and nothing reused, Ollama gave exactly llama.cpp's
  answers, word for word.
- **The score hides how much changes.** Across programs and model file
  sizes, the scores stayed within a few points of each other, which is no
  more than chance. But underneath, up to one question in five was marked
  right by one setup and wrong by another. Two setups can have the same
  score and still not agree on which questions they got right. hermeval
  shows both.
- **Wrapping the question ourselves works on every program.** With
  hermeval wrapping the questions, all four programs received exactly the
  same prompt, down to the last token.
- **The checks catch mistakes.** When we deliberately told hermeval to
  expect the wrong model file or the wrong prompt, it refused to start and
  said what to fix. It also caught a real case: Ollama's copy of the larger
  model looked different from the file we gave it, which led us to improve
  how hermeval recognises the same model in different packaging.

## Words you will see

| Word | Meaning |
|---|---|
| Model | the AI itself: a large file of numbers |
| Engine | the program that runs a model and answers questions |
| Evaluation, eval | an exam for a model: questions with known answers, and a score |
| Spec | hermeval's description of one evaluation: everything it depends on |
| Hash | a short fingerprint of a file; any change to the file changes it |
| Hermetic | everything the result depends on is written down and checked |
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
   Hyperparameter": the engine alone can move scores by up to 16.6 points;
   hidden defaults and computing shortcuts are the causes.
2. J. Yuan and others (2025), "Understanding and Mitigating Numerical
   Sources of Nondeterminism in LLM Inference": rounding differences from
   the hardware setup change answers, most of all for reasoning models;
   more precise arithmetic fixes much of it.
3. S. Masoudian, P. Shafaei, M. Swain, M. Schedl (Johannes Kepler
   University Linz, 2026), "What We Observe as LLM Behavior Can Be a
   Side-effect of Inference Backend": about 39% of the variation people see
   comes from the engine.

Full references are in the [README](../README.md#references).
