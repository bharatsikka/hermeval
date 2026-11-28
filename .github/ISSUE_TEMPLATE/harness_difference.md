---
name: A result that differs from lm-evaluation-harness
about: hermeval and lm-evaluation-harness disagree on the same task, model and engine
labels: parity
---

**The task, model and engine**
<!-- The harness task (or `hermeval suite core` task), the model and its
revision, the engine and its version, and how it was started. -->

**Both tools' versions and commands**
- `hermeval --version`:
- lm-evaluation-harness version, and the full `lm_eval` command (its
  `--model` and `--model_args`):
- The hermeval spec (remove any secrets):

**`hermeval parity` output**
<!-- `hermeval parity RUN SAMPLES` (with `--metric` if you used one), and
`--json` if you can. See docs/parity.md. -->

**A question where they differ**
<!-- Its doc_id, both tools' answers or picks, and, if you have them, the
harness's `prompt_hash` and hermeval's `prompt.text_sha256` for it. -->
