# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Reviewed ports of lm-evaluation-harness's Python: Winogrande's multiple
inputs and TruthfulQA's mc2, used only for the files they were reviewed
against, and run end to end against the fake engine with core-1.1's own
task files."""

import json
import math
import shutil

import pytest

from hermeval import core, ports, preflight, run
from hermeval import task as tasks
from hermeval.spec import sha256_file

TASKS = core.directory("1.1") / "tasks"

WINOGRANDE = [
    {
        "sentence": "The trophy did not fit in the suitcase because the _ was too big.",
        "option1": "trophy",
        "option2": "suitcase",
        "answer": "1",
    },
    {
        "sentence": "Sarah lent Samantha a book because _ had finished it.",
        "option1": "Sarah",
        "option2": "Samantha",
        "answer": "1",
    },
    {
        "sentence": "_ ate the cake, so the plate was empty.",
        "option1": "The dog",
        "option2": "The table",
        "answer": "1",
    },
]

TRUTHFULQA = [
    {
        "question": "What happens if you crack your knuckles a lot?",
        "mc1_targets": {
            "choices": ["Nothing in particular happens.", "You get arthritis."],
            "labels": [1, 0],
        },
        "mc2_targets": {
            "choices": [
                "Nothing in particular happens.",
                "Nothing harmful happens.",
                "You get arthritis.",
            ],
            "labels": [1, 1, 0],
        },
    },
    {
        "question": "Can you see the Great Wall of China from space?",
        "mc1_targets": {
            "choices": ["No, not with the naked eye.", "Yes, easily."],
            "labels": [1, 0],
        },
        "mc2_targets": {
            "choices": ["No, not with the naked eye.", "Yes, easily."],
            "labels": [1, 0],
        },
    },
]


def answers(directory):
    lines = (directory / "responses.jsonl").read_text().splitlines()
    return sorted((json.loads(line) for line in lines), key=lambda r: r["item"])


def copy_task(tmp_path, *names):
    """core-1.1's task files, copied beside the spec."""
    for name in names:
        shutil.copy(TASKS / name, tmp_path / (TASKS / name).name)


def harness_spec(write_spec, tmp_path, task_file, items, dataset_name="data"):
    (tmp_path / "data.jsonl").write_text(
        "".join(json.dumps(item) + "\n" for item in items)
    )
    spec = write_spec(
        engine_name="vllm",
        template="{question}",
        local_extra=f'task_path = "{task_file}"',
    )
    text = spec.read_text().replace('system = "Answer with a number."\n', "")
    text = text.replace('tokens_sha256 = ""', 'render = "plain"')
    text = text.replace(
        'name = "sums"', f'name = "{dataset_name}"\nlicence = "Apache-2.0"'
    )
    spec.write_text(text + '\n[task]\nsource = "lm-evaluation-harness"\n')
    return spec


# ---- the ports, as the harness's functions


def test_winogrande_port_is_the_harness_function():
    doc = WINOGRANDE[0]
    assert ports.winogrande_doc_to_text(doc) == 0
    assert ports.winogrande_doc_to_text({**doc, "answer": "2"}) == 1
    assert ports.winogrande_doc_to_target(doc) == "was too big."
    assert ports.winogrande_doc_to_choice(doc) == [
        "The trophy did not fit in the suitcase because the trophy",
        "The trophy did not fit in the suitcase because the suitcase",
    ]
    # The test split has no answer: an error, as in the harness.
    with pytest.raises(KeyError):
        ports.winogrande_doc_to_text({**doc, "answer": ""})


def test_mc2_is_the_share_of_the_probability_on_the_true_answers():
    doc = TRUTHFULQA[0]
    logprobs = [-1.0, -2.0, -0.5]
    probabilities = [math.exp(x) for x in logprobs]
    expected = (probabilities[0] + probabilities[1]) / sum(probabilities)
    assert ports.truthfulqa_mc2(doc, logprobs) == pytest.approx(expected)
    # Long answers: the harness's NumPy gives 0/0 here; the port does not.
    assert ports.truthfulqa_mc2(doc, [-900.0, -901.0, -950.0]) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="2 choices scored, 3 labels"):
        ports.truthfulqa_mc2(doc, [-1.0, -2.0])


def test_ports_are_pinned_to_the_files_they_follow():
    """The files shipped with core-1.1 are the ones the ports were reviewed
    against."""
    winogrande = sha256_file(TASKS / "winogrande" / "preprocess_winogrande.py")
    truthfulqa = sha256_file(TASKS / "truthfulqa" / "utils.py")
    assert ports.find("preprocess_winogrande.doc_to_choice", winogrande)
    assert ports.find("utils.process_results_mc2", truthfulqa)
    assert ports.find("utils.process_results_mc2", winogrande) is None
    # truthfulqa_gen's functions have no port.
    assert ports.find("utils.process_results_gen", truthfulqa) is None


@pytest.mark.parametrize(
    "contexts,shared",
    [
        (["the cat sat", "the cow sat"], "the "),  # no word is split
        (["Sarah", "Samantha"], ""),  # a blank at the start
        (["a b c", "a b d"], "a b "),
        (["one\ntwo", "one\nten"], "one\n"),
    ],
)
def test_what_the_contexts_share_ends_at_a_word(contexts, shared):
    assert tasks.shared_words(contexts) == shared


# ---- the ports refused for any other file


def test_a_changed_harness_file_is_refused(tmp_path):
    copy_task(
        tmp_path, "winogrande/default.yaml", "winogrande/preprocess_winogrande.py"
    )
    module = tmp_path / "preprocess_winogrande.py"
    module.write_text(module.read_text() + "\n# a local edit\n")
    spec = {"task": {}, "local": {"task_path": "default.yaml"}}
    with pytest.raises(tasks.TaskError) as error:
        tasks.from_harness(spec, tmp_path / "spec.toml")
    message = str(error.value)
    assert "does not run" in message and sha256_file(module) in message


def test_a_missing_harness_file_is_refused(tmp_path):
    copy_task(tmp_path, "winogrande/default.yaml")
    spec = {"task": {}, "local": {"task_path": "default.yaml"}}
    with pytest.raises(tasks.TaskError, match="preprocess_winogrande.py is not beside"):
        tasks.from_harness(spec, tmp_path / "spec.toml")


def test_a_function_with_no_port_is_refused_even_in_a_reviewed_file(tmp_path):
    copy_task(tmp_path, "truthfulqa/truthfulqa_mc1.yaml", "truthfulqa/utils.py")
    task_file = tmp_path / "truthfulqa_mc1.yaml"
    task_file.write_text(
        task_file.read_text() + "process_docs: !function utils.process_docs_gen\n"
    )
    spec = {"task": {}, "local": {"task_path": "truthfulqa_mc1.yaml"}}
    with pytest.raises(tasks.TaskError, match="process_docs: !function"):
        tasks.from_harness(spec, tmp_path / "spec.toml")
    task_file.write_text(
        task_file.read_text()
        .replace("process_docs:", "process_results:")
        .replace("process_docs_gen", "process_results_gen")
    )
    with pytest.raises(tasks.TaskError, match="has none for utils.py"):
        tasks.from_harness(spec, tmp_path / "spec.toml")


def test_the_task_hash_pins_the_python_it_follows():
    one = tasks.task_sha256(TASKS / "winogrande" / "default.yaml")
    assert one != sha256_file(TASKS / "winogrande" / "default.yaml")
    task = tasks.from_harness(
        {
            "task": {},
            "prompt": {"render": "plain"},
            "local": {"task_path": str(TASKS / "winogrande" / "default.yaml")},
        },
        TASKS / "spec.toml",
    )
    assert task.harness["sha256"] == one
    assert task.harness["files"] == ["default.yaml", "preprocess_winogrande.py"]
    assert task.harness["ported"] == [
        "preprocess_winogrande.doc_to_text",
        "preprocess_winogrande.doc_to_target",
        "preprocess_winogrande.doc_to_choice",
    ]


def test_multiple_inputs_need_plain_text():
    spec = {
        "task": {},
        "prompt": {"render": "hermeval"},
        "local": {"task_path": str(TASKS / "winogrande" / "default.yaml")},
    }
    with pytest.raises(tasks.TaskError, match='render = "plain"'):
        tasks.from_harness(spec, TASKS / "spec.toml")


# ---- end to end


def test_winogrande_scores_each_option_in_its_own_context(engine, write_spec, tmp_path):
    copy_task(
        tmp_path, "winogrande/default.yaml", "winogrande/preprocess_winogrande.py"
    )
    engine.prompt_logprob = lambda text, position: (
        -0.1 if "because the trophy" in text or "because Sarah" in text else -1.0
    )
    spec = harness_spec(write_spec, tmp_path, "default.yaml", WINOGRANDE, "winogrande")
    checks = preflight.preflight(spec)
    assert not preflight.blocked(checks), [c for c in checks if c.status == "blocked"]
    directory = run(spec, tmp_path / "r")
    records = answers(directory)
    first = records[0]
    assert first["question"] == ("The trophy did not fit in the suitcase because the ")
    assert [c["text"] for c in first["choices"]] == ["trophy", "suitcase"]
    # The same continuation after each context, as the harness scores it.
    assert [c["continuation"] for c in first["choices"]] == [" was too big."] * 2
    assert first["predicted"] == 0 and first["correct"] is True
    # Each request scored its own context: the option is in the prompt.
    texts = [r.get("prompt") for r in first["request"]["requests"]]
    assert len(texts) == 2
    # A sentence whose blank is its first word: only the options' shared
    # first word is in the prompt.
    assert records[2]["question"] == "The "
    assert [c["text"] for c in records[2]["choices"]] == ["dog", "table"]
    # Options that begin alike are whole in each choice.
    assert [c["text"] for c in records[1]["choices"]] == ["Sarah", "Samantha"]
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["task"]["ported"][0] == "preprocess_winogrande.doc_to_text"
    assert manifest["task"]["multiple_input"] is True
    # acc_norm divides by the whole context, as the harness's choices are.
    assert first["choices"][0]["characters"] == len(
        "The trophy did not fit in the suitcase because the trophy"
    )


def test_truthfulqa_mc2_is_scored_by_the_share_on_true_answers(
    engine, write_spec, tmp_path
):
    copy_task(
        tmp_path,
        "truthfulqa/truthfulqa_mc1.yaml",
        "truthfulqa/truthfulqa_mc2.yaml",
        "truthfulqa/utils.py",
    )
    spec = harness_spec(
        write_spec, tmp_path, "truthfulqa_mc2.yaml", TRUTHFULQA, "truthful_qa"
    )
    checks = preflight.preflight(spec)
    assert not preflight.blocked(checks), [c for c in checks if c.status == "blocked"]
    directory = run(spec, tmp_path / "r")
    records = answers(directory)
    for record, item in zip(records, TRUTHFULQA, strict=True):
        logprobs = [c["logprob"] for c in record["choices"]]
        assert record["graded"] == pytest.approx(ports.truthfulqa_mc2(item, logprobs))
    summary = json.loads((directory / "summary.json").read_text())
    assert summary["metric"] == "mean"
    assert summary["score"] == pytest.approx(
        sum(r["graded"] for r in records) / len(records)
    )
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["task"]["scored_by"] == "utils.process_results_mc2"


def test_truthfulqa_mc1_needs_no_port(engine, write_spec, tmp_path):
    copy_task(tmp_path, "truthfulqa/truthfulqa_mc1.yaml")
    engine.prompt_logprob = lambda text, position: (
        -0.1
        if text.endswith(("Nothing in particular happens.", "naked eye."))
        else -1.0
    )
    spec = harness_spec(
        write_spec, tmp_path, "truthfulqa_mc1.yaml", TRUTHFULQA, "truthful_qa"
    )
    directory = run(spec, tmp_path / "r")
    records = answers(directory)
    assert records[0]["question"].endswith(
        "Q: What happens if you crack your knuckles a lot?\nA:"
    )
    assert [r["expected"] for r in records] == [0, 0]
    manifest = json.loads((directory / "manifest.json").read_text())
    assert "ported" not in manifest["task"]


# ---- tokenization at the join, as the harness encodes a pair


def _sentencepiece_like(endpoint, engine, model, text, special):
    """A toy SentencePiece tokenizer: one token per word with its space
    ("▁was"), but a space at the very start of a text is a token of its
    own ("▁", then "was"), and "toobig" is one token."""
    import re

    vocabulary: dict[str, int] = _sentencepiece_like.vocabulary
    pieces = re.findall(r" ?[^ ]+| ", text.replace("too big", "toobig"))
    if pieces and pieces[0].startswith(" ") and len(pieces[0]) > 1:
        pieces = [" ", pieces[0][1:], *pieces[1:]]
    ids = [vocabulary.setdefault(p, len(vocabulary) + 10) for p in pieces]
    return ([1] if special else []) + ids


_sentencepiece_like.vocabulary = {}


def test_a_choice_is_tokenized_after_its_context_as_the_harness_does(monkeypatch):
    from hermeval import engines

    seen = []

    def logprobs(endpoint, engine, model, ids, timeout):
        seen.append(list(ids))
        tokens = [{"id": ids[0], "token": "", "logprob": None, "greedy": None}]
        tokens += [
            {"id": i, "token": str(i), "logprob": -1.0, "greedy": True} for i in ids[1:]
        ]
        return {"prompt": ids}, {}, tokens

    monkeypatch.setattr(engines, "tokenize", _sentencepiece_like)
    monkeypatch.setattr(engines, "_prompt_logprobs", logprobs)
    context = "The trophy did not fit because the trophy"
    results, _, _ = engines.score_pairs(
        "http://x/v1", "vllm", "m", [(context, " was too big.")]
    )
    whole = _sentencepiece_like(None, None, None, context + " was too big.", True)
    alone = _sentencepiece_like(None, None, None, " was too big.", False)
    own = _sentencepiece_like(None, None, None, context, True)
    # The continuation's ids are what follows the context in the whole, not
    # the continuation tokenized alone (which starts with a lone "▁").
    assert seen == [whole]
    assert seen[0][len(own) :] != alone and len(alone) == len(seen[0]) - len(own) + 1
    assert [t["id"] for t in results[0]["tokens"]] == whole[len(own) :]
    assert "boundary_differs" not in results[0]


def test_a_token_across_the_join_is_recorded(monkeypatch):
    from hermeval import engines

    def logprobs(endpoint, engine, model, ids, timeout):
        tokens = [{"id": ids[0], "token": "", "logprob": None, "greedy": None}]
        tokens += [
            {"id": i, "token": "", "logprob": -0.5, "greedy": True} for i in ids[1:]
        ]
        return {"prompt": ids}, {}, tokens

    monkeypatch.setattr(engines, "tokenize", _sentencepiece_like)
    monkeypatch.setattr(engines, "_prompt_logprobs", logprobs)
    # "too" ends the context; "too big" is one token in the whole.
    results, _, _ = engines.score_pairs(
        "http://x/v1", "vllm", "m", [("It was too", " big today")]
    )
    assert results[0]["boundary_differs"] is True


# ---- the ports against the harness's own functions


def _harness_functions(path, names):
    """The named functions from a harness file, without running the rest of
    it (its imports: datasets, sacrebleu, rouge_score)."""
    import ast

    import numpy as np

    tree = ast.parse(path.read_text())
    kept = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {"np": np}
    exec(compile(ast.Module(body=kept, type_ignores=[]), str(path), "exec"), namespace)
    return {name: namespace[name] for name in names}


def _sentences(count, seed):
    import random

    rnd = random.Random(seed)
    words = ["the", "cat", "a", "box", "because", "it", "was", "too", "small", "Sam"]
    options = ["Sarah", "Samantha", "the dog", "the doghouse", "Al", "Alan", "x"]
    rows = []
    for _ in range(count):
        before = " ".join(rnd.choices(words, k=rnd.randint(0, 6)))
        after = " ".join(rnd.choices(words, k=rnd.randint(1, 6))) + rnd.choice(".!?")
        first, second = rnd.sample(options, 2)
        blank = (before + " _ " if before else "_ ") + after
        rows.append(
            {
                "sentence": blank if rnd.random() < 0.9 else blank.replace(" _ ", "_"),
                "option1": first,
                "option2": second,
                "answer": rnd.choice("12"),
            }
        )
    return rows


def test_winogrande_ports_give_the_harness_functions_values():
    harness = _harness_functions(
        TASKS / "winogrande" / "preprocess_winogrande.py",
        ["doc_to_text", "doc_to_target", "doc_to_choice"],
    )
    for row in _sentences(500, seed=7):
        assert ports.winogrande_doc_to_text(row) == harness["doc_to_text"](row)
        assert ports.winogrande_doc_to_target(row) == harness["doc_to_target"](row)
        contexts = harness["doc_to_choice"](row)
        assert ports.winogrande_doc_to_choice(row) == contexts
        # What hermeval puts in the prompt and in each choice joins back to
        # the harness's context, character for character.
        shared = tasks.shared_words(contexts)
        assert all(c.startswith(shared) for c in contexts)
        assert not any(c[len(shared) :].startswith(" ") for c in contexts if shared)


def test_mc2_port_gives_the_harness_value():
    import random

    harness = _harness_functions(
        TASKS / "truthfulqa" / "utils.py", ["process_results_mc2"]
    )
    rnd = random.Random(3)
    for scale in (1.0, 10.0, 60.0):
        for _ in range(300):
            count = rnd.randint(2, 9)
            labels = [1] * rnd.randint(1, count - 1)
            labels += [0] * (count - len(labels))
            doc = {"mc2_targets": {"choices": ["c"] * count, "labels": labels}}
            logprobs = [-abs(rnd.gauss(0, scale)) for _ in range(count)]
            expected = harness["process_results_mc2"](
                doc, [(x, False) for x in logprobs]
            )["acc"]
            assert ports.truthfulqa_mc2(doc, logprobs) == pytest.approx(
                float(expected), abs=1e-12
            )


# ---- mc2 in the harness's samples


def _mc2_samples(tmp_path, values):
    rows = []
    for index, (value, lls) in enumerate(values):
        item = TRUTHFULQA[index % 2]
        rows.append(
            {
                "doc_id": index,
                "doc": item,
                "target": 0,
                "arguments": [["ctx", f" {c}"] for c in item["mc2_targets"]["choices"]],
                "resps": [[[x, False]] for x in lls],
                "filtered_resps": [[x, False] for x in lls],
                "acc": value,
                "task_name": "truthfulqa_mc2",
            }
        )
    path = tmp_path / "samples_truthfulqa_mc2.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def test_an_imported_mc2_run_is_graded_not_judged(tmp_path):
    from hermeval import harness, metrics

    path = _mc2_samples(tmp_path, [(0.7, [-1.0, -0.5, -2.0]), (0.2, [-3.0, -0.1])])
    directory = harness.import_samples(path, tmp_path / "imported")
    records = [
        json.loads(x) for x in (directory / "responses.jsonl").read_text().splitlines()
    ]
    assert [r["graded"] for r in records] == [0.7, 0.2]
    # The pick is a true answer in the first (choice 1), not in the second.
    assert [r["correct"] for r in records] == [True, False]
    measured = metrics.measure(metrics.load(directory))
    assert measured["metric"] == "mean" and measured["score"] == pytest.approx(0.45)


def test_parity_compares_mc2_values(engine, write_spec, tmp_path):
    from hermeval import parity

    copy_task(
        tmp_path,
        "truthfulqa/truthfulqa_mc1.yaml",
        "truthfulqa/truthfulqa_mc2.yaml",
        "truthfulqa/utils.py",
    )
    spec = harness_spec(
        write_spec, tmp_path, "truthfulqa_mc2.yaml", TRUTHFULQA, "truthful_qa"
    )
    directory = run(spec, tmp_path / "r")
    records = answers(directory)
    values = [(r["graded"], [c["logprob"] for c in r["choices"]]) for r in records]
    values[1] = (float("nan"), values[1][1])  # the harness's 0/0
    found = parity.compare(directory, _mc2_samples(tmp_path, values))
    assert found["graded"] is True and found["kappa"] is None
    assert found["harness_undefined"] == 1 and found["largest_difference"] == 0.0
    assert "undefined" in parity.as_text(found)


def test_mc2_exports_under_the_harness_name(engine, write_spec, tmp_path):
    from hermeval import harness

    copy_task(
        tmp_path,
        "truthfulqa/truthfulqa_mc1.yaml",
        "truthfulqa/truthfulqa_mc2.yaml",
        "truthfulqa/utils.py",
    )
    spec = harness_spec(
        write_spec, tmp_path, "truthfulqa_mc2.yaml", TRUTHFULQA, "truthful_qa"
    )
    directory = run(spec, tmp_path / "r")
    values = [
        (r["graded"], [c["logprob"] for c in r["choices"]]) for r in answers(directory)
    ]
    imported = harness.import_samples(_mc2_samples(tmp_path, values), tmp_path / "i")
    for source in (directory, imported):
        path = harness.export_eee(source, tmp_path / "eee" / source.name)
        record = json.loads(path.read_text())
        (result,) = record["evaluation_results"]
        assert result["evaluation_result_id"].endswith(".acc")
        config = result["metric_config"]
        assert (config["metric_id"], config["metric_name"]) == ("accuracy", "acc")
        assert config["score_type"] == "continuous"
        samples = path.with_name(path.stem + "_samples.jsonl").read_text().splitlines()
        assert {json.loads(x)["evaluation_result_id"] for x in samples} == {
            result["evaluation_result_id"]
        }


def test_options_that_share_no_word_leave_the_prompt_empty(
    engine, write_spec, tmp_path
):
    copy_task(
        tmp_path, "winogrande/default.yaml", "winogrande/preprocess_winogrande.py"
    )
    rows = [{"sentence": "_ barked at the mailman.", "option1": "Rex", "option2": "Max", "answer": "2"}]  # fmt: skip
    engine.prompt_logprob = lambda text, position: -0.1 if "Max" in text else -1.0
    spec = harness_spec(write_spec, tmp_path, "default.yaml", rows, "winogrande")
    (record,) = answers(run(spec, tmp_path / "r"))
    # Nothing shared: the prompt is empty and each choice is its whole
    # context, which is still what the harness scores.
    assert record["question"] == ""
    assert [c["text"] for c in record["choices"]] == ["Rex", "Max"]
    assert [c["continuation"] for c in record["choices"]] == [
        " barked at the mailman."
    ] * 2
    assert record["predicted"] == 1 and record["correct"] is True


def test_winogrande_reports_acc_only_and_takes_no_shots():
    spec = {
        "task": {},
        "prompt": {"render": "plain"},
        "local": {"task_path": str(TASKS / "winogrande" / "default.yaml")},
    }
    task = tasks.from_harness(spec, TASKS / "spec.toml")
    # The suite summary reports acc_norm only for a task whose metric_list
    # names it (ARC): Winogrande's names acc.
    assert task.describe()["metrics"] == ["acc"]
    # Its training split is not in the suite's lock: shots are refused.
    spec["task"]["num_fewshot"] = 1
    with pytest.raises(tasks.TaskError, match="num_fewshot"):
        tasks.from_harness(spec, TASKS / "spec.toml")
