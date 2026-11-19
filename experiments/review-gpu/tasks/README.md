# lm-evaluation-harness task files

`mmlu_elementary_mathematics.yaml` and the `_default_template_yaml` it
includes are copied unchanged from lm-evaluation-harness 0.4.13
(`lm_eval/tasks/mmlu/default/`), by EleutherAI, under the MIT licence:
see [LICENSE-lm-evaluation-harness](LICENSE-lm-evaluation-harness),
the harness's licence as shipped with that version.

E9 uses them as the task (`[local] task_path`), so hermeval runs the
benchmark as the harness defines it. Their hash, over both files, is in
`pins.json` (`tasks`).
