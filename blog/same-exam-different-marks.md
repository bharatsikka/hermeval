---
myst:
  html_meta:
    description: "The same AI model on the same benchmark can score differently depending on the program that runs it and settings nobody wrote down. Why that happens, and what it takes to trust a score."
    property=og:type: "article"
    property=og:title: "Same student, same exam, different marks"
    property=og:description: "Why a score for an AI model tells you less than you think, and what it takes to trust one."
    property=og:url: "https://bharatsikka.github.io/hermeval/blog/same-exam-different-marks.html"
    property=og:image: "https://bharatsikka.github.io/hermeval/_images/01-numbers.png"
    property=og:site_name: "hermeval"
    name=twitter:card: "summary_large_image"
    name=twitter:title: "Same student, same exam, different marks"
    name=twitter:description: "Why a score for an AI model tells you less than you think, and what it takes to trust one."
    name=twitter:image: "https://bharatsikka.github.io/hermeval/_images/01-numbers.png"
    name=author: "Bharat Sikka"
---

# Same student, same exam, different marks

*Why a score for an AI model tells you less than you think, and what it
takes to trust one.*

1 January 2027 · Bharat Sikka

---

Picture a student who sits the same exam twice, a week apart. Same paper,
same questions, same student. The first time they score 72. The second
time, 61.

Nothing about the student changed. What changed was the room: a different
invigilator, a clock that ran a little fast, a rule about scratch paper
that someone quietly relaxed. You would stop trusting that mark to tell
you anything about the student. You might also start wondering how many
other marks you had believed without asking where the exam was held.

This is, almost exactly, what happens with AI models today.

![Three numbers: a model's score moved 16.6 points between five inference engines; only 1 in 3 papers said which engine they used; 91% of answers were worded differently across ten identical runs](images/01-numbers.png)

## How we decide one AI is "better"

Every few weeks a new AI model arrives with a headline claim: it beats the
last one at maths, at reasoning, at general knowledge. Those claims rest on
**benchmarks**: fixed sets of questions with known answers. School maths
word problems. Science quiz questions. Multiple choice across fifty-seven
subjects, from law to astronomy. The model answers every question, the
right answers are counted, and out comes a number: 72%.

That number travels. It ends up on leaderboards, in research papers, in
announcements, in the slide someone shows to decide which model a company
will build on. A two-point lead can decide all of that.

So it matters a great deal whether the 72 means what it appears to mean.

## The exam room nobody writes down

An AI model, on its own, is a very large file of numbers. It cannot answer
anything. To ask it a question you need a program that loads the file and
runs it, called an inference engine. There are dozens of popular ones and
hundreds in total, and they are not alike. Each makes its own small
decisions: how to round numbers, how to wrap your question before the
model sees it, which settings to switch on when you did not say.

Researchers have started measuring how much this matters, and the answers
are uncomfortable:

- **The program alone can move the score by double digits.** A 2026 study
  ran the same models, with the same questions and the same settings, on
  five different engines. Scores moved by up to 16.6 percentage points,
  and some models swapped places in the ranking. Most of that gap came from
  settings one engine applied on its own, which nobody had asked for.
- **Most papers don't say which program they used.** Of the papers in that
  study that ran models themselves and shared no code, only about a third
  named the engine. The exam room wasn't recorded at all.

In our own tests we found something even stranger. We gave two popular
engines the same 500 school maths questions ten times over, *with nothing
changed*: same model, same questions, same machine. Between 78% and 91% of
the answers came out worded differently in at least one of the ten runs.
The engines have a switch that makes them consistent, and with it on, all
ten runs came out identical to the letter. But the switch is off by
default, and most people never touch it.

![Bar chart: with default settings, 78.4% to 90.8% of answers were worded differently across ten identical runs on vLLM and SGLang; with the deterministic mode on, 0%](images/01-answers-changed.png)

Here is the part we find most interesting: **the overall score barely
moved.** On one engine, the larger model scored 90.2%, within one and a half
points of every other setup we ran it on. Yet underneath that steady number, 421 of the 500 answers
were worded differently in some run, and 30 questions were right in one run
and wrong in another. The headline number looked stable. The answers
underneath it were not.

![500 squares, one per question: with default settings, 79 answers stayed the same, 391 were reworded and 30 flipped between right and wrong; with the deterministic mode on, all 500 stayed the same](images/01-ten-runs.png)

## Why this isn't just a nerd problem

If you use AI at work, choose between models, or read the announcements,
you are relying on these numbers. When the gap between two models is a
point or two, that gap may come from the exam room, not the student. And
when no one wrote the room down, there is no way to tell which.

It is also a question of trust more broadly. Science works because an
experiment can be repeated by someone else and checked. A result that only
holds on one person's computer, with settings nobody recorded, is closer to
an anecdote than a measurement.

## Sealing the room

Software engineers solved a version of this problem years ago. When they
build a program, the strictest build systems are called *hermetic*:
sealed, so that nothing outside the recipe can sneak in and change the
result. Build it today or next year, on your laptop or mine, and you get
the same thing.

We wondered: what would a hermetic AI exam look like?

That question became **hermeval**, a free, open-source tool that treats an
AI evaluation like a careful experiment. In plain terms, it does three
things:

1. **It writes everything down.** Which model, which program, which
   version, which questions, every setting, even the computer it ran on.
2. **It checks instead of trusting.** Before the first question, it asks
   the running program which model it actually loaded and compares a
   fingerprint of it with the one you wrote down, a bit like checking the
   seal on an envelope. It does the same for the questions and for the
   exact text the model will see. If anything is off, it stops and says
   what.
3. **It repeats the exam.** It runs everything twice and checks that the
   answers match. If they don't, it tells you that too.

![hermeval's checklist in the browser: four cards for the four levels, each saying what the next level needs and how to fix it](../docs/images/ui-7-checklist-review.png)

*hermeval's checklist. Anything missing comes with the line that fixes it.*

Every result then comes with an honest label for how sealed the room was:
everything was written down; the key facts were checked; the whole run was
sealed and repeatable; or a second computer produced the very same answers,
letter for letter.

![The four levels as a staircase: declared, verified, hermetic, reproduced](images/01-levels.png)

None of these labels says a score is *good*. They say something more
modest and more useful: **we know exactly what produced it.**

## Does a sealed exam give the usual answers?

It should, or it is not much use. So we ran hermeval against the
best-known benchmark tool in the field, on five well-known benchmarks
covering more than eighteen thousand questions, with the same small model
on the same program, and compared them answer by answer. They agreed on
every single question. Where the tools compare the model's confidence in
each multiple-choice option, the numbers were not just close but the same,
down to the last digit or a rounding hair from it. And every run, repeated,
came out the same.

![Paired bars for six benchmarks: lm-evaluation-harness and hermeval give the same score on each, from 25.46% on TruthfulQA MC1 to 56.43% on Winogrande](images/01-parity.png)

That is the point of all this: not a different score, but the same score,
with its receipts.

## What's next

In the next posts we'll open up the exam room properly: the hidden setting
that quietly cost one model points, why "same score" can hide "different
answers", and what it takes to get two different computers to agree
letter for letter.

If you want to look around in the meantime, hermeval is free and open
source. There's a [plain-language explainer](../docs/explained.md)
written for people with no programming background, the
[overview](../README.md) for everyone else, and the source on
[GitHub](https://github.com/bharatsikka/hermeval).

*The next time you see an AI model beat another by two points, ask the
question this post is really about: which room was the exam held in?*

---

**Sources**

- Pape et al. (2026), on how the inference engine changes benchmark scores
  (the 16.6-point spread, and how often papers name their engine); see
  [the background](../docs/background.md#references).
- hermeval's [GPU experiments](../experiments/feasibility/GPU-RESULTS.md)
  (RTX 4090, 500 school maths questions): the 78–91% of answers worded
  differently across ten runs, and the identical repeats in deterministic
  mode.
- hermeval's parity results against lm-evaluation-harness:
  [GSM8K, ARC-Challenge and MMLU](../experiments/parity-core/RESULTS.md),
  and [Winogrande and TruthfulQA](../experiments/parity-core-1.1/RESULTS.md).
