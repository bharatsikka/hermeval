# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The task: what a run asks and how its answers are scored.

A task says, for each dataset item, what the question is (the text put into
`[prompt] template`), what the choices are (for multiple choice), what the
reference answer is, and how an answer is scored. It comes from one of two
places:

- the spec itself: `[scoring]` names the method and the dataset's fields;
- a task file of lm-evaluation-harness (`[task]` with `local.task_path`):
  its `doc_to_text`, `doc_to_choice`, `doc_to_target`, metrics and filters,
  for the subset of its features listed in `HARNESS_KEYS` below. Anything
  else in the file is refused with the reason, never ignored silently.

lm-evaluation-harness is MIT-licensed (EleutherAI). hermeval does not import
it: it reads the task's YAML file and renders its Jinja templates the way the
harness does, in Jinja's sandbox.
"""

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hermeval import scoring
from hermeval.spec import sha256_file, sha256_text


class TaskError(ValueError):
    """A task hermeval cannot run as declared, with the reason."""


@dataclass
class Task:
    method: str
    source: str = "spec"  # or "lm-evaluation-harness"
    question_field: str = "question"
    answer_field: str = "answer"
    # Multiple choice: the choices, from one field holding a list or from
    # several fields, and the labels the model writes.
    choices_field: str | None = None
    choice_fields: list[str] | None = None
    labels: list[str] = field(default_factory=lambda: list(scoring.LETTERS))
    # choice_logprob: what is scored after the question, and what separates
    # the two (lm-evaluation-harness: a space).
    continuation: str = "text"  # or "label"
    target_delimiter: str = " "
    # Text methods.
    steps: list[str] = field(default_factory=list)
    ignore: list[str] = field(default_factory=list)
    pattern: str | None = None
    match: str = "last"
    # What the harness's filters do to the answer alone (not the
    # reference) before it is compared: "strip", "lower", "lstrip".
    response_steps: list[str] = field(default_factory=list)
    threshold: float = 1.0
    # What the score and the tests are computed on (scoring.METRICS); None
    # for the method's default.
    metric: str | None = None
    # A harness task: its file, what it asks of generation, and what the
    # manifest records about it.
    harness: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        """`generate` (the model writes an answer) or `loglikelihood` (each
        choice is scored by its probability; nothing is generated)."""
        return "loglikelihood" if self.method == "choice_logprob" else "generate"

    @property
    def multiple_choice(self) -> bool:
        return self.method in scoring.CHOICE_METHODS

    def fields(self) -> list[str]:
        """The dataset fields every item must have (spec tasks only)."""
        if self.harness:
            return []
        found = [self.question_field, self.answer_field]
        if self.choices_field:
            found.append(self.choices_field)
        found += self.choice_fields or []
        return found

    # ---- per item

    def question(self, item: dict[str, Any]) -> str:
        if self.harness:
            return self.harness["text"](item)
        return str(item[self.question_field])

    def question_at(self, item: dict[str, Any], position: int) -> str:
        """The question as sent, for the item at `position` (from 0) in the
        dataset file: a harness task with few-shot examples puts them
        before it, drawn as the harness draws them for that position."""
        if self.harness and self.harness.get("context"):
            return self.harness["prompt"](item, position)
        return self.question(item)

    def choices(self, item: dict[str, Any]) -> list[str] | None:
        if not self.multiple_choice:
            return None
        if self.harness:
            return self.harness["choice"](item)
        if self.choices_field:
            value = item[self.choices_field]
            if not isinstance(value, list):
                raise TaskError(
                    f"the field '{self.choices_field}' must hold a list of choices, "
                    f"not {value!r}"
                )
            return [str(v) for v in value]
        return [str(item[name]) for name in self.choice_fields or []]

    def reference(self, item: dict[str, Any]) -> Any:
        if self.harness:
            return self.harness["target"](item)
        return item[self.answer_field]

    def answer_index(self, item: dict[str, Any]) -> int | None:
        """The right choice's index, for multiple choice."""
        choices = self.choices(item) or []
        target = self.reference(item)
        if self.harness and isinstance(target, str) and target in choices:
            return choices.index(target)
        return scoring.reference_index(target, choices, self.labels)

    @property
    def multiple_input(self) -> bool:
        """Each choice ends its own context, and the same continuation is
        scored after each (the harness's "multiple inputs": Winogrande)."""
        return bool(self.harness and self.harness.get("multiple_input"))

    def continuations(self, item: dict[str, Any]) -> list[str]:
        """choice_logprob: the text scored after the question, per choice."""
        choices = self.choices(item) or []
        if self.multiple_input:
            ending = str(self.harness["ending"](item))  # type: ignore[index]
            return [f"{self.target_delimiter}{ending}" for _ in choices]
        if self.continuation == "label":
            choices = self.labels[: len(choices)]
        return [f"{self.target_delimiter}{c}" for c in choices]

    def pairs(self, prompt: str, item: dict[str, Any]) -> list[tuple[str, str]]:
        """choice_logprob: each choice's context and the text scored after
        it. The context is the prompt, and for multiple inputs the prompt
        followed by the choice."""
        continuations = self.continuations(item)
        if self.multiple_input:
            choices = self.choices(item) or []
            return [
                (prompt + c, after)
                for c, after in zip(choices, continuations, strict=True)
            ]
        return [(prompt, after) for after in continuations]

    def scored_choices(self, item: dict[str, Any]) -> list[str]:
        """The texts whose length normalises acc_norm: the choices (or the
        labels) without the delimiter, as the harness counts them; for
        multiple inputs, each whole context (the harness's choices)."""
        if self.multiple_input:
            return list(self.harness["contexts"](item))  # type: ignore[index]
        choices = self.choices(item) or []
        return self.labels[: len(choices)] if self.continuation == "label" else choices

    def processed(
        self, item: dict[str, Any], logprobs: list[float], predicted: int
    ) -> dict[str, Any]:
        """A harness task's own score of an answer from its choices'
        log-probabilities (a reviewed port of its process_results): its
        `graded` value and, for TruthfulQA mc2, `correct` when the pick is a
        true answer. Empty when the task has none."""
        from hermeval import ports

        process = (self.harness or {}).get("process_results")
        if process is None:
            return {}
        found: dict[str, Any] = {"graded": float(process(item, logprobs))}
        if process is ports.truthfulqa_mc2:
            found["correct"] = ports.truthfulqa_mc2_pick(item, predicted)
        return found

    def score(self, text: str, item: dict[str, Any]) -> dict[str, Any]:
        """The verdict on a generated answer."""
        answer = self.reference(item)
        if self.method in scoring.METHODS:
            return scoring.METHODS[self.method](text, str(answer))
        if self.method == "multiple_choice":
            choices = self.choices(item) or []
            return scoring.judge_letter(text, answer, choices, self.labels)
        return scoring.judge_text(
            text,
            answer,
            self.method,
            self.steps,
            self.ignore,
            self.pattern,
            self.match,
            self.threshold,
            self.response_steps,
        )

    def describe(self) -> dict[str, Any]:
        """What the manifest records about the task."""
        found: dict[str, Any] = {
            "source": self.source,
            "method": self.method,
            "kind": self.kind,
            "metric": self.metric or scoring.default_metric(self.method),
        }
        if self.harness:
            found.update(
                {
                    k: v
                    for k, v in self.harness.items()
                    if k
                    not in (
                        "text",
                        "choice",
                        "target",
                        "context",
                        "prompt",
                        "fewshot_docs",
                        "contexts",
                        "ending",
                        "process_results",
                    )
                }
            )
        if self.notes:
            found["notes"] = list(self.notes)
        return found


def suggested_method(spec: dict[str, Any]) -> str | None:
    """A better scoring method than the default for this dataset, when
    `[scoring]` names none: `gsm8k` for GSM8K (by the dataset's name), which
    reads the number after `####` or in `\\boxed{}` before falling back to
    the last number. The default itself stays `last_number`, so that a spec
    written before keeps its meaning under the same hash."""
    if (spec.get("scoring") or {}).get("method") or "task" in spec:
        return None
    name = str((spec.get("dataset") or {}).get("name", "")).lower()
    return "gsm8k" if "gsm8k" in name else None


def from_spec(spec: dict[str, Any], spec_path: Path | None = None) -> Task:
    """The task a spec declares. Raises TaskError when it cannot be run."""
    if "task" in spec:
        if spec_path is None:
            raise TaskError("a [task] needs the spec's path to find local.task_path")
        return from_harness(spec, spec_path)
    table = spec.get("scoring", {})
    method = table.get("method", "last_number")
    steps = table.get("normalise")
    if steps is None:
        steps = (
            scoring.SQUAD if method in ("token_f1", "rouge_l", "bleu") else ["strip"]
        )
    task = Task(
        method=method,
        question_field=table.get("question_field", "question"),
        answer_field=table.get("answer_field", "answer"),
        choices_field=table.get("choices_field"),
        choice_fields=_listed(table.get("choice_fields")),
        labels=_listed(table.get("labels")) or list(scoring.LETTERS),
        continuation=table.get("choice_continuation", "text"),
        target_delimiter=table.get("target_delimiter", " "),
        steps=_listed(steps) or [],
        ignore=_listed(table.get("ignore")) or [],
        pattern=table.get("pattern"),
        match=table.get("match", "last"),
        threshold=float(table.get("threshold", 1.0)),
        metric=table.get("metric"),
    )
    if task.multiple_choice and not (task.choices_field or task.choice_fields):
        raise TaskError(
            f'scoring.method "{method}" needs the choices: set [scoring] '
            "choices_field (a field holding a list) or choice_fields (one field "
            "per choice)"
        )
    return task


def _listed(value: Any) -> list[str] | None:
    if value is None:
        return None
    return [value] if isinstance(value, str) else list(value)


# ---- lm-evaluation-harness task files

# Keys of a harness task file hermeval understands. Every other key is
# refused, so that nothing in the file is silently left out.
HARNESS_KEYS = {
    # Names and grouping: recorded.
    "task", "task_alias", "tag", "group", "metadata",
    # Where the harness gets the dataset: recorded, and compared with
    # [dataset] (hermeval reads the local JSONL file the spec pins).
    "dataset_path", "dataset_name", "dataset_kwargs",
    "training_split", "validation_split", "test_split", "fewshot_split",
    # Few-shot examples, drawn from local.fewshot_path (see num_fewshot).
    "fewshot_config", "num_fewshot", "fewshot_delimiter",
    # The prompt and the answer.
    "description", "doc_to_text", "doc_to_target", "doc_to_choice",
    "target_delimiter", "output_type",
    # Scoring.
    "metric_list", "filter_list", "generation_kwargs", "repeats",
    # Decontamination: not used in scoring.
    "should_decontaminate", "doc_to_decontamination_query",
    "include",
    # Python: only through a reviewed port (`hermeval.ports`).
    "process_results",
}  # fmt: skip

# The keys whose `!function` hermeval can replace with a reviewed port.
_PORTABLE = ("doc_to_text", "doc_to_target", "doc_to_choice", "process_results")

_OUTPUT_TYPES = {"multiple_choice": "choice_logprob", "generate_until": "exact_match"}
_MC_METRICS = {"acc", "acc_norm"}
_FILTERS = {"regex", "take_first", "lowercase", "uppercase", "remove_whitespace"}


class _Function:
    """A `!function` in a task file: Python code, which hermeval never runs
    (it runs a reviewed port instead, `hermeval.ports`, for the file the port
    was reviewed against). `directory`: the folder of the task file that
    names it, where the harness looks for the module."""

    def __init__(self, name: str, directory: Path):
        self.name = name
        self.directory = directory


def _load_yaml(path: Path) -> dict[str, Any]:
    import yaml

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor(
        "!function",
        lambda loader, node: _Function(loader.construct_scalar(node), path.parent),
    )
    try:
        loaded = yaml.load(path.read_text(encoding="utf-8"), Loader=Loader)
    except yaml.YAMLError as error:
        raise TaskError(f"{path} is not valid YAML: {error}") from None
    if not isinstance(loaded, dict):
        raise TaskError(f"{path} is not a task file (a YAML mapping)")
    return loaded


def harness_files(path: Path) -> tuple[dict[str, Any], list[Path]]:
    """A task file merged with the files it includes (the including file's
    keys win, as in the harness), and every file read, in order."""
    if not path.is_file():
        raise TaskError(f"local.task_path: {path} does not exist")
    config = _load_yaml(path)
    files = [path]
    included = config.pop("include", None)
    if included is not None:
        names = [included] if isinstance(included, str) else included
        merged: dict[str, Any] = {}
        for name in names:
            if not isinstance(name, str):
                raise TaskError(f"{path}: include must name a file, not {name!r}")
            sub = (path.parent / name).resolve()
            if sub in files:
                raise TaskError(f"{path}: includes {sub} twice, or in a loop")
            base, more = harness_files(sub)
            merged.update(base)
            files += more
        config = {**merged, **config}
    return config, files


def harness_sha256(files: list[Path]) -> str:
    """The hash that pins a task: the file's own sha256, or for a task that
    includes other files, one hash over each file's name and hash in the
    order they are read."""
    if len(files) == 1:
        return sha256_file(files[0])
    return sha256_text("\n".join(f"{p.name}\t{sha256_file(p)}" for p in files))


def task_sha256(path: Path) -> str:
    """`[task] sha256` for a harness task file: its own hash, or one over it,
    the files it includes and the Python its ported functions follow."""
    config, files = harness_files(path)
    _ports(config, files, path)
    return harness_sha256(files)


def _ports(config: dict[str, Any], files: list[Path], path: Path) -> list[str]:
    """Each `!function` in the task, replaced by its reviewed port
    (`hermeval.ports`), in place. The module each names is added to `files`,
    so the task's hash pins the Python the port was reviewed against. A
    function with no port, or a module that differs from the one reviewed,
    is refused: hermeval never runs the harness's Python."""
    from hermeval import ports

    used = []
    for key, value in list(config.items()):
        if not isinstance(value, _Function):
            continue
        if key not in _PORTABLE:
            raise TaskError(
                f"{path.name} runs Python from the harness ({key}: !function), "
                "which hermeval does not run"
            )
        module, _, function = value.name.rpartition(".")
        source = (value.directory / f"{module}.py").resolve()
        if not module or not source.is_file():
            raise TaskError(
                f"{path.name}: {key} names {value.name}, and {source.name} is not "
                "beside the task file"
            )
        digest = sha256_file(source)
        port = ports.find(value.name, digest)
        if port is None:
            raise TaskError(
                f"{path.name} runs Python from the harness ({key}: !function "
                f"{value.name}), which hermeval does not run. It runs reviewed "
                "ports of a few functions instead, each for the file it was "
                f"reviewed against, and has none for {source.name} with sha256 "
                f"{digest}. Prepare the dataset into the JSONL file yourself and "
                "use a task file without it, or a spec task ([scoring])"
            )
        if key == "process_results" and port.function is not ports.truthfulqa_mc2:
            raise TaskError(f"{path.name}: {value.name} is not a process_results")
        config[key] = port
        if source not in files:
            files.append(source)
        used.append(port.name)
    return used


def _environment():
    """Jinja as lm-evaluation-harness configures it (undefined names are
    errors, trailing newlines kept, a `regex_replace` filter), in the
    sandbox, because a task file is someone else's code."""
    from jinja2 import StrictUndefined
    from jinja2.sandbox import ImmutableSandboxedEnvironment

    environment = ImmutableSandboxedEnvironment(
        undefined=StrictUndefined, keep_trailing_newline=True
    )
    environment.filters["regex_replace"] = lambda text, find, replace="": re.sub(
        find, replace, text
    )
    return environment


def _template(environment, source: str, what: str):
    from jinja2.exceptions import TemplateError

    try:
        compiled = environment.from_string(source)
    except TemplateError as error:
        raise TaskError(f"{what} is not a valid template: {error}") from None

    def render(item: dict[str, Any]) -> str:
        try:
            return compiled.render(**item)
        except TemplateError as error:
            raise TaskError(f"{what} failed on an item: {error}") from None

    return render


def from_harness(spec: dict[str, Any], spec_path: Path) -> Task:
    """The task an lm-evaluation-harness task file defines."""
    declared = spec["task"]
    source = declared.get("source", "lm-evaluation-harness")
    if source != "lm-evaluation-harness":
        raise TaskError(f'task.source "{source}" is not lm-evaluation-harness')
    path_text = spec.get("local", {}).get("task_path")
    if not path_text:
        raise TaskError("[task] needs local.task_path: the harness task file")
    path = (spec_path.parent / path_text).resolve()
    config, files = harness_files(path)
    ported = _ports(config, files, path)
    observed = harness_sha256(files)
    if declared.get("sha256") and declared["sha256"] != observed:
        raise TaskError(
            f"the task file has sha256 {observed}, the spec declares "
            f"{declared['sha256']}"
        )
    unknown = sorted(set(config) - HARNESS_KEYS)
    if unknown:
        raise TaskError(
            f"{path.name} uses {', '.join(unknown)}, which hermeval does not "
            "support yet"
        )
    output_type = config.get("output_type", "generate_until")
    if output_type not in _OUTPUT_TYPES:
        raise TaskError(
            f'output_type "{output_type}" is not supported yet; hermeval runs '
            "multiple_choice and generate_until"
        )
    shots = config.get("num_fewshot", 0) or 0
    wanted = declared.get("num_fewshot")
    num_fewshot = int(wanted if wanted is not None else shots)
    sampler_name = (config.get("fewshot_config") or {}).get("sampler", "default")
    if num_fewshot and sampler_name not in ("default", "first_n"):
        raise TaskError(
            f"{path.name}: fewshot_config sampler {sampler_name!r} is not supported; "
            'hermeval draws examples as the harness\'s "default" and "first_n" do'
        )
    if num_fewshot and (config.get("fewshot_config") or {}).get("samples"):
        raise TaskError(
            f"{path.name}: few-shot samples written in the task file are not "
            "supported; put them in local.fewshot_path"
        )
    if num_fewshot and not spec.get("local", {}).get("fewshot_path"):
        raise TaskError(
            f"{num_fewshot} examples before each question (num_fewshot) need "
            "local.fewshot_path: the harness's few-shot split "
            f"({config.get('fewshot_split') or config.get('training_split') or config.get('validation_split') or 'its training or validation split'}) "
            "as a JSONL file, in its order; or set [task] num_fewshot = 0 to run "
            "it zero-shot, as `lm_eval --num_fewshot 0` does"
        )
    if (config.get("repeats") or 1) != 1:
        raise TaskError(
            f"{path.name} sets repeats = {config['repeats']}; use "
            "[determinism] repeats instead"
        )

    from hermeval import ports

    environment = _environment()
    for key in ("doc_to_text", "doc_to_target"):
        if key not in config:
            raise TaskError(f"{path.name} has no {key}")

    def field_or_template(key: str, source: dict | None = None):
        value = (config if source is None else source)[key]
        if isinstance(value, ports.Port):
            # A reviewed port of the harness's function, called on the row.
            return value.function
        if isinstance(value, int) and not isinstance(value, bool):
            return lambda item: value
        if not isinstance(value, str):
            raise TaskError(f"{key} must be text or a whole number, not {value!r}")
        render = _template(environment, value, key)

        def get(item: dict[str, Any]) -> Any:
            # A plain field name, as the harness reads it, else a template.
            return item[value] if value in item else render(item)

        return get

    text_of = field_or_template("doc_to_text")
    description = config.get("description") or ""
    describe = _template(environment, description, "description")

    def text(item: dict[str, Any]) -> str:
        return describe(item) + str(text_of(item))

    has_choices = "doc_to_choice" in config

    def target_from(raw_target):
        def target(item: dict[str, Any]) -> Any:
            value = raw_target(item)
            if isinstance(value, str):
                stripped = value.strip()
                if stripped.isdigit() and has_choices:
                    return int(stripped)
                if stripped.startswith("[") and stripped.endswith("]"):
                    try:
                        return ast.literal_eval(stripped)
                    except (ValueError, SyntaxError):
                        return value
            return value

        return target

    target = target_from(field_or_template("doc_to_target"))

    choice = None
    if output_type == "multiple_choice":
        if not has_choices:
            raise TaskError(f"{path.name}: a multiple_choice task needs doc_to_choice")
        choice = _choices(environment, config["doc_to_choice"])

    # The harness's "multiple inputs" (Winogrande): doc_to_text gives the
    # index of the right choice, each choice is a whole context, and the
    # same continuation (doc_to_target) is scored after each. hermeval puts
    # what the contexts share, up to a whole word, in the prompt, and the
    # rest of each in its choice: the text scored after each is the
    # harness's, character for character.
    text_port = config["doc_to_text"]
    multiple_input = isinstance(text_port, ports.Port) and text_port.multiple_input
    contexts = choice
    ending = None
    if multiple_input:
        if output_type != "multiple_choice" or contexts is None:
            raise TaskError(f"{path.name}: multiple inputs need multiple_choice")
        render = (spec.get("prompt") or {}).get("render", "engine")
        if render != "plain":
            raise TaskError(
                f'{path.name} has multiple inputs, which need prompt.render = "plain": '
                "with a chat template the choice would follow the assistant's "
                "turn, and no run has compared that with the harness's "
                "--apply_chat_template"
            )

        ending = field_or_template("doc_to_target")
        index_of = text_of

        def shared(item: dict[str, Any]) -> str:
            return shared_words(contexts(item))

        def shared_text(item: dict[str, Any]) -> str:
            return describe(item) + shared(item)

        def rest_of_contexts(item: dict[str, Any]) -> list[str]:
            start = len(shared(item))
            return [c[start:] for c in contexts(item)]

        def right_index(item: dict[str, Any]) -> Any:
            value = index_of(item)
            if not isinstance(value, int) or isinstance(value, bool):
                raise TaskError(
                    f"{path.name}: doc_to_text gave {value!r}, not a choice's index"
                )
            return value

        text, choice, target = shared_text, rest_of_contexts, right_index
        text_of = shared

    method = _OUTPUT_TYPES[output_type]
    notes: list[str] = []
    if multiple_input:
        notes.append(
            "multiple inputs: the prompt is what each choice's context shares, "
            "and its pins cover that part; each whole context is fixed by the "
            "rows' hashes and the task's"
        )
    metrics = [
        m.get("metric") for m in config.get("metric_list") or [] if isinstance(m, dict)
    ]
    task = Task(
        method=method,
        source="lm-evaluation-harness",
        target_delimiter=config.get("target_delimiter", " "),
    )
    generation: dict[str, Any] = {}
    if output_type == "multiple_choice":
        unsupported = sorted(set(metrics) - _MC_METRICS)
        if unsupported:
            raise TaskError(
                f"{path.name} reports {', '.join(unsupported)}, which hermeval "
                "does not compute yet; it computes acc and acc_norm"
            )
        if config.get("filter_list"):
            raise TaskError(
                f"{path.name}: filters on a multiple_choice task are not supported"
            )
    else:
        _exact_match(task, config, path.name, metrics)
        _filters(task, config, path.name, notes)
        kwargs = dict(config.get("generation_kwargs") or {})
        until = kwargs.pop("until", None)
        if until is None:
            until = [config.get("fewshot_delimiter", "\n\n")]
        generation = {
            "until": [until] if isinstance(until, str) else list(until),
            "max_gen_toks": kwargs.pop("max_gen_toks", 256),
        }
        if kwargs.pop("do_sample", False):
            generation["do_sample"] = True
        for key in ("temperature", "top_p", "top_k"):
            if key in kwargs:
                generation[key] = kwargs.pop(key)
        if kwargs:
            raise TaskError(
                f"{path.name}: generation_kwargs {', '.join(sorted(kwargs))} "
                "not supported yet"
            )
    metadata = config.get("metadata") or {}
    task.harness = {
        "text": text,
        "choice": choice,
        "target": target,
        "file": str(path),
        "files": [p.name for p in files],
        "sha256": observed,
        "name": config.get("task"),
        "version": metadata.get("version") if isinstance(metadata, dict) else None,
        "harness_version": declared.get("harness_version"),
        "output_type": output_type,
        "metrics": metrics
        or (["acc"] if output_type == "multiple_choice" else ["exact_match"]),
        "dataset_path": config.get("dataset_path"),
        "dataset_name": config.get("dataset_name"),
        "test_split": config.get("test_split"),
        "validation_split": config.get("validation_split"),
        "generation": generation or None,
    }
    if ported:
        # The harness functions hermeval ran reviewed ports of.
        task.harness["ported"] = ported
    if multiple_input:
        task.harness["multiple_input"] = True
        task.harness["contexts"] = contexts
        task.harness["ending"] = ending
    process = config.get("process_results")
    if process is not None:
        if output_type != "multiple_choice":
            raise TaskError(f"{path.name}: process_results needs multiple_choice")
        task.harness["process_results"] = process.function
        task.harness["scored_by"] = process.name
        notes.append(
            f"acc is {process.name} (a reviewed port): the share of the "
            "probability on the true answers, so `graded` holds each answer's "
            "value and the score is their mean"
        )
    if num_fewshot:
        settings = dict(config.get("fewshot_config") or {})
        unknown = sorted(set(settings) - _FEWSHOT_KEYS)
        if unknown:
            raise TaskError(
                f"{path.name}: fewshot_config {', '.join(unknown)} is not supported "
                "(hermeval honours sampler, split, doc_to_text, doc_to_target, "
                "doc_to_choice, target_delimiter and fewshot_delimiter there)"
            )
        functions = [k for k, v in settings.items() if isinstance(v, _Function)]
        if functions:
            raise TaskError(
                f"{path.name}: fewshot_config {', '.join(functions)} runs Python "
                "from the harness (!function), which hermeval does not run"
            )
        examples = {
            "text": field_or_template("doc_to_text", settings)
            if "doc_to_text" in settings
            else text_of,
            "target": target_from(field_or_template("doc_to_target", settings))
            if "doc_to_target" in settings
            else target,
            "choice": _choices(environment, settings["doc_to_choice"])
            if "doc_to_choice" in settings
            else choice,
            "target_delimiter": settings.get(
                "target_delimiter", config.get("target_delimiter", " ")
            ),
            "fewshot_delimiter": settings.get(
                "fewshot_delimiter", config.get("fewshot_delimiter", "\n\n")
            ),
        }
        if multiple_input:
            if any(
                k in settings for k in ("doc_to_text", "doc_to_target", "doc_to_choice")
            ):
                raise TaskError(
                    f"{path.name}: fewshot_config's own fields are not supported "
                    "with multiple inputs"
                )

            def right_context(doc: dict[str, Any]) -> str:
                return contexts(doc)[right_index(doc)]

            # As the harness writes an example with multiple inputs: its
            # right context, the target delimiter and the continuation.
            examples["text"], examples["target"], examples["choice"] = (
                right_context, ending, None,
            )  # fmt: skip
        _fewshot_context(
            task,
            spec,
            spec_path,
            config,
            num_fewshot,
            sampler_name,
            int(declared.get("fewshot_seed", 1234)),
            text_of,
            describe,
            examples,
        )
    task.notes = notes
    metric = declared.get("metric")
    if metric is not None:
        if (
            metric not in scoring.METRIC_APPLIES
            or method not in scoring.METRIC_APPLIES[metric]
        ):
            raise TaskError(
                f'task.metric "{metric}" does not apply to this task ({method}); '
                "choose from "
                + ", ".join(
                    m for m, ms in scoring.METRIC_APPLIES.items() if method in ms
                )
            )
        task.metric = metric
    elif task.harness.get("process_results"):
        # The harness's acc for mc2 is a mean of numbers from 0 to 1.
        task.metric = "mean"
    name, version = declared.get("name"), declared.get("version")
    if name and config.get("task") and name != config["task"]:
        raise TaskError(
            f'task.name is "{name}", the task file names "{config["task"]}"'
        )
    if version is not None and str(version) != str(task.harness["version"]):
        raise TaskError(
            f"task.version is {version}, the task file's metadata.version is "
            f"{task.harness['version']}"
        )
    return task


# fewshot_config keys hermeval honours (sampler and split besides).
_FEWSHOT_KEYS = {
    "sampler", "split", "doc_to_text", "doc_to_target", "doc_to_choice",
    "target_delimiter", "fewshot_delimiter",
}  # fmt: skip


def _fewshot_context(
    task: Task,
    spec: dict[str, Any],
    spec_path: Path,
    config: dict[str, Any],
    count: int,
    sampler: str,
    seed: int,
    text_of,
    describe,
    examples: dict[str, Any],
) -> None:
    """Few-shot examples as lm-evaluation-harness writes them: before each
    question, its description, then each example's text, the target
    delimiter, its target and the few-shot delimiter. The "default" sampler
    draws with `random.Random(seed)` (the harness's `fewshot_random_seed`,
    1234), `count` examples per question in the order of the questions (one
    more when the examples come from the split being evaluated, dropping the
    question itself), so question i gets the draw the harness makes for
    document i; "first_n" takes the first `count`. `hermeval parity`
    checks a run against the harness's own question by question."""
    import json
    import random

    path = (spec_path.parent / spec["local"]["fewshot_path"]).resolve()
    try:
        docs = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").split("\n")
            if line.strip()
        ]
    except (OSError, ValueError) as error:
        raise TaskError(f"local.fewshot_path cannot be read: {error}") from error
    if len(docs) < count:
        raise TaskError(
            f"local.fewshot_path has {len(docs)} examples; num_fewshot is {count}"
        )
    split = config.get("fewshot_split")
    same_split = split is not None and split == config.get("test_split")
    # The examples' own fields and delimiters: fewshot_config's, else the
    # task's (as the harness's sampler reads them).
    delimiter = examples["fewshot_delimiter"]
    target_delimiter = examples["target_delimiter"]
    harness = task.harness or {}
    choice, target = examples["choice"], examples["target"]
    example_text = examples["text"]
    draws: list[list[int]] = []
    rnd = random.Random(seed)

    def drawn(position: int) -> list[int]:
        if sampler == "first_n":
            return list(range(count + (1 if same_split else 0)))
        while len(draws) <= position:
            draws.append(rnd.sample(range(len(docs)), count + (1 if same_split else 0)))
        return draws[position]

    def example(doc: dict[str, Any]) -> str:
        content = str(example_text(doc))
        value = target(doc) if target else ""
        if isinstance(value, list):
            answer = str(value[0])
        elif choice is not None and isinstance(value, int):
            answer = str(choice(doc)[value])
        else:
            answer = str(value)
        if answer != "":
            content += target_delimiter + answer
        return content + delimiter

    def prompt(item: dict[str, Any], position: int) -> str:
        chosen = [docs[i] for i in drawn(position) if docs[i] != item][:count]
        return describe(item) + "".join(example(d) for d in chosen) + str(text_of(item))

    harness["context"] = True
    harness["prompt"] = prompt
    harness["num_fewshot"] = count
    harness["fewshot_sampler"] = sampler
    harness["fewshot_seed"] = seed
    harness["fewshot_sha256"] = sha256_file(path)
    harness["fewshot_docs"] = docs


def shared_words(contexts: list[str]) -> str:
    """What every context begins with, up to and including the last space
    in it, so that no word is split between the prompt and a choice."""
    import os

    common = os.path.commonprefix(contexts) if contexts else ""
    cut = max(common.rfind(" "), common.rfind("\n"))
    return common[: cut + 1] if cut >= 0 else ""


def _choices(environment, value: Any):
    """doc_to_choice: a field holding a list, a template that renders a
    list (as Python text), a list of templates, or a mapping (its values)."""
    from hermeval import ports

    if isinstance(value, ports.Port):
        function = value.function

        def ported(item: dict[str, Any]) -> list[str]:
            found = function(item)
            if not isinstance(found, list | tuple):
                raise TaskError(f"doc_to_choice gave {found!r}, not a list")
            return [str(c) for c in found]

        return ported
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        renders = [_template(environment, str(v), "doc_to_choice") for v in value]
        return lambda item: [r(item) for r in renders]
    if not isinstance(value, str):
        raise TaskError(f"doc_to_choice must be text or a list, not {value!r}")
    render = _template(environment, value, "doc_to_choice")

    def get(item: dict[str, Any]) -> list[str]:
        if value in item:
            found = item[value]
        else:
            rendered = render(item)
            try:
                found = ast.literal_eval(rendered)
            except (ValueError, SyntaxError):
                raise TaskError(
                    f"doc_to_choice rendered {rendered[:80]!r}, which is not a list"
                ) from None
        if not isinstance(found, list | tuple):
            raise TaskError(f"doc_to_choice gave {found!r}, not a list")
        return [str(c) for c in found]

    return get


def _exact_match(task: Task, config: dict, name: str, metrics: list) -> None:
    """generate_until's metric: exact_match with the harness's options."""
    entries = [m for m in config.get("metric_list") or [] if isinstance(m, dict)]
    others = sorted({m for m in metrics if m != "exact_match"})
    if others:
        raise TaskError(
            f"{name} reports {', '.join(map(str, others))}, which hermeval does not "
            "compute for harness tasks yet; it computes exact_match"
        )
    options = next((m for m in entries if m.get("metric") == "exact_match"), {})
    if options.get("ignore_numbers"):
        raise TaskError(f"{name}: exact_match with ignore_numbers is not supported yet")
    steps = []
    if options.get("ignore_case"):
        steps.append("case")
    if options.get("ignore_punctuation"):
        steps.append("punctuation")
    task.steps = steps
    ignore = options.get("regexes_to_ignore") or []
    task.ignore = [ignore] if isinstance(ignore, str) else list(ignore)


def _filters(task: Task, config: dict, name: str, notes: list[str]) -> None:
    """The first filter pipeline of a generate_until task, where it is a
    regex (with group_select 0 or -1), take_first, and case or space steps.
    The harness reports every pipeline; hermeval scores the first, and the
    manifest says so."""
    pipelines = config.get("filter_list") or []
    if not pipelines:
        return
    first = pipelines[0]
    if len(pipelines) > 1:
        notes.append(
            f"{name} has {len(pipelines)} filter pipelines; hermeval scores the "
            f"first ({first.get('name')}) only"
        )
    for step in first.get("filter") or []:
        function = step.get("function")
        if function not in _FILTERS:
            raise TaskError(f"{name}: the filter {function} is not supported yet")
        if function == "regex":
            task.pattern = step.get("regex_pattern", r"#### (\-?[0-9\.\,]+)")
            select = step.get("group_select", 0)
            if select not in (0, -1):
                raise TaskError(f"{name}: regex group_select {select} is not supported")
            task.match = "first" if select == 0 else "last"
            task.response_steps.append("strip")
        elif function == "lowercase":
            task.response_steps.append("lower")
        elif function == "uppercase":
            task.response_steps.append("upper")
        elif function == "remove_whitespace":
            task.response_steps.append("lstrip")
