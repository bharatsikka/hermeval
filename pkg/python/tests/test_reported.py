# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""What engines report about how they were started, checked against the spec;
the split-agnostic GGUF weights hash; rendering once; resuming a run; and
`hermeval weights` on a directory."""

import json

import pytest

from conftest import write_gguf

from hermeval import engines, gguf, manifest, preflight, run
from hermeval.cli import main
from hermeval.preflight import flag_values
from hermeval.runner import prepare
from hermeval.spec import sha256_file, sha256_model_directory, sha256_path

VLLM_METRICS = """\
# HELP vllm:cache_config_info Information of the LLMEngine CacheConfig
# TYPE vllm:cache_config_info gauge
vllm:cache_config_info{block_size="16",cache_dtype="auto",enable_prefix_caching="%s",gpu_memory_utilization="0.92",engine="0"} 1.0
# TYPE vllm:prefix_cache_queries_total counter
vllm:prefix_cache_queries_total{engine="0",model_name="fake-model"} 1000.0
# TYPE vllm:prefix_cache_hits_total counter
vllm:prefix_cache_hits_total{engine="0",model_name="fake-model"} 170.0
"""


def named(checks, name):
    return [check for check in checks if check.name == name]


# ---- vLLM's prefix cache


def test_vllm_prefix_cache_reported_on_is_a_repeatability_warning(
    engine, write_spec, tmp_path
):
    engine.metrics = VLLM_METRICS % "True"
    spec = write_spec(engine_name="vllm", engine_extra='flags = "--seed 0"')
    found = named(preflight.preflight(spec), "repeatability")
    assert any(
        "reports its prefix cache is on" in c.message and c.status == "warning"
        for c in found
    )
    assert any("--no-enable-prefix-caching" in c.fix for c in found)

    engine.answer = lambda question, count: "5"
    directory = run(spec, tmp_path / "results")
    recorded = json.loads((directory / "manifest.json").read_text())
    configuration = recorded["engine_configuration"]
    assert configuration["prefix_caching"] is True
    assert configuration["reported"]["cache_config"]["block_size"] == "16"
    assert configuration["reported"]["prefix_cache_hits"] == 170.0
    assert configuration["reported"]["prefix_cache_queries"] == 1000.0
    # The run's checklist lists the warning too.
    assert any(
        "prefix cache" in item["message"] for item in recorded["checklist"]["open"]
    )


def test_vllm_prefix_cache_reported_off_is_fine(engine, write_spec):
    engine.metrics = VLLM_METRICS % "False"
    found = named(preflight.preflight(write_spec(engine_name="vllm")), "repeatability")
    assert [c.status for c in found] == ["ok"]


def test_vllm_without_metrics_goes_by_the_flags(engine, write_spec):
    unknown = named(
        preflight.preflight(write_spec("a", engine_name="vllm")), "repeatability"
    )
    assert any("engine.flags does not say" in c.message for c in unknown)

    off = named(
        preflight.preflight(
            write_spec(
                "b",
                engine_name="vllm",
                engine_extra='flags = "--no-enable-prefix-caching --seed 0"',
            )
        ),
        "repeatability",
    )
    assert [c.status for c in off] == ["ok"]


def test_vllm_prefix_cache_blocks_when_determinism_is_required(engine, write_spec):
    engine.metrics = VLLM_METRICS % "True"
    spec = write_spec(engine_name="vllm", seeds="required = true")
    checks = preflight.preflight(spec)
    assert any(c.status == "blocked" for c in named(checks, "repeatability"))
    assert preflight.blocked(checks)


def test_flags_that_contradict_vllm_prefix_caching(engine, write_spec):
    engine.metrics = VLLM_METRICS % "True"
    spec = write_spec(
        engine_name="vllm", engine_extra='flags = "--no-enable-prefix-caching"'
    )
    checks = preflight.preflight(spec)
    flags = named(checks, "engine flags")
    assert [c.status for c in flags] == ["blocked"]
    assert "enable_prefix_caching = True" in flags[0].message
    assert preflight.blocked(checks)


# ---- engine.flags and the context length against what the engine reports


def test_flag_values():
    assert flag_values(
        "VLLM_BATCH_INVARIANT=1 vllm serve /m --max-model-len 4096 --seed=0 "
        "--enforce-eager -c 4096 -np 1 --temp -0.5"
    ) == {
        "max_model_len": "4096",
        "seed": "0",
        "enforce_eager": True,
        "c": "4096",
        "np": "1",
        "temp": True,
    }
    assert flag_values('--chat-template "a b"') == {"chat_template": "a b"}
    assert flag_values("") == {}


def test_llama_cpp_without_a_model_loaded_is_reported_not_a_crash(engine, write_spec):
    # llama-server started without a model (as found on a GPU machine, with
    # an empty -m) answers /props with nulls where a model's settings go.
    engine.props_extra = {
        "default_generation_settings": None,
        "model_path": None,
        "chat_template": None,
        "bos_token": None,
        "total_slots": None,
    }
    checks = preflight.preflight(write_spec("a", engine_name="llama.cpp"))
    assert checks
    assert (
        engines.observed(engine.endpoint, "llama.cpp", "m")["generation_defaults"] == {}
    )


def test_llama_cpp_flags_and_context(engine, write_spec, tmp_path):
    engine.slot = {"n_ctx": 4096}
    engine.props_extra = {"total_slots": 1}
    ok = preflight.preflight(
        write_spec("a", engine_name="llama.cpp", engine_extra='flags = "-c 4096 -np 1"')
    )
    assert [c.status for c in named(ok, "engine flags")] == ["ok"]
    assert "2 options" in named(ok, "engine flags")[0].message
    assert [c.status for c in named(ok, "context length")] == ["ok"]

    wrong = preflight.preflight(
        write_spec("b", engine_name="llama.cpp", engine_extra='flags = "-c 8192 -np 4"')
    )
    messages = [c.message for c in named(wrong, "engine flags")]
    assert messages == [
        "engine.flags has -c 8192, but llama.cpp reports n_ctx = 4096",
        "engine.flags has -np 4, but llama.cpp reports total_slots = 1",
    ]
    # A spec that misstates how the engine was started is not run.
    assert all(c.status == "blocked" for c in named(wrong, "engine flags"))
    assert preflight.blocked(wrong)

    # Eight slots sharing 32768 tokens: 4096 each, as the spec declares.
    engine.props_extra = {"total_slots": 8}
    shared = preflight.preflight(
        write_spec(
            "c", engine_name="llama.cpp", engine_extra='flags = "-c 32768 -np 8"'
        )
    )
    assert [c.status for c in named(shared, "engine flags")] == ["ok"]
    assert [c.status for c in named(shared, "context length")] == ["ok"]


def test_a_smaller_context_than_declared_blocks(engine, write_spec):
    engine.slot = {"n_ctx": 2048}
    checks = preflight.preflight(write_spec(engine_name="llama.cpp"))
    (context,) = named(checks, "context length")
    assert context.status == "blocked"
    assert "2048 tokens per slot" in context.message
    assert preflight.blocked(checks)


def test_a_larger_context_than_declared_is_a_warning(engine, write_spec):
    engine.card_extra = {"max_model_len": 32768}
    checks = preflight.preflight(write_spec(engine_name="vllm"))
    (context,) = named(checks, "context length")
    assert context.status == "warning"
    assert context.apply == [("settings", "context_length", 32768)]
    assert not preflight.blocked(checks)


def test_vllm_max_model_len_flag(engine, write_spec):
    engine.card_extra = {"max_model_len": 4096}
    engine.metrics = VLLM_METRICS % "False"
    checks = preflight.preflight(
        write_spec(
            engine_name="vllm",
            engine_extra='flags = "--max-model-len 8192 --gpu-memory-utilization 0.92"',
        )
    )
    flags = named(checks, "engine flags")
    assert [c.message for c in flags] == [
        "engine.flags has --max-model-len 8192, but vLLM reports max_model_len = 4096"
    ]


def test_sglang_server_info(engine, write_spec, tmp_path):
    engine.server_info = {
        "context_length": 4096,
        "random_seed": 0,
        "attention_backend": "triton",
        "enable_deterministic_inference": False,
        "disable_radix_cache": False,
        "model_path": "/models/fake",
        "launch_command": "python -m sglang.launch_server --model-path models/fake",
        "internal_states": [{"a": 1}],
    }
    spec = write_spec(
        engine_name="sglang",
        engine_extra='flags = "--model-path models/fake --context-length 4096 '
        '--random-seed 0 --attention-backend triton --enable-deterministic-inference"',
    )
    checks = preflight.preflight(spec)
    flags = named(checks, "engine flags")
    assert [c.message for c in flags] == [
        "engine.flags has --enable-deterministic-inference, but SGLang reports "
        "enable_deterministic_inference = False"
    ]
    assert [c.status for c in named(checks, "context length")] == ["ok"]

    found = engines.configuration(engine.endpoint, "sglang")
    assert found["prefix_caching"] is True
    assert "internal_states" not in found["reported"]
    assert found["reported"]["launch_command"].startswith("python -m sglang")


def test_engines_that_report_nothing_are_not_compared(engine, write_spec):
    checks = preflight.preflight(
        write_spec(engine_name="ollama", engine_extra='flags = "-c 1"')
    )
    assert not named(checks, "engine flags") and not named(checks, "context length")
    assert engines.configuration(engine.endpoint, "hosted")["reported"] is None


# ---- slow token probabilities


def test_logprobs_on_llama_cpp_and_ollama_warn_about_speed(engine, write_spec):
    for name in ("llama.cpp", "ollama"):
        spec = write_spec(
            name.replace(".", ""), engine_name=name, settings="logprobs = true"
        )
        (speed,) = named(preflight.preflight(spec), "speed")
        assert speed.status == "warning"
        assert "19 times slower in one measurement on a GPU" in speed.message
        assert "RTX 4090" not in speed.message
        assert "logprobs = false" in speed.fix
    vllm = write_spec("v", engine_name="vllm", settings="logprobs = true")
    assert not named(preflight.preflight(vllm), "speed")
    plain = write_spec("p", engine_name="llama.cpp")
    assert not named(preflight.preflight(plain), "speed")


# ---- the GGUF weights hash and the split keys

# The hash hermeval 0.1.2 computed for the files below (from its gguf.py).
PLAIN = "7aadd041bd845d0d9e5ced4ac49b1cf9d5b1445f3efcd7930e6be9cd69fa58e6"
MERGED_LEGACY = "03cb1a5636bf39ea472027d78c1b90dccab05023c9ce501056629d65e2210626"
SPLIT = {"split.no": "0", "split.count": "3", "split.tensors.count": "2"}


def test_split_keys_do_not_change_the_weights_hash(tmp_path):
    merged = write_gguf(
        tmp_path / "merged.gguf",
        {"general.name": "tiny", **SPLIT},
        {"a": b"1", "b": b"22"},
    )
    # Ollama's copy: the split keys dropped and the tensors reordered.
    copy = write_gguf(
        tmp_path / "copy.gguf", {"general.name": "tiny"}, {"b": b"22", "a": b"1"}
    )
    # PLAIN is the hash of hermeval 0.1.3 to 0.3, which counted each
    # tensor's padding; it is kept as weights_sha256_padded.
    assert gguf.weights_hash(merged) == gguf.weights_hash(copy)
    assert gguf.weights_hashes(merged)["weights_sha256_padded"] == PLAIN
    assert gguf.weights_hashes(merged)["weights_sha256_legacy"] == MERGED_LEGACY
    # Without split keys the padded and legacy hashes are the same, as before.
    hashes = gguf.weights_hashes(copy)
    assert hashes["weights_sha256_padded"] == hashes["weights_sha256_legacy"] == PLAIN
    # Any other metadata still counts.
    other = write_gguf(
        tmp_path / "other.gguf", {"general.name": "tinier"}, {"a": b"1", "b": b"22"}
    )
    assert gguf.weights_hash(other) != gguf.weights_hash(copy)


def test_a_legacy_pin_still_verifies_and_says_so(engine, write_spec, tmp_path):
    merged = write_gguf(
        tmp_path / "merged.gguf",
        {"general.name": "tiny", **SPLIT},
        {"a": b"1", "b": b"22"},
    )
    engine.model_path = str(merged)
    spec = write_spec(
        engine_name="llama.cpp", model_sha256="", model_weights_sha256=MERGED_LEGACY
    )
    (weights,) = named(preflight.preflight(spec), "weights")
    assert weights.status == "ok"
    current_hash = gguf.weights_hash(merged)
    assert "0.1.2 and earlier" in weights.message and current_hash in weights.message

    engine.answer = lambda question, count: "5"
    directory = run(spec, tmp_path / "results")
    model = json.loads((directory / "manifest.json").read_text())["model"]
    assert model["verified"] is True
    assert model["matched"] == "weights_sha256_legacy"
    assert model["served"]["weights_sha256"] == current_hash

    current = write_spec(
        "now",
        engine_name="llama.cpp",
        model_sha256="",
        model_weights_sha256=current_hash,
    )
    (weights,) = named(preflight.preflight(current), "weights")
    assert weights.message == "the engine loaded the declared weights"
    wrong = write_spec(
        "wrong", engine_name="llama.cpp", model_sha256="", model_weights_sha256="ab"
    )
    assert named(preflight.preflight(wrong), "weights")[0].status == "blocked"


def test_hermeval_weights_prints_both_hashes_only_when_they_differ(tmp_path, capsys):
    merged = write_gguf(
        tmp_path / "merged.gguf",
        {"general.name": "tiny", **SPLIT},
        {"a": b"1", "b": b"22"},
    )
    main(["weights", str(merged)])
    lines = capsys.readouterr().out.splitlines()
    assert lines[1] == f"weights_sha256  {gguf.weights_hash(merged)}"
    assert lines[2].startswith(f"padded          {PLAIN}")
    assert lines[3].startswith(f"legacy          {MERGED_LEGACY}")
    # A file with no padding and no split keys: one weights hash.
    plain = write_gguf(
        tmp_path / "plain.gguf", {"general.name": "tiny"}, {"a": b"1" * 32}
    )
    main(["weights", str(plain)])
    assert len(capsys.readouterr().out.splitlines()) == 2


# ---- hermeval weights on a directory


def test_hermeval_weights_hashes_a_model_directory(tmp_path, capsys):
    model = tmp_path / "model"
    (model / "sub").mkdir(parents=True)
    (model / "config.json").write_text("{}")
    (model / "sub" / "weights.safetensors").write_bytes(b"\0\1")
    (model / "README.md").write_text("not part of the model")
    main(["weights", str(model)])
    assert capsys.readouterr().out == (
        f"sha256          {sha256_model_directory(model)}\n"
        f"all files       {sha256_path(model)}  (the hash before 0.4.0)\n"
    )


# ---- each prompt rendered once


def test_a_run_renders_each_prompt_once(engine, write_spec, tmp_path):
    engine.answer = lambda question, count: "5"
    run(write_spec(engine_name="llama.cpp"), tmp_path / "results")
    assert engine.tokenized == 4  # four questions, rendered for the checklist


def test_prompts_rendered_from_another_spec_are_not_reused(engine, write_spec):
    spec = write_spec(engine_name="llama.cpp")
    checked = {}
    preflight.preflight(spec, keep=checked)
    assert engine.tokenized == 4
    prepare(spec, checked)
    assert engine.tokenized == 4  # reused

    stale = {**checked, "spec": {**checked["spec"], "prompt": {"template": "x"}}}
    prepare(spec, stale)
    assert engine.tokenized == 8  # rendered again
    other = {**checked, "dataset_sha256": "changed"}
    prepare(spec, other)
    assert engine.tokenized == 12


def test_a_run_still_refuses_what_check_blocks(engine, write_spec, tmp_path):
    declared = "0" * 64
    spec = write_spec(engine_name="llama.cpp", tokens_sha256=declared)
    with pytest.raises(ValueError, match="item\\(s\\) to fix"):
        run(spec, tmp_path / "results")
    assert engine.requests == []


# ---- resuming a run that another build started


def stop_on_third(engine):
    def answer(question, count):
        if count == 3:
            raise RuntimeError("engine stopped")
        return "5"

    engine.answer = answer


def test_resuming_with_another_revision_is_refused(engine, write_spec, tmp_path):
    spec = write_spec()
    stop_on_third(engine)
    with pytest.raises(OSError):
        run(spec, tmp_path / "results")
    (directory,) = (tmp_path / "results").iterdir()
    path = directory / "manifest.json"
    stored = json.loads(path.read_text())
    stored["hermeval_revision"] = "0ld"
    path.write_text(json.dumps(stored))

    engine.answer = lambda question, count: "5"
    with pytest.raises(ValueError) as refused:
        run(spec, tmp_path / "results")
    message = str(refused.value)
    assert "\n" not in message
    assert "hermeval revision 0ld" in message and "--resume-anyway" in message
    assert len(engine.requests) == 3  # nothing more was asked

    run(spec, tmp_path / "results", resume_anyway=True)
    after = json.loads(path.read_text())
    assert after["hermeval_revision"] == "0ld"
    (resumed,) = after["resumed_anyway"]
    assert resumed["hermeval_revision"] == manifest.hermeval_revision()
    assert resumed["environment"] == stored["environment"]
    assert len((directory / "responses.jsonl").read_text().splitlines()) == 4

    # A finished run asks nothing more, so there is nothing to refuse.
    run(spec, tmp_path / "results")


def test_resuming_in_another_environment_is_refused(
    engine, write_spec, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("HERMEVAL_NIX_REVISION", "aaaa")
    spec = write_spec()
    stop_on_third(engine)
    with pytest.raises(OSError):
        run(spec, tmp_path / "results")
    monkeypatch.setenv("HERMEVAL_NIX_REVISION", "bbbb")
    engine.answer = lambda question, count: "5"
    with pytest.raises(SystemExit) as refused:
        main(["run", str(spec), "--out", str(tmp_path / "results")])
    assert "environment aaaa, this is bbbb" in str(refused.value)
    main(["run", str(spec), "--out", str(tmp_path / "results"), "--resume-anyway"])
    (directory,) = (tmp_path / "results").iterdir()
    recorded = json.loads((directory / "manifest.json").read_text())
    assert recorded["environment"] == {"nix_revision": "aaaa"}
    assert recorded["resumed_anyway"][0]["environment"] == {"nix_revision": "bbbb"}
    # The change is listed, and a run continued elsewhere is not hermetic.
    assert any("environment" in d for d in recorded["resumed_anyway"][0]["differences"])
    from hermeval import metrics

    found = metrics.final_level(
        {"manifest": {**recorded, "level": "hermetic"}, "passes": []}
    )
    assert found[0] == "verified" and "resumed_anyway" in found[1]


def test_resuming_with_the_same_build_needs_nothing(engine, write_spec, tmp_path):
    spec = write_spec()
    stop_on_third(engine)
    with pytest.raises(OSError):
        run(spec, tmp_path / "results")
    engine.answer = lambda question, count: "5"
    directory = run(spec, tmp_path / "results")
    assert "resumed_anyway" not in json.loads((directory / "manifest.json").read_text())
    assert sha256_file(directory / "responses.jsonl")


def _finished_by(spec, results, version, method=None):
    """A finished run of `spec`, its manifest rewritten as if `version`
    (None: no version recorded) had made it, scored by `method`."""
    directory = run(spec, results)
    path = directory / "manifest.json"
    stored = json.loads(path.read_text())
    if version is None:
        stored.pop("hermeval_version", None)
    else:
        stored["hermeval_version"] = version
    if method is not None:
        stored["task"] = {**(stored.get("task") or {}), "method": method}
    path.write_text(json.dumps(stored))
    return directory


def test_a_finished_run_another_version_made_is_named(
    engine, write_spec, tmp_path, capsys
):
    """#181: `hermeval run` reuses a finished run as it is, so it says which
    version made it; a run of this version is reused without a word."""
    engine.answer = lambda question, count: "5"
    spec = write_spec()
    results = tmp_path / "results"
    directory = _finished_by(spec, results, "0.7.1")
    asked = len(engine.requests)
    capsys.readouterr()
    main(["run", str(spec), "--out", str(results)])
    err = capsys.readouterr().err
    assert (
        f"{directory} was made by hermeval 0.7.1; its stored answers are reused" in err
    )
    assert len(engine.requests) == asked  # nothing more was asked

    other = tmp_path / "other"
    run(spec, other)
    capsys.readouterr()
    main(["run", str(spec), "--out", str(other)])
    assert "was made by" not in capsys.readouterr().err


@pytest.mark.parametrize("version", ["0.7.1", None])
def test_a_finished_run_scored_by_probability_before_0_8_is_refused(
    engine, write_spec, tmp_path, version
):
    """Before 0.8.0 choices were not tokenized as the harness encodes a
    pair, so such a run is reused only with --resume-anyway; a run that
    records no version counts as one of them."""
    engine.answer = lambda question, count: "5"
    spec = write_spec()
    results = tmp_path / "results"
    directory = _finished_by(spec, results, version, "choice_logprob")
    with pytest.raises(ValueError) as refused:
        run(spec, results)
    message = str(refused.value)
    who = "hermeval 0.7.1" if version else "an unknown version"
    assert f"{directory} was scored by answer probability by {who}" in message
    assert "--resume-anyway" in message and "\n" not in message

    told = []
    run(spec, results, resume_anyway=True, notice=told.append)
    assert told == [
        f"{directory} was made by {who}; its stored answers are reused as they "
        "are (--resume-anyway)"
    ]


def test_a_finished_run_scored_by_probability_from_0_8_is_reused(
    engine, write_spec, tmp_path
):
    """0.8.0 and later score pairs as the harness does: only named."""
    engine.answer = lambda question, count: "5"
    spec = write_spec()
    results = tmp_path / "results"
    directory = _finished_by(spec, results, "0.8.0", "choice_logprob")
    told = []
    run(spec, results, notice=told.append)
    assert told == [
        f"{directory} was made by hermeval 0.8.0; its stored answers are reused"
    ]


def test_a_finished_run_of_another_method_is_not_refused(engine, write_spec, tmp_path):
    """Only answer-probability scoring changed in 0.8.0."""
    engine.answer = lambda question, count: "5"
    spec = write_spec()
    results = tmp_path / "results"
    _finished_by(spec, results, "0.7.1", "generate")
    run(spec, results)


def test_batching_on_llama_cpp_or_ollama_is_a_repeatability_warning(engine, write_spec):
    for name in ("llama.cpp", "ollama"):
        spec = write_spec(name.replace(".", ""), engine_name=name, concurrency=4)
        found = [
            c
            for c in named(preflight.preflight(spec), "repeatability")
            if "requests in flight" in c.message
        ]
        assert found and found[0].status == "warning"
        assert ("batching", "concurrency", 1) in found[0].apply


def test_a_summary_gives_the_time_the_run_took(engine, write_spec, tmp_path):
    import json

    from hermeval import run

    directory = run(write_spec(repeats=2), tmp_path / "r")
    summary = json.loads((directory / "summary.json").read_text())
    assert summary["wall_seconds"] is not None
    assert summary["wall_seconds"] <= summary["seconds_total"] + 1


def test_one_llama_cpp_slot_queues_rather_than_batches(engine, write_spec):
    engine.props_extra = {"total_slots": 1}
    spec = write_spec("one", engine_name="llama.cpp", concurrency=4)
    found = [
        c
        for c in named(preflight.preflight(spec), "repeatability")
        if "requests in flight" in c.message
    ]
    assert not found


def test_throughput_leaves_out_a_pause_between_stop_and_continue():
    from hermeval import metrics

    # Two answers of 2 s each, an hour apart (stopped, continued later).
    records = [
        {"finished_at": 1000.0, "seconds": 2.0},
        {"finished_at": 4602.0, "seconds": 2.0},
        # Two in flight together count once.
        {"finished_at": 4603.0, "seconds": 2.0},
    ]
    assert metrics.busy_seconds(records) == pytest.approx(2.0 + 3.0)
