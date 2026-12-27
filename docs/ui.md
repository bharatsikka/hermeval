# The hermeval UI

The UI is a page in your browser that helps you describe an evaluation and
tells you, at every step, what is still missing and how to fix it. It writes
the same spec file the command line uses, so you can switch between the two
whenever you like.

It covers the whole evaluation: the engine, the model, the dataset, the
prompt, the settings and a checklist; then running it and comparing runs.

A new spec opens on **Start here**, which explains the steps, what
*hermetic* means and does not mean, why a run repeats its questions and how
to read a comparison (the same text as `hermeval guide`). The (i) beside the
**Hermetic** verdict says it in one sentence, and the Compare tab says which
columns to read first.

## Start it

Start your engine first (see the [README](../README.md#quick-start)),
then, in the folder with your model and dataset:

```sh
nix run github:bharatsikka/hermeval#ui
```

or, in a hermeval shell:

```sh
hermeval ui
```

Both edit `run.toml` in the current folder; name another spec to edit that
instead (`nix run github:bharatsikka/hermeval#ui -- my.toml`, or
`hermeval ui my.toml`). If it does not exist yet, the UI starts from a
template (the first 20 questions, and nothing it cannot know, such as how
you started the engine) and creates the file when you first save. A browser
window opens at `http://127.0.0.1:8765`.

The UI writes the spec as plain tables, so comments in a hand-written file
are not kept: before it first overwrites a file with comments, it copies it
to `run.toml.bak` and says so. A file that is not valid TOML is refused when
the UI starts, with the line at fault.

The UI is an optional part of hermeval, kept out of the default package to
keep that small. With Nix, `nix run github:bharatsikka/hermeval#ui` starts it
with nothing installed; everything after `--` goes to `hermeval ui`, for
example `-- my.toml --port 8800 --no-browser` (`-- --help` lists the
options). For a shell with the UI and the engines:

```sh
nix develop github:bharatsikka/hermeval#ui
```

With pip, install the extra from the repository (hermeval is not on PyPI
yet):

```sh
pip install "hermeval[ui] @ git+https://github.com/bharatsikka/hermeval#subdirectory=pkg/python"
```

On a remote machine, add `--no-browser` and forward the port over SSH:

```sh
ssh -L 8765:127.0.0.1:8765 user@machine
```

## The page

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-1-start-dark.png">
  <img alt="The UI when it first opens: the Start here tab" src="images/ui-1-start.png">
</picture>

A new spec opens on **Start here**: the steps, what *hermetic* means and
does not mean, why a run repeats its questions, and how to read a
comparison (the same text as `hermeval guide` on the command line). An
existing spec opens on its Engine tab.

- **On the left** is the spec file's path, a status box, and two buttons.
  **Save and check** writes the file and runs every check. **Check again**
  reruns the checks without changing the file, for example after you have
  started the engine.
- **Steps** lists each part of the spec with its state: *ok*, *to review*
  or *to fix*.
- **The tabs** are the parts of the spec, in the order to fill them in,
  after Start here.

Every field has an **(i)** beside its label: rest the pointer on it (or
move to it with the keyboard) for what the field means and why it matters.
The buttons explain themselves the same way, and in the Compare tab each
column heading of the report explains its measure.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-13-tooltip-dark.png">
  <img alt="A tooltip explaining the Temperature field" src="images/ui-13-tooltip.png">
</picture>

The status box always tells you where you stand:

| Status | Meaning |
|---|---|
| New spec | The file does not exist yet; Save and check creates it. |
| Unsaved changes | You changed something; save to check it. |
| Not ready to run | Something stops the run. The checklist says what. |
| Ready to run: declared, or verified | The run would work; the status names what it needs for the next level (see [the levels](outputs.md#hermetic)). |
| Hermetic | Everything the hermetic level needs is pinned and checked; the run stays hermetic if its repeats give identical answers. It also says how many items are left to review. |

## 1. Engine

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-2-engine-dark.png">
  <img alt="The Engine tab" src="images/ui-2-engine.png">
</picture>

Choose the engine and enter the address it listens on. The version and the
options you started it with are recorded with every run, so that someone
else can start it the same way.

Below the form are the checks for this step: whether the engine answers,
whether it serves the model you named, whether the options you entered agree
with what the engine reports about how it was started (llama.cpp, vLLM and
SGLang report some or all of them; see
[engine configuration](outputs.md#engine-configuration)), and whether you are
in a pinned environment.

## 2. Model

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-3-model-dark.png">
  <img alt="The Model tab" src="images/ui-3-model.png">
</picture>

Enter the name the engine serves the model under. The hash is what pins the
model: hermeval asks the engine which weights it loaded and compares their
hash with the one here, so a run cannot quietly use a different model.

You do not have to work the hash out yourself. Either press **Hash the
model** after entering the file's path, or let the checklist offer you the
hash of what the engine has loaded (see "Fill them in" below).

## 3. Dataset

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-4-dataset-dark.png">
  <img alt="The Dataset tab" src="images/ui-4-dataset.png">
</picture>

**Where is your dataset?** chooses how the questions get there, and shows
only that choice's fields:

- **A file I already have** (downloaded, made yourself, or copied to a
  machine with no network): give its path in **Dataset file (path)**,
  relative to the spec file's folder (`questions.jsonl`) or absolute
  (`/data/gsm8k/test.jsonl`), in JSON Lines, JSON, Parquet or CSV ([the
  formats](outputs.md#the-dataset)). The line under the field shows where
  the path points and whether the file is there; **Format** overrides the
  file's extension.
- **Download it from the Hugging Face Hub:** give the repository
  (`openai/gsm8k`), the commit (from the dataset's history; a branch name is
  refused, since it can move), the configuration if it has several, and the
  split. **Download it** saves one JSON Lines file next to the spec and
  fills in its path, both hashes and **Where the file came from**; check the
  dataset's licence on its card.

The preview (**First items**, under the hashes) shows the first questions, so you can see at once
whether the question and answer fields are the right ones (for multiple
choice, the choices too). **Hash the file** pins the dataset twice: the
**File hash** (its bytes) and the **Content hash** (its rows, whatever the
format). The content decides: the same rows in another file are accepted,
other rows stop the run. To run on other rows anyway, tick **Allow other
data than the pinned content** on the Run tab; the run is then marked not
comparable. hermeval never downloads a dataset during a run ([datasets and
offline use](offline.md)).

## 4. Task

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-14-task-dark.png">
  <img alt="The Task tab" src="images/ui-14-task.png">
</picture>

How each answer is scored. **Scoring method** chooses between reading a
number (the default), comparing text (exact match, a pattern, or graded by
token F1, ROUGE-L or BLEU, with **Right from** as the threshold), the
letter of a choice, or multiple choice by probability, where nothing is
generated and each choice is scored by how probable the model finds it.
The fields below the method apply to some methods only; each one's (i)
says which. Multiple choice by probability needs vLLM, SGLang or the
transformers reference engine, and the
prompt sent as text (**Who applies the model's chat template** on the
Prompt tab: nobody, or hermeval); on another engine the tab's checklist
says why it cannot run.

**Or a task file of lm-evaluation-harness** takes the task from the
harness's YAML file instead: its prompt, choices, reference and metric.
Its hash pins it, as for the dataset. What the harness does that hermeval
does not (its Python functions, few-shot examples, other metrics) is
refused on this tab with the reason. See [Tasks](outputs.md#tasks).

The Dataset tab has the dataset's **Licence**: the checklist warns when it
is missing or does not allow commercial use.

## 5. Prompt

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-5-prompt-dark.png">
  <img alt="The Prompt tab" src="images/ui-5-prompt.png">
</picture>

Write the system message and the template each question is put into. The
preview shows the messages for your first question. **Show what the model
receives** asks the engine for the final text, with the model's own chat
markers, and the number of tokens. (llama.cpp can show this; Ollama and
SGLang cannot.)

**Who applies the model's chat template** chooses whether the engine wraps
each question in the model's own format, or hermeval does it and sends the
finished text, as the published studies do, or nobody does (the text is
sent as it is, for a base model or a harness task). On llama.cpp and Ollama both
ways gave exactly the same answers; see
[who applies the chat template](outputs.md#who-applies-the-chat-template).
In the second case, **Show what the model receives** shows hermeval's own
rendering.

## 6. Settings

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-6-settings-dark.png">
  <img alt="The Settings tab" src="images/ui-6-settings.png">
</picture>

How answers are generated and how many times the run is repeated. Repeats
are what show whether the same inputs give the same answers. The two
checkboxes are the settings that make llama.cpp and Ollama repeat their
answers; the checks below tell you if the one for your engine is missing
(for vLLM, which has no such setting per request, they tell you to start it
with `--no-enable-prefix-caching`). The context length is checked against the
one llama.cpp, vLLM or SGLang reports: a smaller one than declared stops the
run.

**Record token probabilities** stores, with each answer, how probable each
token was. That is what lets two runs be compared token by token; see
[what the report measures](outputs.md). On llama.cpp and Ollama it makes
generation far slower (about 19 times, measured on llama.cpp), and the
checklist says so under *speed*: for a long run, record them on a few
questions instead. **Seeds** repeats the whole run once for each seed you
list.

## 7. Checklist

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-7-checklist-review-dark.png">
  <img alt="The checklist: four level cards, with what the next level needs" src="images/ui-7-checklist-review.png">
</picture>

Everything the run depends on, arranged by the level it counts towards. At
the top, a card for each level, **Declared**, **Verified**, **Hermetic** and
**Reproduced**, shows where the run stands: green when the level is
reached, yellow for the next level with how many items it still needs, red
when something stops the run, grey for levels further on. Click a card to
jump to its section.

Below the cards, each level lists what it needs. Items that need attention
are shown in full and say **what to do**; items already in order are small
green chips (*declared* beside one means the checklist took it from the
spec, because the engine does not report it). The next level's section is
open; reached ones fold away. *Reproduced* cannot be awarded here: it needs
the same spec run hermetically by another installation, compared in
Compare or with `hermeval report`.

Many fixes are a value hermeval has already observed: the hash of your
dataset, of the weights the engine loaded, of the rendered prompts. **Fill
them in**, on the left, puts all of those into the spec, saves it and checks
again. Suggested settings (two repeats, a cache turned off) change what is
measured, so they have a button of their own, **Apply the settings**. Neither
overwrites a pin that no longer matches, such as a changed prompt: the
checklist says what changed, and you set the new value yourself (or with
`hermeval pin --accept`):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-8-checklist-hermetic-dark.png">
  <img alt="The checklist after Fill them in: declared and verified reached, hermetic next" src="images/ui-8-checklist-hermetic.png">
</picture>

When something stops the run, *Declared* turns red, and its section opens
on the item marked *to fix*, which tells you how. Here the engine is not
running:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-12-blocked-dark.png">
  <img alt="The checklist when the engine is not running" src="images/ui-12-blocked.png">
</picture>

## 8. Run

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-10-run-dark.png">
  <img alt="The Run tab after a finished run" src="images/ui-10-run.png">
</picture>

**Run** starts the saved spec against the engine. It checks the spec first
and will not start while the checklist has an item to fix. While it runs,
the tab shows how many answers are stored, how many were right so far, the
time taken and roughly how long is left, and the last answer.

**Stop** stops after the answers already asked for. Every answer is stored
as it arrives, so nothing is lost: pressing **Run** again continues where
it stopped, as `hermeval run` does on the command line. The results go to
the **Results folder** (next to the spec unless you change it).

A stopped run continues only on the setup that started it (the same hermeval
revision and environment, engine configuration, weights and GPUs), so that every answer in it comes from what its manifest records.
If they differ, the run says which and does not start. Tick **Continue a run started on another setup**
to continue anyway; the run's manifest then
records it (`resumed_anyway`). Or choose another results folder to start
afresh.

When the run finishes, the tab shows its score, interval and timing, and
**Compare this run** opens the Compare tab with it.

## 9. Suite

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-15-suite-dark.png">
  <img alt="The Suite tab showing the parity runs' results: GSM8K, ARC-Challenge, MMLU, Winogrande and TruthfulQA MC1 and MC2, every benchmark hermetic" src="images/ui-15-suite.png">
</picture>

**Suite** runs hermeval's core suite (core-1.1: GSM8K, ARC-Challenge, MMLU,
Winogrande and TruthfulQA MC1 and MC2, as lm-evaluation-harness defines
them; see [The core suite](suite.md)) against
the engine and model of the saved spec, as `hermeval suite core` does with
it as the engine spec. Nothing else needs filling in: the suite takes the
spec's endpoint, engine, model, settings and hardware, and each task's own
prompt, stop strings and token limit.

- **Data folder:** the suite's data, as `hermeval suite fetch core` writes
  it, a copy of the Hub's layout, or a Hugging Face cache. **Check the
  data** checks it against the suite's lock with no network and lists any
  split that is missing or holds other data; **Fetch missing** downloads
  what is missing (it needs a network).
- **Benchmarks:** only the chosen ones run, and only their data is needed.
  All but GSM8K are scored by answer probability, which llama.cpp and
  Ollama cannot give; with those engines, choose GSM8K only. The suite checks one
  task of each benchmark before it runs anything, and says so if the engine
  cannot run one.
- **Questions per task** (0 for all), **Repeats** (0 keeps the spec's) and
  **Seconds per answer, at most** (the command line's `--timeout`).
- **Run the suite** writes one spec per task in the **Results folder**, then
  runs every task, showing which task of how many and its answers so far.
  **Stop** stops after the answers already asked for; **Run the suite**
  again continues. When it finishes, the tab shows one score per benchmark,
  with its interval, level and whether it is comparable. Opened later, the
  tab shows the last run saved in the results folder (its `summary.json`).
  The tab runs the default version, core-1.1: when the saved run is another
  version's (core-1.0, from hermeval 0.7), it says so, since running here
  would add core-1.1's tasks and replace that summary. core-1.0 runs from
  the command line (`hermeval suite core ... --suite core-1.0`). The
  picture shows the parity runs' results
  ([core-1.0's](../experiments/parity-core/RESULTS.md) and
  [core-1.1's](../experiments/parity-core-1.1/RESULTS.md)), all six
  benchmarks on the reference engine, every one *hermetic* (the runs'
  per-benchmark summaries, combined into one results folder for the
  picture; the sidebar is the current spec's state, with no engine
  running). **Allow other
  data** and **Continue a run started on another setup**, on the Run tab,
  apply to the suite too.

One job runs at a time across the Run and Suite tabs: while the suite runs,
**Run** says so and does not start, and the other way round.

The steps on the left, the checklist and the other tabs describe the spec,
not the suite.

## 10. Compare

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-11-compare-dark.png">
  <img alt="The Compare tab: the report, and two runs' answers side by side" src="images/ui-11-compare.png">
</picture>

Choose a **baseline** and one or more runs to **compare with**. The tab
shows the same report as `hermeval report`: each run's score and
repeatability, timing, who answered, and each run against the baseline,
down to the token level. **Download JSON** and **Download CSV** save it for
other programs.

**Answers side by side** shows each question's answer in the baseline and
in one compared run. The highlighted part is where the two answers stop
being the same, with the token where they part when token probabilities
were recorded. Untick **Only answers that differ** to see every question.

## 11. Spec file

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/ui-9-spec-file-dark.png">
  <img alt="The Spec file tab" src="images/ui-9-spec-file.png">
</picture>

The file the form writes, and its hash. Two runs with the same spec hash
declared the same inputs. From here, run it:

```sh
hermeval run run.toml --out results
```

## Light and dark

The UI follows your system's light or dark setting when it opens. The
button at the top right switches between the two. (The screenshots in this
guide do the same: they follow your browser's setting.) This is the dark
theme:

<img alt="The UI in dark mode" src="images/ui-8-checklist-hermetic-dark.png">
