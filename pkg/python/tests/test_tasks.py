# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Tasks end to end: each scoring method, multiple choice by probability on
each engine, and lm-evaluation-harness task files, against the fake engine."""

import json

import pytest

from hermeval import preflight, report, run
from hermeval import task as tasks
from hermeval.metrics import load, measure
from hermeval.spec import load_spec, sha256_file, sha256_text

CAPITALS = [
    {
        "question": "Capital of France?",
        "choices": ["Paris", "Berlin", "Rome"],
        "answer": 0,
    },
    {
        "question": "Capital of Italy?",
        "choices": ["Madrid", "Rome", "Oslo"],
        "answer": "B",
    },
    {
        "question": "Capital of Norway?",
        "choices": ["Oslo", "Lima", "Kyiv"],
        "answer": "Oslo",
    },
]
RIGHT = {"France": "Paris", "Italy": "Rome", "Norway": "Oslo"}


def by_name(checks):
    found = {}
    for check in checks:
        found.setdefault(check.name, check)
    return found


def statuses(checks, name):
    return [c.status for c in checks if c.name == name]


def write(tmp_path, items, name="data.jsonl"):
    path = tmp_path / name
    path.write_text("".join(json.dumps(item) + "\n" for item in items))
    return path


def answers(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return sorted((json.loads(line) for line in lines), key=lambda r: r["item"])


# ---- generated answers


def test_exact_match_with_normalisation(engine, write_spec, tmp_path):
    write(tmp_path, [{"question": "Capital of France?", "answer": "Paris"},
                     {"question": "Capital of Italy?", "answer": ["Rome", "Roma"]}])  # fmt: skip
    engine.answer = lambda q, n: "  paris " if "France" in q else "Berlin"
    spec = write_spec(prompt_extra="", settings="max_tokens = 8")
    spec.write_text(
        spec.read_text()
        + '\n[scoring]\nmethod = "exact_match"\nnormalise = ["strip", "case"]\n'
    )
    records = answers(run(spec, tmp_path / "r"))
    assert [r["correct"] for r in records] == [True, False]
    assert records[0]["predicted"] == "paris" and records[1]["expected"] == [
        "rome",
        "roma",
    ]


def test_regex_and_graded_methods(engine, write_spec, tmp_path):
    write(tmp_path, [{"question": "q1", "answer": "the cat is on the mat"}])
    engine.answer = lambda q, n: "Final: the cat sat on the mat"
    found = {}
    for method, extra in (
        ("regex", 'pattern = "Final: (.*)"'),
        ("token_f1", 'pattern = "Final: (.*)"\nthreshold = 0.5'),
        ("rouge_l", ""),
        ("bleu", "threshold = 0.2"),
    ):
        spec = write_spec(name=method)
        spec.write_text(
            spec.read_text() + f'\n[scoring]\nmethod = "{method}"\n{extra}\n'
        )
        directory = run(spec, tmp_path / "r")
        found[method] = (answers(directory)[0], measure(load(directory)))
    assert not found["regex"][0]["correct"]
    assert found["regex"][0]["predicted"] == "the cat sat on the mat"
    # SQuAD's normalisation drops "the": "cat sat on mat" against "cat is on mat".
    assert found["token_f1"][0]["graded"] == pytest.approx(0.75)
    assert found["token_f1"][0]["correct"]
    assert found["rouge_l"][0]["graded"] < 1 and not found["rouge_l"][0]["correct"]
    assert found["bleu"][1]["graded_mean"] == found["bleu"][0]["graded"]
    assert found["regex"][1]["graded_mean"] is None
    # The score is the metric the method reports: the mean of the graded
    # numbers for token F1 and ROUGE-L, corpus BLEU for BLEU; the share at
    # the threshold is kept beside it.
    assert found["token_f1"][1]["metric"] == "mean"
    assert found["token_f1"][1]["score"] == pytest.approx(0.75)
    assert found["token_f1"][1]["share_correct"] == 1.0
    assert found["rouge_l"][1]["score"] == pytest.approx(found["rouge_l"][0]["graded"])
    assert found["bleu"][1]["metric"] == "corpus_bleu"
    assert found["regex"][1]["metric"] == "accuracy"


def test_scoring_metric_is_checked(write_spec):
    from hermeval.spec import problems
    import tomllib

    spec = write_spec()
    loaded = tomllib.loads(spec.read_text())
    loaded["scoring"] = {"method": "token_f1", "metric": "acc_norm"}
    assert any("does not apply" in p for p in problems(loaded)[0])
    loaded["scoring"] = {"method": "token_f1", "metric": "median"}
    assert any("is not one of" in p for p in problems(loaded)[0])
    loaded["scoring"] = {"method": "token_f1", "metric": "accuracy"}
    assert not any("metric" in p for p in problems(loaded)[0])


def test_runs_scored_by_different_metrics_are_not_compared(
    engine, write_spec, tmp_path
):
    write(tmp_path, [{"question": "q1", "answer": "the cat is on the mat"}])
    engine.answer = lambda q, n: "the cat sat on the mat"
    runs = []
    for name, metric in (("a", "mean"), ("b", "accuracy")):
        spec = write_spec(name=name)
        spec.write_text(
            spec.read_text()
            + f'\n[scoring]\nmethod = "token_f1"\nmetric = "{metric}"\n'
        )
        runs.append(load(run(spec, tmp_path / name)))
    from hermeval.metrics import compare

    with pytest.raises(ValueError, match="cannot be compared"):
        compare(runs[0], runs[1])


def test_multiple_choice_by_letter(engine, write_spec, tmp_path):
    write(tmp_path, CAPITALS)
    engine.answer = lambda q, n: {
        "France": "The answer is A",
        "Italy": "(C)",
        "Norway": "Oslo, of course.",
    }[next(k for k in RIGHT if k in q)]
    spec = write_spec(template="{question}\\n{choices}\\nAnswer with the letter.")
    spec.write_text(
        spec.read_text()
        + '\n[scoring]\nmethod = "multiple_choice"\nchoices_field = "choices"\n'
    )
    records = answers(run(spec, tmp_path / "r"))
    assert [(r["predicted"], r["expected"], r["correct"]) for r in records] == [
        ("A", "A", True),
        ("C", "B", False),
        ("A", "A", True),
    ]
    sent = engine.requests[0]["messages"][-1]["content"]
    assert (
        sent
        == "Capital of France?\nA. Paris\nB. Berlin\nC. Rome\nAnswer with the letter."
    )
    assert records[0]["choices"] == ["Paris", "Berlin", "Rome"]


def test_a_choice_whose_reference_names_none_is_blocked(engine, write_spec, tmp_path):
    write(tmp_path, [{"question": "q", "choices": ["x", "y"], "answer": "z"}])
    spec = write_spec()
    spec.write_text(
        spec.read_text()
        + '\n[scoring]\nmethod = "multiple_choice"\nchoices_field = "choices"\n'
    )
    check = by_name(preflight.preflight(spec))["dataset format"]
    assert check.status == "blocked" and "names none of its choices" in check.message


def test_plain_render_sends_the_text_as_it_is(engine, write_spec, tmp_path):
    engine.answer = lambda q, n: "5"
    spec = write_spec(engine_name="vllm")
    text = spec.read_text().replace('system = "Answer with a number."\n', "")
    spec.write_text(text.replace('tokens_sha256 = ""', 'render = "plain"'))
    directory = run(spec, tmp_path / "r")
    assert engine.paths[-1] == "/v1/completions"
    assert engine.requests[0]["prompt"] == "Question: What is 2 + 3?"
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["prompts"]["render"] == "plain"
    assert manifest["task"] == {
        "source": "spec",
        "method": "last_number",
        "kind": "generate",
        "metric": "accuracy",
    }


# ---- multiple choice by probability


def choice_spec(write_spec, tmp_path, engine_name, items=CAPITALS, extra=""):
    write(tmp_path, items)
    spec = write_spec(
        engine_name=engine_name, template="Question: {question}\\nAnswer:"
    )
    text = spec.read_text().replace('system = "Answer with a number."\n', "")
    text = text.replace('tokens_sha256 = ""', 'render = "plain"')
    spec.write_text(
        text
        + f'\n[scoring]\nmethod = "choice_logprob"\nchoices_field = "choices"\n{extra}\n'
    )
    return spec


def prefer(right):
    """Log-probabilities that favour, in each question, the choice `right`
    names for it: its characters are likely, every other one is not."""

    def logprob(text, position):
        country = next((k for k in right if k in text), None)
        start = text.rfind("Answer:") + len("Answer:")
        if country is None or position < start:
            return -1.0
        return -0.1 if text[start:].strip() == right[country] else -2.0

    return logprob


@pytest.mark.parametrize(
    "engine_name,path", [("vllm", "/v1/completions"), ("sglang", "/generate")]
)
def test_choices_scored_by_log_probability(
    engine, write_spec, tmp_path, engine_name, path
):
    engine.prompt_logprob = prefer(
        {"France": "Paris", "Italy": "Madrid", "Norway": "Oslo"}
    )
    spec = choice_spec(write_spec, tmp_path, engine_name)
    checks = preflight.preflight(spec)
    assert not preflight.blocked(checks), [c for c in checks if c.status == "blocked"]
    assert by_name(checks)["prompt log-probabilities"].status == "ok"
    assert by_name(checks)["token detail"].status == "ok"
    assert "max_tokens" not in " ".join(
        c.message for c in checks if c.name == "hidden defaults"
    )
    directory = run(spec, tmp_path / "r")
    records = answers(directory)
    assert [(r["predicted"], r["correct"]) for r in records] == [
        (0, True),
        (0, False),
        (0, True),
    ]
    assert records[0]["text"] == "Paris"
    first = records[0]["choices"][0]
    # " Paris": the space moved from the context, tokenized apart from it.
    assert first["continuation"] == " Paris" and len(first["tokens"]) == 6
    assert first["logprob"] == pytest.approx(-0.6) and first["greedy"] is True
    assert first["logprob_per_character"] == pytest.approx(-0.6 / 5)
    assert first["characters"] == 5  # what acc_norm divides by
    body = engine.scored[-1]
    if engine_name == "vllm":
        assert body["echo"] and body["max_tokens"] == 0 and body["logprobs"] == 1
    else:
        assert body["return_logprob"] and body["logprob_start_len"] == 0
    assert body.get("prompt", body.get("input_ids"))[0] == 1  # the BOS
    summary = json.loads((directory / "summary.json").read_text())
    assert (
        summary["score"] == pytest.approx(2 / 3) and summary["score_norm"] is not None
    )
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["task"]["kind"] == "loglikelihood"


@pytest.mark.parametrize("engine_name", ["llama.cpp", "ollama", "hosted"])
def test_engines_without_prompt_log_probabilities_are_refused(
    engine, write_spec, tmp_path, engine_name
):
    spec = choice_spec(write_spec, tmp_path, engine_name)
    checks = preflight.preflight(spec)
    refused = [c for c in checks if c.name == "task" and c.status == "blocked"]
    assert refused and "prompt" in refused[0].message
    assert "vLLM, SGLang or the transformers reference engine" in refused[0].fix
    with pytest.raises(ValueError, match="checklist"):
        run(spec, tmp_path / "r")


def test_an_engine_that_does_not_report_them_is_blocked_not_guessed(
    engine, write_spec, tmp_path
):
    engine.prompt_logprobs = False
    spec = choice_spec(write_spec, tmp_path, "vllm")
    check = by_name(preflight.preflight(spec))["prompt log-probabilities"]
    assert check.status == "blocked" and "did not report" in check.message


def test_render_engine_is_refused_for_choices_by_probability(
    engine, write_spec, tmp_path
):
    write(tmp_path, CAPITALS)
    spec = write_spec(engine_name="vllm")
    spec.write_text(
        spec.read_text()
        + '\n[scoring]\nmethod = "choice_logprob"\nchoices_field = "choices"\n'
    )
    check = by_name(preflight.preflight(spec))["spec"]
    assert check.status == "blocked" and 'prompt.render = "plain"' in check.message


def test_two_runs_of_choices_are_compared_choice_by_choice(
    engine, write_spec, tmp_path
):
    engine.prompt_logprob = prefer(RIGHT)
    first = run(choice_spec(write_spec, tmp_path, "vllm"), tmp_path / "r")
    engine.prompt_logprob = lambda text, position: -1.5
    spec = choice_spec(write_spec, tmp_path, "vllm")
    spec.write_text(spec.read_text().replace('version = "77"', 'version = "b77-test"'))
    second = run(spec, tmp_path / "r")
    found = report.analyse([first, second])["comparisons"][0]
    assert found["choice_logprob_rmse"] > 0 and found["choice_logprob_max"] > 0
    table = report.table([first, second])
    assert "Choices by probability, against" in table
    # No text was generated, so there is no token-level table of dashes.
    assert "Token level, against" not in table
    assert "Score by probability per character" in table


def test_letters_can_be_scored_instead_of_choice_texts(engine, write_spec, tmp_path):
    engine.prompt_logprob = lambda text, position: -0.1 if text.endswith(" B") else -1.0
    spec = choice_spec(
        write_spec, tmp_path, "vllm", extra='choice_continuation = "label"'
    )
    records = answers(run(spec, tmp_path / "r"))
    assert [c["continuation"] for c in records[0]["choices"]] == [" A", " B", " C"]
    assert [r["predicted"] for r in records] == [1, 1, 1]


# ---- lm-evaluation-harness task files

ARC = """\
tag:
  - ai2_arc
task: arc_easy
dataset_path: allenai/ai2_arc
dataset_name: ARC-Easy
output_type: multiple_choice
training_split: train
validation_split: validation
test_split: test
doc_to_text: "Question: {{question}}\\nAnswer:"
doc_to_target: "{{choices.label.index(answerKey)}}"
doc_to_choice: "{{choices.text}}"
should_decontaminate: true
doc_to_decontamination_query: "Question: {{question}}\\nAnswer:"
metric_list:
  - metric: acc
    aggregation: mean
    higher_is_better: true
  - metric: acc_norm
    aggregation: mean
    higher_is_better: true
metadata:
  version: 1.0
"""

ARC_ITEMS = [
    {"id": "1", "question": "Capital of France?", "answerKey": "A",
     "choices": {"text": ["Paris", "Berlin"], "label": ["A", "B"]}},
    {"id": "2", "question": "Capital of Norway?", "answerKey": "B",
     "choices": {"text": ["Lima", "Oslo"], "label": ["A", "B"]}},
]  # fmt: skip


def harness_spec(write_spec, tmp_path, engine_name, task_text, items, task_table=""):
    (tmp_path / "task.yaml").write_text(task_text)
    write(tmp_path, items)
    spec = write_spec(
        engine_name=engine_name,
        template="{question}",
        local_extra='task_path = "task.yaml"',
    )
    text = spec.read_text().replace('system = "Answer with a number."\n', "")
    text = text.replace('tokens_sha256 = ""', 'render = "plain"')
    text = text.replace(
        'name = "sums"', 'name = "ai2_arc"\nlicence = "CC-BY-SA-4.0"\nsplit = "test"'
    )
    spec.write_text(
        text + f'\n[task]\nsource = "lm-evaluation-harness"\n{task_table}\n'
    )
    return spec


def test_a_harness_multiple_choice_task(engine, write_spec, tmp_path):
    engine.prompt_logprob = prefer(RIGHT)
    spec = harness_spec(write_spec, tmp_path, "vllm", ARC, ARC_ITEMS)
    checks = preflight.preflight(spec)
    assert not preflight.blocked(checks), [c for c in checks if c.status == "blocked"]
    task_checks = [c for c in checks if c.name == "task"]
    assert "lm-evaluation-harness task arc_easy (version 1.0" in task_checks[0].message
    observed = sha256_file(tmp_path / "task.yaml")
    assert ("task", "sha256", observed) in task_checks[0].apply
    assert by_name(checks)["dataset licence"].status == "ok"
    directory = run(spec, tmp_path / "r")
    records = answers(directory)
    assert [(r["predicted"], r["expected"], r["correct"]) for r in records] == [
        (0, 0, True),
        (1, 1, True),
    ]
    assert records[0]["question"] == "Question: Capital of France?\nAnswer:"
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["task"]["name"] == "arc_easy"
    assert manifest["task"]["sha256"] == observed
    assert manifest["task"]["metrics"] == ["acc", "acc_norm"]
    assert manifest["spec"]["dataset"]["licence"] == "CC-BY-SA-4.0"


def test_a_harness_task_with_an_include_is_pinned_by_both_files(
    engine, write_spec, tmp_path
):
    (tmp_path / "_base.yaml").write_text(
        'output_type: multiple_choice\ndoc_to_choice: ["A", "B"]\ndoc_to_target: answer\n'
        'doc_to_text: "{{question.strip()}}\\nA. {{choices[0]}}\\nB. {{choices[1]}}\\nAnswer:"\n'
        "metadata:\n  version: 1.0\n"
    )
    child = (
        'include: _base.yaml\ntask: mmlu_tiny\ndescription: "About capitals.\\n\\n"\n'
    )
    items = [
        {"question": " Capital of France? ", "choices": ["Paris", "Rome"], "answer": 0}
    ]
    engine.prompt_logprob = lambda text, position: -0.1 if text.endswith(" A") else -1.0
    spec = harness_spec(
        write_spec,
        tmp_path,
        "sglang",
        child,
        items,
        'name = "mmlu_tiny"\nversion = "1.0"',
    )
    task = tasks.from_spec(load_spec(spec), spec)
    assert task.harness["files"] == ["task.yaml", "_base.yaml"]
    expected = sha256_text(
        f"task.yaml\t{sha256_file(tmp_path / 'task.yaml')}\n_base.yaml\t{sha256_file(tmp_path / '_base.yaml')}"
    )
    assert task.harness["sha256"] == expected
    assert (
        task.question(items[0])
        == "About capitals.\n\nCapital of France?\nA. Paris\nB. Rome\nAnswer:"
    )
    records = answers(run(spec, tmp_path / "r"))
    assert records[0]["correct"] and records[0]["text"] == "A"


GSM8K = """\
task: gsm8k
dataset_path: openai/gsm8k
dataset_name: main
output_type: generate_until
test_split: test
doc_to_text: "Question: {{question}}\\nAnswer:"
doc_to_target: "{{answer}}"
metric_list:
  - metric: exact_match
    aggregation: mean
    higher_is_better: true
    ignore_case: true
    ignore_punctuation: false
    regexes_to_ignore:
      - ","
      - "\\\\$"
      - "(?s).*#### "
      - "\\\\.$"
generation_kwargs:
  until:
    - "Question:"
  do_sample: false
  temperature: 0.0
repeats: 1
num_fewshot: 5
filter_list:
  - name: "strict-match"
    filter:
      - function: "regex"
        regex_pattern: "#### (\\\\-?[0-9\\\\.\\\\,]+)"
      - function: "take_first"
  - name: "flexible-extract"
    filter:
      - function: "regex"
        group_select: -1
        regex_pattern: "(-?[$0-9.,]{2,})|(-?[0-9]+)"
      - function: "take_first"
metadata:
  version: 3.0
"""


def test_a_harness_generate_until_task(engine, write_spec, tmp_path):
    items = [{"question": "2 + 3?", "answer": "2 + 3 = 5\n#### 5"},
             {"question": "1,000 + 1?", "answer": "#### 1,001"},
             {"question": "1 + 1?", "answer": "#### 2"}]  # fmt: skip
    engine.answer = lambda q, n: {
        "2 + 3?": "So #### 5.",
        "1,000 + 1?": "#### 1,001",
        "1 + 1?": "It is 2",
    }[q.split("\n")[0].removeprefix("Question: ")]
    spec = harness_spec(write_spec, tmp_path, "vllm", GSM8K, items)
    # Few-shot needs the examples file, or the spec asks for zero-shot.
    check = by_name(preflight.preflight(spec))["task"]
    assert "local.fewshot_path" in check.message
    assert check.status == "blocked" and "num_fewshot = 0" in check.fix + check.message
    spec.write_text(spec.read_text() + "num_fewshot = 0\n")
    checks = preflight.preflight(spec)
    messages = [c.message for c in checks if c.name == "task"]
    assert any("2 filter pipelines" in m for m in messages)
    assert any("stops answers at ['Question:']" in m for m in messages)
    stop = next(c for c in checks if "stops answers" in c.message)
    assert stop.apply == [("settings", "stop", ["Question:"])]
    spec.write_text(
        spec.read_text().replace(
            "seed = 0\n", 'seed = 0\nstop = ["Question:"]\nmax_tokens = 256\n'
        )
    )
    records = answers(run(spec, tmp_path / "r"))
    # The strict-match pipeline: "#### N", stripped; answers and references
    # lose ",", "$", everything up to "#### " and a final ".".
    assert [(r["predicted"], r["expected"], r["correct"]) for r in records] == [
        ("5", "5", True),
        ("1001", "1001", True),
        (None, "2", False),
    ]
    assert engine.requests[0]["stop"] == ["Question:"]


@pytest.mark.parametrize(
    "change,message",
    [
        ("process_docs: !function utils.process_docs\n", "!function"),
        ("unsafe_code: true\n", "unsafe_code"),
        (
            "output_type: loglikelihood\n",
            'output_type "loglikelihood" is not supported',
        ),
    ],
)
def test_harness_features_not_supported_are_refused(
    engine, write_spec, tmp_path, change, message
):
    text = (
        ARC.replace("output_type: multiple_choice\n", "")
        if "output_type" in change
        else ARC
    )
    spec = harness_spec(write_spec, tmp_path, "vllm", text + change, ARC_ITEMS)
    check = by_name(preflight.preflight(spec))["task"]
    assert check.status == "blocked" and message in check.message, check.message


def test_harness_metrics_not_supported_are_refused(engine, write_spec, tmp_path):
    spec = harness_spec(
        write_spec,
        tmp_path,
        "vllm",
        ARC.replace("metric: acc_norm", "metric: brier_score"),
        ARC_ITEMS,
    )
    check = by_name(preflight.preflight(spec))["task"]
    assert check.status == "blocked" and "brier_score" in check.message


def test_a_changed_task_file_stops_the_run(engine, write_spec, tmp_path):
    spec = harness_spec(
        write_spec, tmp_path, "vllm", ARC, ARC_ITEMS, 'sha256 = "00"\nversion = "2.0"'
    )
    check = by_name(preflight.preflight(spec))["task"]
    assert check.status == "blocked" and "the spec declares 00" in check.message
    spec.write_text(spec.read_text().replace('sha256 = "00"\n', ""))
    check = by_name(preflight.preflight(spec))["task"]
    assert check.status == "blocked" and "metadata.version is 1.0" in check.message


@pytest.mark.parametrize(
    "licence,status,words",
    [
        (None, "warning", "not recorded"),
        ("CC-BY-NC-4.0", "warning", "does not allow commercial use"),
        ("research only", "warning", "does not allow commercial use"),
        ("unknown", "warning", "not known"),
        ("MIT", "ok", "MIT"),
    ],
)
def test_the_dataset_licence(engine, write_spec, licence, status, words):
    spec = write_spec()
    if licence:
        spec.write_text(
            spec.read_text().replace(
                'name = "sums"', f'name = "sums"\nlicence = "{licence}"'
            )
        )
    check = by_name(preflight.preflight(spec))["dataset licence"]
    assert check.status == status and words in check.message
    assert preflight.commercial_use("CC-BY-SA-4.0") is True
    assert preflight.commercial_use("cc-by-nc-sa-4.0") is False


def test_a_harness_task_with_few_shot_examples(engine, write_spec, tmp_path):
    import random

    items = [{"question": f"{n} + 1?", "answer": f"#### {n + 1}"} for n in range(4)]
    train = [
        {"question": f"{n} + 2?", "answer": f"#### {n + 2}"} for n in range(10, 16)
    ]
    (tmp_path / "train.jsonl").write_text(
        "".join(json.dumps(item) + "\n" for item in train)
    )
    engine.answer = lambda q, n: "#### 0"
    task = GSM8K.replace("num_fewshot: 5", "num_fewshot: 2\nfewshot_split: train")
    spec = harness_spec(write_spec, tmp_path, "vllm", task, items)
    spec.write_text(
        spec.read_text()
        .replace(
            'task_path = "task.yaml"',
            'task_path = "task.yaml"\nfewshot_path = "train.jsonl"',
        )
        .replace("seed = 0\n", 'seed = 0\nstop = ["Question:"]\nmax_tokens = 256\n')
    )
    checks = preflight.preflight(spec)
    (shots,) = [c for c in checks if c.name == "few-shot"]
    assert shots.status == "warning" and shots.apply[0][1] == "fewshot_sha256"
    directory = run(spec, tmp_path / "r")
    sent = [r["request"]["prompt"] for r in answers(directory)]
    # The harness: random.Random(1234), 2 per question in order (the
    # examples come from another split, so no extra draw), each written as
    # doc_to_text, " ", the target, then "\n\n".
    rnd = random.Random(1234)
    for position, item in enumerate(items):
        picked = rnd.sample(range(len(train)), 2)
        context = "".join(
            f"Question: {train[i]['question']}\nAnswer: {train[i]['answer']}\n\n"
            for i in picked
        )
        assert sent[position] == context + f"Question: {item['question']}\nAnswer:"
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["task"]["num_fewshot"] == 2
    assert manifest["task"]["fewshot_seed"] == 1234


def _fewshot_spec(write_spec, tmp_path, task_text, fewshot_file="train.jsonl"):
    items = [{"question": f"{n} + 1?", "answer": f"#### {n + 1}"} for n in range(3)]
    train = [
        {"question": f"{n} + 2?", "answer": f"#### {n + 2}"} for n in range(10, 14)
    ]
    (tmp_path / "train.jsonl").write_text("".join(json.dumps(t) + "\n" for t in train))
    spec = harness_spec(write_spec, tmp_path, "vllm", task_text, items)
    spec.write_text(
        spec.read_text()
        .replace(
            'task_path = "task.yaml"',
            f'task_path = "task.yaml"\nfewshot_path = "{fewshot_file}"',
        )
        .replace("seed = 0\n", 'seed = 0\nstop = ["Question:"]\nmax_tokens = 256\n')
    )
    return spec, train


def test_fewshot_config_fields_and_delimiters_are_honoured(
    engine, write_spec, tmp_path
):
    engine.answer = lambda q, n: "#### 0"
    task = GSM8K.replace(
        "num_fewshot: 5",
        "num_fewshot: 1\nfewshot_split: train\nfewshot_config:\n  sampler: first_n\n"
        '  doc_to_text: "Q: {{question}}\\nA:"\n  fewshot_delimiter: "\\n###\\n"',
    )
    spec, train = _fewshot_spec(write_spec, tmp_path, task)
    sent = answers(run(spec, tmp_path / "r"))[0]["request"]["prompt"]
    assert sent.startswith(f"Q: {train[0]['question']}\nA: {train[0]['answer']}\n###\n")
    assert sent.endswith("Question: 0 + 1?\nAnswer:")
    (check,) = [c for c in preflight.preflight(spec) if c.name == "task"][:1]
    assert "1 examples before each question" in check.message


def test_an_unknown_fewshot_config_key_is_refused(engine, write_spec, tmp_path):
    task = GSM8K.replace(
        "num_fewshot: 5", "num_fewshot: 1\nfewshot_config:\n  gen_prefix: x"
    )
    spec, _ = _fewshot_spec(write_spec, tmp_path, task)
    check = by_name(preflight.preflight(spec))["task"]
    assert check.status == "blocked" and "gen_prefix" in check.message


def test_the_dataset_as_its_own_fewshot_file_warns(engine, write_spec, tmp_path):
    task = GSM8K.replace("num_fewshot: 5", "num_fewshot: 1\nfewshot_split: train")
    spec, _ = _fewshot_spec(write_spec, tmp_path, task, fewshot_file="data.jsonl")
    shots = [c for c in preflight.preflight(spec) if c.name == "few-shot"]
    assert any("dataset file itself" in c.message for c in shots)
