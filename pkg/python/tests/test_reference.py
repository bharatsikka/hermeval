# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The reference server's routes, with a fake model behind them, and a
hermeval run against it as engine "transformers"."""

import json
import os
import sys
import threading
import urllib.error
import urllib.request

import pytest

from hermeval import preflight, reference, run

END = 0


class FakeBackend:
    """Characters as tokens (their code points); the answer is always "5",
    then the end token. Every token's log-probability is -0.5."""

    def __init__(self, answer="5"):
        self.answer = answer
        self.requests = []

    def info(self):
        return {
            "model_path": "/models/fake",
            "dtype": "float32",
            "device": "cpu",
            "device_name": "cpu",
            "context_length": 4096,
            "torch": "test",
            "transformers": "test",
        }

    def encode(self, text, special=True):
        return [ord(c) for c in text]

    def chat(self, messages):
        return self.encode(
            "".join(f"<{m['role']}>{m['content']}" for m in messages) + "<assistant>"
        )

    def piece(self, token):
        return chr(token) if token else "</s>"

    def decode(self, tokens):
        return "".join(chr(t) for t in tokens)

    def is_end(self, token):
        return token == END

    def generate(self, tokens, limit, top):
        self.requests.append(tokens)
        for token in [ord(c) for c in self.answer] + [END]:
            if limit <= 0:
                return
            limit -= 1
            yield token, -0.5, [(token, -0.5), (ord("x"), -2.0)][:top]

    def prompt_logprobs(self, tokens):
        return [None] + [(-1.0, [(t, -1.0)]) for t in tokens[1:]]


@pytest.fixture
def server():
    backend = FakeBackend()
    httpd = reference.make_server(backend, "fake-model", port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", backend
    httpd.shutdown()
    httpd.server_close()


def post(url, body):
    request = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request) as response:
        return response.read()


def test_it_says_what_it_serves_and_how(server):
    base, _ = server
    models = json.loads(urllib.request.urlopen(f"{base}/v1/models").read())
    assert models["data"][0]["root"] == "/models/fake"
    info = json.loads(urllib.request.urlopen(f"{base}/reference/info").read())
    assert info["dtype"] == "float32" and info["batch_size"] == 1
    assert info["prefix_caching"] is False and info["decoding"] == "greedy"
    tokens = json.loads(post(f"{base}/tokenize", {"prompt": "ab"}))
    assert tokens["tokens"] == [97, 98] and tokens["count"] == 2


def test_completions_with_token_probabilities(server):
    base, _ = server
    reply = json.loads(
        post(f"{base}/v1/completions", {"prompt": "Q", "max_tokens": 10, "logprobs": 2})
    )
    choice = reply["choices"][0]
    assert choice["text"] == "5" and choice["finish_reason"] == "stop"
    assert choice["logprobs"]["token_logprobs"] == [-0.5]
    assert choice["logprobs"]["top_logprobs"] == [{"5": -0.5, "x": -2.0}]
    assert reply["usage"] == {"prompt_tokens": 1, "completion_tokens": 1}


def test_a_length_limit_and_a_stop_string(server):
    base, backend = server
    backend.answer = "12345"
    reply = json.loads(post(f"{base}/v1/completions", {"prompt": "Q", "max_tokens": 3}))
    assert reply["choices"][0]["text"] == "123"
    assert reply["choices"][0]["finish_reason"] == "length"
    reply = json.loads(
        post(f"{base}/v1/completions", {"prompt": "Q", "max_tokens": 9, "stop": ["34"]})
    )
    assert reply["choices"][0]["text"] == "12"
    assert reply["choices"][0]["finish_reason"] == "stop"


def test_echo_gives_the_prompts_own_probabilities(server):
    base, _ = server
    reply = json.loads(
        post(
            f"{base}/v1/completions",
            {"prompt": [1, 2, 3], "max_tokens": 0, "echo": True, "logprobs": 1},
        )
    )
    found = reply["choices"][0]["logprobs"]
    assert found["token_logprobs"] == [None, -1.0, -1.0]
    assert found["top_logprobs"][0] is None


def test_several_prompts_in_one_request_as_the_harness_sends_them(server):
    """lm-evaluation-harness's local-completions sends a batch of token
    lists (or of texts), with echo and max_tokens 1 for log-likelihoods,
    and reads the prompt's part of each answer."""
    base, backend = server
    reply = json.loads(
        post(
            f"{base}/v1/completions",
            {
                "prompt": [[1, 2, 3], [4, 5]],
                "max_tokens": 1,
                "echo": True,
                "logprobs": 1,
                "temperature": 0,
            },
        )  # fmt: skip
    )
    first, second = reply["choices"]
    assert (first["index"], second["index"]) == (0, 1)
    # The prompt's tokens first (the first has no probability), then the one
    # generated token.
    assert first["logprobs"]["token_logprobs"] == [None, -1.0, -1.0, -0.5]
    assert second["logprobs"]["token_logprobs"] == [None, -1.0, -0.5]
    assert first["text"] == "\x01\x02\x035"
    assert reply["usage"] == {"prompt_tokens": 5, "completion_tokens": 2}
    texts = json.loads(
        post(f"{base}/v1/completions", {"prompt": ["Q", "R"], "max_tokens": 4})
    )
    assert [c["text"] for c in texts["choices"]] == ["5", "5"]
    assert backend.requests[-2:] == [[ord("Q")], [ord("R")]]


def test_echo_keeps_the_end_token_the_harness_counts_on(server):
    """lm-evaluation-harness sums an echoed reply's log-probabilities from
    the choice's start to the last entry but one, assuming one generated
    token at the end. When the model would end there, that token is the end
    token: it must still be in the reply, or the harness cuts the choice's
    own last token."""
    base, backend = server
    backend.answer = ""  # the model ends at once
    reply = json.loads(
        post(
            f"{base}/v1/completions",
            {"prompt": [[1, 2, 3]], "max_tokens": 1, "echo": True, "logprobs": 1},
        )
    )
    (choice,) = reply["choices"]
    found = choice["logprobs"]
    assert found["token_logprobs"] == [None, -1.0, -1.0, -0.5]
    assert found["tokens"][-1] == "" and choice["finish_reason"] == "stop"
    # What the harness sums for a choice of the last two prompt tokens: all
    # of them, not one short.
    context = 1
    assert sum(found["token_logprobs"][context:-1]) == -2.0
    # Without echo, the end token is still left out of the answer.
    plain = json.loads(post(f"{base}/v1/completions", {"prompt": "Q", "max_tokens": 4}))
    assert (
        plain["choices"][0]["text"] == "" and plain["usage"]["completion_tokens"] == 0
    )


def test_sampling_is_refused(server):
    base, _ = server
    with pytest.raises(urllib.error.HTTPError) as refused:
        post(f"{base}/v1/completions", {"prompt": "Q", "temperature": 0.7})
    assert refused.value.code == 400
    assert b"decodes greedily" in refused.value.read()


def test_streaming_sends_each_token(server):
    base, backend = server
    backend.answer = "42"
    raw = post(
        f"{base}/v1/chat/completions",
        {
            "messages": [{"role": "user", "content": "Q"}],
            "stream": True,
            "max_tokens": 9,
        },
    ).decode()
    events = [line[6:] for line in raw.splitlines() if line.startswith("data: ")]
    assert events[-1] == "[DONE]"
    pieces = [
        json.loads(e)["choices"][0].get("delta", {}).get("content") for e in events[:-1]
    ]
    assert pieces[:2] == ["4", "2"]
    assert json.loads(events[-2])["usage"]["completion_tokens"] == 2


def test_hermeval_runs_against_it_as_the_transformers_engine(
    server, write_spec, tmp_path
):
    base, backend = server
    from hermeval import __version__

    spec = write_spec(
        engine_name="transformers", engine_version=f"hermeval-reference-{__version__}"
    )
    text = spec.read_text()
    old = next(line for line in text.splitlines() if line.startswith("endpoint"))
    spec.write_text(text.replace(old, f'endpoint = "{base}/v1"'))

    checks = preflight.preflight(spec)
    assert not preflight.blocked(checks), [
        c.message for c in checks if c.status == "blocked"
    ]
    precision = [c for c in checks if c.name == "precision"]
    assert any("float32" in c.message and c.basis == "verified" for c in precision)
    repeatable = [c for c in checks if c.name == "repeatability"]
    assert [c.status for c in repeatable] == ["ok"]

    directory = run(spec, tmp_path / "r")
    lines = (directory / "responses.jsonl").read_text().splitlines()
    first = json.loads(lines[0])
    assert first["text"] == "5" and first["correct"] is True
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["engine_configuration"]["reported"]["dtype"] == "float32"
    assert len(backend.requests) == 4


def test_the_command_needs_torch_and_transformers(monkeypatch):
    import builtins

    real = builtins.__import__

    def without_torch(name, *arguments, **named):
        if name in ("torch", "transformers"):
            raise ImportError(name)
        return real(name, *arguments, **named)

    monkeypatch.setattr(builtins, "__import__", without_torch)
    with pytest.raises(SystemExit, match="hermeval\\[reference\\]"):
        reference.TransformersBackend("/models/fake")


def test_no_kernels_come_from_the_hub(monkeypatch):
    # transformers downloads kernels from the Hugging Face Hub for some
    # layers unless USE_HUB_KERNELS is NO; the reference engine turns that
    # off before the model loads, even when the environment says YES.
    import types

    seen = {}

    class Model:
        generation_config = types.SimpleNamespace(eos_token_id=2)
        config = types.SimpleNamespace(max_position_embeddings=32)

        def to(self, device):
            return self

        def eval(self):
            return self

    def model_from_pretrained(path, **named):
        seen["model"] = os.environ.get("USE_HUB_KERNELS")
        return Model()

    def tokenizer_from_pretrained(path):
        seen["tokenizer"] = os.environ.get("USE_HUB_KERNELS")
        return types.SimpleNamespace(eos_token_id=2)

    torch = types.ModuleType("torch")
    torch.__version__ = "0.0-fake"
    torch.float32 = "float32"
    torch.use_deterministic_algorithms = lambda on: None
    torch.cuda = types.SimpleNamespace(is_available=lambda: False)
    transformers = types.ModuleType("transformers")
    transformers.__version__ = "0.0-fake"
    transformers.AutoTokenizer = types.SimpleNamespace(
        from_pretrained=tokenizer_from_pretrained
    )
    transformers.AutoModelForCausalLM = types.SimpleNamespace(
        from_pretrained=model_from_pretrained
    )
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    monkeypatch.setenv("USE_HUB_KERNELS", "YES")
    monkeypatch.setenv("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

    reference.TransformersBackend("/models/fake")
    assert seen == {"model": "NO", "tokenizer": "NO"}
