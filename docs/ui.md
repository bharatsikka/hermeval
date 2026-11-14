# The hermeval UI

The UI is a page in your browser that helps you describe an evaluation and
tells you, at every step, what is still missing and how to fix it. It writes
the same spec file the command line uses, so you can switch between the two
whenever you like.

It covers everything up to the run: the engine, the model, the dataset, the
prompt, the settings, and a checklist. Starting the run and comparing
results are done from the command line for now (`hermeval run`,
`hermeval report`).

## Start it

Start your engine first (see the [README](../README.md#run-an-evaluation)),
then, in the folder with your model and dataset:

```sh
hermeval ui run.toml
```

`run.toml` is the spec file to edit. If it does not exist yet, the UI starts
from a sensible template and creates the file when you first save. A browser
window opens at `http://127.0.0.1:8765`.

The UI is an optional part of hermeval. With Nix, use the shell that
includes it, or run it directly:

```sh
nix develop github:bharatsikka/hermeval#ui
```

```sh
nix run github:bharatsikka/hermeval#with-ui -- ui run.toml
```

With pip, install the extra: `pip install 'hermeval[ui]'`.

On a remote machine, add `--no-browser` and forward the port over SSH:

```sh
ssh -L 8765:127.0.0.1:8765 user@machine
```

## The page

![The UI when it first opens](images/ui-1-start.png)

- **On the left** is the spec file's path, a status box, and two buttons.
  **Save and check** writes the file and runs every check. **Check again**
  reruns the checks without changing the file, for example after you have
  started the engine.
- **Steps** lists each part of the spec with its state: *ok*, *to review*
  or *to fix*.
- **The tabs** are the parts of the spec, in the order to fill them in.

The status box always tells you where you stand:

| Status | Meaning |
|---|---|
| Unsaved changes | You changed something; save to check it. |
| Not ready to run | Something stops the run. The checklist says what. |
| Ready to run, not hermetic | The run would work, but something is not pinned. |
| Hermetic | The dataset and the weights are pinned, and the engine loaded those weights. |

## 1. Engine

![The Engine tab](images/ui-2-engine.png)

Choose the engine and enter the address it listens on. The version and the
options you started it with are recorded with every run, so that someone
else can start it the same way.

Below the form are the checks for this step: whether the engine answers,
whether it serves the model you named, and whether you are in a pinned
environment.

## 2. Model

![The Model tab](images/ui-3-model.png)

Enter the name the engine serves the model under. The hash is what pins the
model: hermeval asks the engine which weights it loaded and compares their
hash with the one here, so a run cannot quietly use a different model.

You do not have to work the hash out yourself. Either press **Hash the
model** after entering the file's path, or let the checklist offer you the
hash of what the engine has loaded (see "Fill them in" below).

## 3. Dataset

![The Dataset tab](images/ui-4-dataset.png)

Point to your questions file. The preview shows the first items, so you can
see at once whether the question and answer fields are the right ones.
**Hash the file** pins the dataset.

## 4. Prompt

![The Prompt tab](images/ui-5-prompt.png)

Write the system message and the template each question is put into. The
preview shows the messages for your first question. **Show what the model
receives** asks the engine for the final text, with the model's own chat
markers, and the number of tokens. (llama.cpp can show this; Ollama and
SGLang cannot.)

## 5. Settings

![The Settings tab](images/ui-6-settings.png)

How answers are generated and how many times the run is repeated. Repeats
are what show whether the same inputs give the same answers. The two
checkboxes are the settings that make llama.cpp and Ollama repeat their
answers; the checks below tell you if the one for your engine is missing.

## 6. Checklist

![The checklist with items to review](images/ui-7-checklist-review.png)

Everything the run depends on, in the order to fix it. Each item that needs
attention says **what to do**.

Many fixes are a value hermeval has already observed: the hash of your
dataset, of the weights the engine loaded, of the rendered prompts. **Fill
them in**, on the left, puts all of those into the spec, saves it and checks
again:

![The checklist when the spec is hermetic](images/ui-8-checklist-hermetic.png)

When something stops the run, the item is marked *to fix* and tells you how.
Here the engine is not running:

![The checklist when the engine is not running](images/ui-10-blocked.png)

## 7. Spec file

![The Spec file tab](images/ui-9-spec-file.png)

The file the form writes, and its hash. Two runs with the same spec hash
declared the same inputs. From here, run it:

```sh
hermeval run run.toml --out results
```

## Light and dark

The UI follows your system's light or dark setting when it opens. The
button at the top right switches between the two.

![The UI in dark mode](images/ui-11-dark.png)
