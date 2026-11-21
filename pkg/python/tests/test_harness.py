# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""hermeval around lm-evaluation-harness: its samples imported for the
report, its runs wrapped with the engine's checks, groups of tasks, Hub
datasets at a pinned commit, and the Every Eval Ever export."""

import json
import sys

import pytest

from conftest import DATASET
from hermeval import harness, metrics, preflight, report, run
from hermeval.cli import main
from hermeval.spec import canonical_json, sha256_text


def _samples(path, docs, values, metric="exact_match", texts=None):
    path.write_text(
        "".join(
            json.dumps(
                {
                    "doc_id": i,
                    "doc": doc,
                    "target": str(doc.get("answer")),
                    "arguments": {"gen_args_0": {"arg_0": f"Q: {doc['question']}"}},
                    "resps": [[(texts or {}).get(i, "5")]],
                    "filtered_resps": [(texts or {}).get(i, "5")],
                    "filter": "none",
                    metric: float(v),
                }
            )
            + "\n"
            for i, (doc, v) in enumerate(zip(docs, values, strict=True))
        )
    )
    return path


def test_imported_samples_are_a_run_the_report_reads(tmp_path):
    first = harness.import_samples(
        _samples(
            tmp_path / "samples_sums_2026-11-21T10-00-00.jsonl", DATASET, [1, 0, 1, 1]
        ),
        tmp_path / "results",
    )
    second = harness.import_samples(
        _samples(
            tmp_path / "samples_sums_2026-11-22T10-00-00.jsonl",
            DATASET,
            [1, 1, 1, 1],
            texts={1: "6"},
        ),  # fmt: skip
        tmp_path / "results",
    )
    loaded = metrics.load(first)
    records = loaded["passes"][0]["records"]
    assert records[0]["item_sha256"] == sha256_text(canonical_json(DATASET[0]))
    assert loaded["manifest"]["level"] == "imported"
    assert loaded["manifest"]["task"]["name"] == "sums"
    found = report.analyse([first, second])
    assert found["runs"][0]["score"] == 0.75
    assert found["comparisons"][0]["difference"] == 0.25


def test_imported_multiple_choice_keeps_acc_norm(tmp_path):
    path = tmp_path / "samples_arc_2026-11-21T10-00-00.jsonl"
    path.write_text(
        json.dumps(
            {
                "doc_id": 0,
                "doc": {"q": 1},
                "target": 0,
                "resps": [[[-1.0, False]], [[-2.0, False]]],
                "filtered_resps": [[-1.0, False], [-2.0, False]],
                "filter": "none",
                "acc": 1.0,
                "acc_norm": 0.0,
            }  # fmt: skip
        )
        + "\n"
    )
    loaded = metrics.load(harness.import_samples(path, tmp_path / "r"))
    record = loaded["passes"][0]["records"][0]
    assert record["predicted"] == 0 and record["correct"] and not record["correct_norm"]


def test_the_engine_is_checked_before_the_harness_runs(engine, write_spec, tmp_path):
    spec = tmp_path / "engine.toml"
    spec.write_text(
        f'[local]\nendpoint = "{engine.endpoint}"\n[engine]\nname = "llama.cpp"\n'
        'version = "77"\n[model]\nname = "fake-model"\n'
    )
    checks = preflight.engine_checks(spec)
    assert not preflight.blocked(checks)
    assert not any(c.name in ("dataset", "prompt", "task") for c in checks)
    out = tmp_path / "out"
    args = f"base_url={engine.endpoint}/completions,model=fake-model"
    command = [sys.executable, "-c",
               f"import pathlib; p = pathlib.Path({str(out)!r}); p.mkdir(); "
               "(p / 'results.json').write_text('{}')",
               "--model_args", args, "--output_path", str(out)]  # fmt: skip
    status = harness.run_harness(spec, command)
    assert status == 0
    written = json.loads((out / "hermeval-manifest.json").read_text())
    assert "results.json" in written["output_files"]
    assert written["exit_status"] == 0 and written["blocked"] is False
    assert written["engine_changed_during_run"] is False

    # Another engine in the command blocks, and so does no base_url.
    other = [sys.executable, "-c", "pass", "--model_args",
             "base_url=http://10.0.0.9:9999/v1/completions,model=fake-model"]  # fmt: skip
    assert harness.run_harness(spec, other) == 1
    assert harness.run_harness(spec, [sys.executable, "-c", "pass"]) == 1
    wrong_model = [sys.executable, "-c", "pass", "--model_args",
                   f"base_url={engine.endpoint}/completions,model=other"]  # fmt: skip
    assert harness.run_harness(spec, wrong_model) == 1

    spec.write_text(spec.read_text().replace('version = "77"', 'version = "1"'))
    assert harness.run_harness(spec, command) == 1


def test_a_group_is_weighted_by_task_size(tmp_path):
    one = harness.import_samples(
        _samples(
            tmp_path / "samples_a_2026-11-21T10-00-00.jsonl", DATASET, [1, 1, 1, 0]
        ),
        tmp_path / "r",
    )
    two = harness.import_samples(
        _samples(tmp_path / "samples_b_2026-11-21T10-00-00.jsonl", DATASET[:2], [0, 0]),
        tmp_path / "r",
    )
    found = harness.group([one, two], allow_overlap=True)
    assert found["items"] == 6
    assert found["score"] == pytest.approx(3 / 6)
    assert found["macro_average"] == pytest.approx((0.75 + 0) / 2)
    assert found["interval_low"] < found["score"] < found["interval_high"]
    assert found["level"] == "imported"
    with pytest.raises(ValueError, match="twice"):
        harness.group([one, one])


def test_a_group_refuses_runs_on_different_setups(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    one = run(write_spec("a"), tmp_path / "a")
    two = run(write_spec("b", engine_version="2"), tmp_path / "b")
    with pytest.raises(ValueError, match="differ"):
        harness.group([one, two])


def test_acc_norm_is_imported_under_its_own_name(tmp_path):
    path = tmp_path / "samples_hs_2026-11-21T10-00-00.jsonl"
    path.write_text(
        "".join(
            json.dumps(
                {
                    "doc_id": i,
                    "doc": {"q": i},
                    "target": 0,
                    "resps": [[[-1.0, False]], [[-2.0, False]]],
                    "filtered_resps": [[-1.0, False], [-2.0, False]],
                    "filter": "none",
                    "acc": float(i % 2),
                    "acc_norm": 1.0,
                }  # fmt: skip
            )
            + "\n"
            for i in range(4)
        )
    )
    acc = harness.import_samples(path, tmp_path / "r", metric="acc")
    norm = harness.import_samples(path, tmp_path / "r", metric="acc_norm")
    assert acc != norm
    assert metrics.measure(metrics.load(norm))["metric"] == "acc_norm"
    assert metrics.measure(metrics.load(norm))["score"] == 1.0
    with pytest.raises(ValueError, match="cannot be compared"):
        report.analyse([acc, norm])


def _hub(monkeypatch, commit, paths, contents):
    files = {
        f"/api/datasets/openai/gsm8k/tree/{commit}?recursive=true": json.dumps(
            [{"type": "file", "path": p} for p in paths]
        ).encode(),
        **{
            f"/datasets/openai/gsm8k/resolve/{commit}/{k}": v
            for k, v in contents.items()
        },
    }
    monkeypatch.setattr(
        harness, "_get", lambda url: files[url.removeprefix(harness._HUB)]
    )
    monkeypatch.setattr(
        harness, "_tree", lambda url: json.loads(files[url.removeprefix(harness._HUB)])
    )


def test_fetch_dataset_needs_a_commit_and_writes_jsonl(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="commit"):
        harness.fetch_dataset("openai/gsm8k", "main", "test", tmp_path / "x.jsonl")
    commit = "a" * 40
    paths = ["main/test-00000-of-00001.jsonl", "main/train-00000-of-00001.jsonl",
             "main/train_sft-00000-of-00001.jsonl", "socratic/test-00000-of-00001.jsonl"]  # fmt: skip
    _hub(monkeypatch, commit, paths, {
        "main/test-00000-of-00001.jsonl": b'{"question": "q", "answer": "#### 1"}\n',
        "main/train-00000-of-00001.jsonl": b'{"question": "t", "answer": "#### 2"}\n',
    })  # fmt: skip
    # Two configurations have a test split: one must be chosen.
    with pytest.raises(ValueError, match="--config"):
        harness.fetch_dataset("openai/gsm8k", commit, "test", tmp_path / "t.jsonl")
    found = harness.fetch_dataset(
        "openai/gsm8k", commit, "test", tmp_path / "t.jsonl", config="main"
    )
    assert found["rows"] == 1 and found["files"] == ["main/test-00000-of-00001.jsonl"]
    assert (tmp_path / "t.jsonl").read_text().startswith('{"question": "q"')
    # `train` is not `train_sft`.
    found = harness.fetch_dataset(
        "openai/gsm8k", commit, "train", tmp_path / "tr.jsonl", config="main"
    )
    assert found["files"] == ["main/train-00000-of-00001.jsonl"]


def test_export_to_every_eval_ever(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    directory = run(write_spec(), tmp_path / "r")
    path = harness.export_eee(directory, tmp_path / "eee", developer="example")
    aggregate = json.loads(path.read_text())
    for key in ("schema_version", "evaluation_id", "retrieved_timestamp",
                "source_metadata", "model_info", "eval_library", "evaluation_results"):  # fmt: skip
        assert key in aggregate
    assert aggregate["model_info"]["additional_details"]["deployment_type"]
    result = aggregate["evaluation_results"][0]
    assert result["metric_config"]["lower_is_better"] is False
    assert "confidence_interval" in result["score_details"]["uncertainty"]
    samples = path.with_name(path.stem + "_samples.jsonl")
    lines = [json.loads(line) for line in samples.read_text().splitlines()]
    assert len(lines) == aggregate["detailed_evaluation_results"]["total_rows"] == 4
    for key in ("schema_version", "evaluation_id", "model_id", "evaluation_name",
                "sample_id", "interaction_type", "input", "answer_attribution", "evaluation"):  # fmt: skip
        assert key in lines[0]
    assert aggregate["detailed_evaluation_results"]["file_path"].startswith("data/")


def test_the_cli_commands(engine, write_spec, tmp_path, capsys):
    samples = _samples(
        tmp_path / "samples_sums_2026-11-21T10-00-00.jsonl", DATASET, [1] * 4
    )
    main(["import-harness", str(samples), "--out", str(tmp_path / "r")])
    directory = capsys.readouterr().out.strip()
    main(["group", directory])
    assert "group: 100.0%" in capsys.readouterr().out


def test_an_engine_clock_is_not_a_change_of_engine(
    engine, write_spec, tmp_path, monkeypatch
):
    from hermeval import manifest

    calls = iter(range(100))

    def reported(endpoint):
        # llama.cpp and vLLM give `created` as the current time on every call.
        return {"data": [{"id": "fake-model", "created": 1795279429 + next(calls)}]}

    monkeypatch.setattr(manifest, "engine_reported", reported)
    spec = tmp_path / "engine.toml"
    spec.write_text(
        f'[local]\nendpoint = "{engine.endpoint}"\n[engine]\nname = "llama.cpp"\n'
        'version = "77"\n[model]\nname = "fake-model"\n'
    )
    out = tmp_path / "out"
    args = f"base_url={engine.endpoint}/completions,model=fake-model"
    command = [sys.executable, "-c", f"import pathlib; pathlib.Path({str(out)!r}).mkdir()",
               "--model_args", args, "--output_path", str(out)]  # fmt: skip
    assert harness.run_harness(spec, command) == 0
    written = json.loads((out / "hermeval-manifest.json").read_text())
    assert written["engine_changed_during_run"] is False
    # A different model afterwards is a change.
    monkeypatch.setattr(
        manifest, "engine_reported", lambda endpoint: {"data": [{"id": next(calls)}]}
    )
    out2 = tmp_path / "out2"
    command[2] = f"import pathlib; pathlib.Path({str(out2)!r}).mkdir()"
    command[-1] = str(out2)
    assert harness.run_harness(spec, command) == 0
    written = json.loads((out2 / "hermeval-manifest.json").read_text())
    assert written["engine_changed_during_run"] is True


def test_an_imported_run_exports_without_none(tmp_path):
    samples = _samples(
        tmp_path / "samples_sums_2026-11-21T10-00-00.jsonl", DATASET, [1, 0, 1, 1]
    )
    results = tmp_path / "results.json"
    results.write_text(
        json.dumps(
            {
                "lm_eval_version": "0.4.13",
                "config": {
                    "model": "local-completions",
                    "model_args": "base_url=http://x/v1/completions,model=Qwen/Qwen2.5-0.5B-Instruct",
                },
            }  # fmt: skip
        )
    )
    directory = harness.import_samples(samples, tmp_path / "r", results_path=results)
    path = harness.export_eee(directory, tmp_path / "eee")
    text = path.read_text() + path.with_name(path.stem + "_samples.jsonl").read_text()
    assert '"None"' not in text
    aggregate = json.loads(path.read_text())
    assert aggregate["model_info"]["name"] == "Qwen/Qwen2.5-0.5B-Instruct"
    assert aggregate["eval_library"] == {"name": "lm_eval", "version": "0.4.13"}
    assert "inference_engine" not in aggregate["model_info"]
    assert aggregate["model_info"]["additional_details"]["deployment_type"] == "unknown"


def test_a_group_refuses_tasks_that_share_questions(tmp_path):
    one = harness.import_samples(
        _samples(
            tmp_path / "samples_a_2026-11-21T10-00-00.jsonl", DATASET, [1, 1, 1, 0]
        ),
        tmp_path / "r",
    )
    two = harness.import_samples(
        _samples(tmp_path / "samples_b_2026-11-21T10-00-00.jsonl", DATASET[:2], [0, 0]),
        tmp_path / "r",
    )
    with pytest.raises(ValueError, match="share questions"):
        harness.group([one, two])
    assert harness.group([one, two], allow_overlap=True)["items"] == 6


def test_the_hub_listing_follows_its_pages(monkeypatch):
    pages = {
        "https://huggingface.co/api/x?page=1": (b'[{"type": "file", "path": "a"}]',
                                                '<https://huggingface.co/api/x?page=2>; rel="next"'),
        "https://huggingface.co/api/x?page=2": (b'[{"type": "file", "path": "b"}]', ""),
    }  # fmt: skip

    class Reply:
        def __init__(self, url):
            self.body, link = pages[url]
            self.headers = {"Link": link}

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(
        harness.urllib.request, "urlopen", lambda r, timeout: Reply(r.full_url)
    )
    entries = harness._tree("https://huggingface.co/api/x?page=1")
    assert [e["path"] for e in entries] == ["a", "b"]


def test_an_import_without_results_has_an_unknown_lm_eval_version(tmp_path):
    samples = _samples(
        tmp_path / "samples_sums_2026-11-21T10-00-00.jsonl", DATASET, [1, 0, 1, 1]
    )
    directory = harness.import_samples(samples, tmp_path / "r")
    aggregate = json.loads(harness.export_eee(directory, tmp_path / "eee").read_text())
    assert aggregate["eval_library"] == {"name": "lm_eval", "version": "unknown"}


def test_the_clock_filter_touches_only_the_model_list():
    reported = {"data": [{"id": "m", "created": 1}], "time": 5}
    assert harness._stable(reported) == {"data": [{"id": "m"}], "time": 5}
