# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""A fake engine: an OpenAI-compatible server that answers from a function."""

import json
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import hermeval  # noqa: E402

# The suites of the hermeval the tests import (the source tree, or the
# installed package in the Nix build).
SUITES = Path(hermeval.__file__).parent / "suites"


def _suites_state() -> dict[str, bytes]:
    """Every file under the shipped suites, by path, with its content."""
    return {
        str(path.relative_to(SUITES)): path.read_bytes()
        for path in sorted(SUITES.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


@pytest.fixture(autouse=True, scope="session")
def _shipped_suites_unchanged():
    """The shipped suites (their locks, prompt pins and task files) are what
    results are compared against: no test may change them. Fails the run if
    one did, naming the files."""
    before = _suites_state()
    yield
    after = _suites_state()
    changed = sorted(
        name
        for name in before.keys() | after.keys()
        if before.get(name) != after.get(name)
    )
    assert not changed, f"a test changed the shipped suites: {', '.join(changed[:10])}"


class FakeEngine:
    def __init__(self):
        self.requests = []
        # How many of the next streamed answers to cut off part-way, with no
        # finish reason and no [DONE], as a dropped connection does.
        self.cut_streams = 0
        # The weights file the engine says it loaded (/props, /api/show).
        self.model_path = None
        self.version = "b77-test"
        # Ollama: what the model's Modelfile sets.
        self.parameters = ""
        # The log-probability reported for every generated token.
        self.logprob = -0.1
        # Tokens the engine adds to a prompt on its own (a hidden BOS).
        self.extra_prompt_tokens = 0
        # A hosted service: the key it wants, the provider it names, and the
        # fingerprint it reports for the n-th request.
        self.key = None
        self.provider = None
        self.fingerprint = lambda count: "fp_test"
        # Streaming: seconds between pieces.
        self.token_delay = 0.0
        # The paths finished text was sent to, and whether completions give
        # token probabilities in the older format (vLLM, SGLang).
        self.paths = []
        self.legacy_logprobs = False
        # Reply with something that is not JSON.
        self.broken_reply = False
        # vLLM names what it loaded as `root` in /v1/models; SGLang names it
        # in /get_model_info, and gives only the served name as `root`.
        self.root = None
        self.sglang_model_path = None
        # How the engine says it was started: llama.cpp's slot settings and
        # other /props fields, vLLM's model card fields and /metrics text,
        # SGLang's /server_info. None: the engine has no such endpoint.
        self.slot = {}
        self.props_extra = {}
        self.card_extra = {}
        # Ollama's /api/show fields beyond the Modelfile (model_info).
        self.show_extra = {}
        self.metrics = None
        self.server_info = None
        # Requests to /tokenize, to count how often prompts are rendered.
        self.tokenized = 0
        # A start token: text that begins with it is tokenized as token 1,
        # and an engine that adds its own puts token 1 first as well.
        self.start_token = None
        self.adds_start = False
        # Prompt log-probabilities (vLLM's completions with echo, SGLang's
        # /generate): the log-probability of the character at `position` of
        # the prompt text, given the text. False: the engine does not
        # report them (an older version).
        self.prompt_logprob = lambda text, position: -1.0
        self.prompt_logprobs = True
        self.scored = []
        self.loaded = False
        self.unloads = 0
        # To see how many requests are in flight at once.
        self.delay = 0.0
        self.lock = threading.Lock()
        self.in_flight = 0
        self.most_in_flight = 0
        # question text -> answer text; tests replace this.
        self.answer = lambda question, count: "The answer is 0"
        engine = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *arguments):
                pass

            def _refused(self):
                """A hosted service without the right key answers 401."""
                if engine.key is None:
                    return False
                if self.headers.get("Authorization") == f"Bearer {engine.key}":
                    return False
                self.send_response(401)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return True

            def _stream(self, pieces):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if engine.cut_streams > 0:
                    engine.cut_streams -= 1
                    for piece in pieces[: max(1, len(pieces) // 3)]:
                        self.wfile.write(f"data: {json.dumps(piece)}\n\n".encode())
                    self.wfile.flush()
                    return
                for piece in pieces:
                    self.wfile.write(f"data: {json.dumps(piece)}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(engine.token_delay)
                self.wfile.write(b"data: [DONE]\n\n")

            def _raw(self, body):
                """Finished text: OpenAI-style completions, or Ollama's
                native API (one JSON object per line when streamed)."""
                engine.requests.append(body)
                engine.paths.append(self.path)
                prompt = body["prompt"]
                tokens_sent = isinstance(prompt, list)
                if isinstance(prompt, list):
                    # Tokens (llama.cpp): characters' code points, 1 the start.
                    prompt = "".join(chr(t) for t in prompt if t != 1)
                text = engine.answer(prompt, len(engine.requests))
                count = len(prompt) + engine.extra_prompt_tokens
                start = engine.start_token
                if self.path == "/api/generate" and start:
                    # Ollama counts tokens: the start token is one; it adds one
                    # when the text has none, and with adds_start always.
                    has = prompt.startswith(start)
                    rest = prompt[len(start) :] if has else prompt
                    count = len(rest) + 1 + (1 if has and engine.adds_start else 0)
                elif self.path == "/v1/completions" and start and not tokens_sent:
                    # Text (SGLang): the start token is one token, and an
                    # engine with adds_start puts its own before the text.
                    count = (
                        len(prompt)
                        - prompt.count(start) * (len(start) - 1)
                        + (1 if engine.adds_start else 0)
                        + engine.extra_prompt_tokens
                    )

                def token(character):
                    return {
                        "token": character,
                        "bytes": list(character.encode()),
                        "logprob": engine.logprob,
                        "top_logprobs": [
                            {"token": character, "logprob": engine.logprob}
                        ],
                    }

                if self.path == "/api/generate":
                    pieces = [
                        {
                            "response": c,
                            **(
                                {"logprobs": [token(c)]} if body.get("logprobs") else {}
                            ),
                            "done": False,
                        }
                        for c in text
                    ]
                    last = {
                        "model": body["model"],
                        "response": "",
                        "done": True,
                        "done_reason": "stop",
                        "prompt_eval_count": count,
                        "eval_count": len(text),
                        "context": [1, 2, 3],
                    }
                    if body.get("stream"):
                        self.send_response(200)
                        self.send_header("Content-Type", "application/x-ndjson")
                        self.end_headers()
                        for piece in [*pieces, last]:
                            self.wfile.write((json.dumps(piece) + "\n").encode())
                        return
                    whole = {**last, "response": text}
                    if body.get("logprobs"):
                        whole["logprobs"] = [token(c) for c in text]
                    self._send(whole)
                    return
                choice = {"index": 0, "text": text, "finish_reason": "stop"}
                if body.get("logprobs"):
                    if engine.legacy_logprobs:  # vLLM, SGLang
                        choice["logprobs"] = {
                            "tokens": list(text),
                            "token_logprobs": [engine.logprob] * len(text),
                            "top_logprobs": [{c: engine.logprob} for c in text],
                        }
                    else:  # llama.cpp
                        choice["logprobs"] = {"content": [token(c) for c in text]}
                self._send(
                    {
                        "model": body["model"],
                        "choices": [choice],
                        "usage": {
                            "prompt_tokens": count,
                            "completion_tokens": len(text),
                        },
                    }
                )

            def _prompt_logprobs(self, body):
                """The log-probability of every token of a prompt given as
                token ids, as vLLM (echo) and SGLang (/generate) report it."""
                engine.scored.append(body)
                ids = body.get("input_ids") or body["prompt"]
                text = "".join(chr(i) for i in ids)
                values = [None] + [
                    engine.prompt_logprob(text, i) for i in range(1, len(ids))
                ]
                if not engine.prompt_logprobs:
                    values = [None] * len(ids)
                if self.path == "/generate":
                    self._send(
                        {
                            "text": "",
                            "meta_info": {
                                "prompt_tokens": len(ids),
                                "input_token_logprobs": [
                                    [v, i, chr(i)] for v, i in zip(values, ids)
                                ],
                                "input_top_logprobs": [None]
                                + [
                                    [[v, i, chr(i)]]
                                    for v, i in zip(values[1:], ids[1:])
                                ],
                            },
                        }
                    )
                    return
                logprobs = {
                    "tokens": [chr(i) for i in ids],
                    "token_logprobs": values,
                    "top_logprobs": [None]
                    + [{chr(i): v} for v, i in zip(values[1:], ids[1:])],
                    "text_offset": list(range(len(ids))),
                }
                self._send(
                    {
                        "model": body["model"],
                        "choices": [
                            {
                                "index": 0,
                                "text": text,
                                "finish_reason": "length",
                                "logprobs": logprobs
                                if engine.prompt_logprobs
                                else None,
                            }
                        ],
                        "usage": {"prompt_tokens": len(ids), "completion_tokens": 0},
                    }
                )

            def _send(self, payload):
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self._refused():
                    return
                if self.path == "/props":
                    self._send(
                        {
                            "model_path": engine.model_path,
                            "build_info": engine.version,
                            "chat_template": "<{role}>{content}</{role}>",
                            "bos_token": "<s>",
                            "default_generation_settings": {
                                "params": {"repeat_penalty": 1.0, "top_k": 40},
                                **engine.slot,
                            },
                            **engine.props_extra,
                        }
                    )
                elif self.path in ("/metrics", "/server_info"):
                    found = (
                        engine.metrics
                        if self.path == "/metrics"
                        else engine.server_info
                    )
                    if found is None:
                        self.send_response(404)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    elif isinstance(found, str):
                        data = found.encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/plain")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                    else:
                        self._send(found)
                elif self.path in ("/api/version", "/version"):
                    self._send({"version": engine.version})
                elif self.path == "/get_model_info":
                    self._send({"model_path": engine.sglang_model_path})
                elif self.path == "/api/ps":
                    loaded = [{"name": "fake-model:latest"}] if engine.loaded else []
                    self._send({"models": loaded})
                else:
                    model = {"id": "fake-model", **engine.card_extra}
                    if engine.root:
                        model["root"] = engine.root
                    self._send({"data": [model]})

            def do_POST(self):
                length = int(self.headers["Content-Length"])
                body = json.loads(self.rfile.read(length))
                if self._refused():
                    return
                if self.path == "/api/show":
                    self._send(
                        {
                            "modelfile": f"# shown\nFROM {engine.model_path}\n",
                            "parameters": engine.parameters,
                            "template": "{{ .Prompt }}",
                            **engine.show_extra,
                        }
                    )
                    return
                if self.path == "/apply-template":
                    # A chat template: each message between markers.
                    text = "".join(
                        f"<{m['role']}>{m['content']}</{m['role']}>"
                        for m in body["messages"]
                    )
                    self._send({"prompt": text + "<assistant>"})
                    return
                if self.path == "/tokenize":
                    engine.tokenized += 1
                    # A tokenizer: one token per character. llama.cpp sends
                    # the rendered text, vLLM the chat messages. Asked for
                    # special tokens, it starts with a BOS (token 1).
                    text = (
                        body["content"]
                        if "content" in body
                        else body["prompt"]
                        if "prompt" in body
                        else "".join(m["content"] for m in body["messages"])
                    )
                    bos = [1] if body.get("add_special_tokens") else []
                    start = engine.start_token
                    if start and text.startswith(start):
                        bos += [1]
                        text = text[len(start) :]
                    if engine.adds_start:
                        bos = [1] + bos
                    self._send({"tokens": bos + [ord(c) for c in text]})
                    return
                if self.path == "/generate" or (
                    self.path == "/v1/completions" and body.get("echo")
                ):
                    self._prompt_logprobs(body)
                    return
                if self.path == "/api/generate" and "prompt" not in body:
                    engine.unloads += 1
                    engine.loaded = False
                    self._send({"done": True})
                    return
                if self.path in ("/v1/completions", "/api/generate"):
                    self._raw(body)
                    return
                engine.loaded = True
                with engine.lock:
                    engine.in_flight += 1
                    engine.most_in_flight = max(engine.most_in_flight, engine.in_flight)
                time.sleep(engine.delay)
                with engine.lock:
                    engine.in_flight -= 1
                engine.requests.append(body)
                if engine.broken_reply:
                    data = b"<html>not json</html>"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                question = body["messages"][-1]["content"]
                text = engine.answer(question, len(engine.requests))

                def token(character):
                    return {
                        "token": character,
                        "bytes": list(character.encode()),
                        "logprob": engine.logprob,
                        "top_logprobs": [
                            {"token": character, "logprob": engine.logprob},
                            {"token": "?", "logprob": -5.0},
                        ],
                    }

                usage = {
                    "prompt_tokens": len(question) + engine.extra_prompt_tokens,
                    "completion_tokens": len(text),
                }
                who = {
                    "model": body["model"],
                    "system_fingerprint": engine.fingerprint(len(engine.requests)),
                }
                if engine.provider:
                    who["provider"] = engine.provider
                if body.get("stream"):
                    # One piece per character, then the counts, as engines do.
                    pieces = [
                        {
                            **who,
                            "choices": [
                                {
                                    "index": 0,
                                    "delta": {"content": character},
                                    "finish_reason": None,
                                    **(
                                        {"logprobs": {"content": [token(character)]}}
                                        if body.get("logprobs")
                                        else {}
                                    ),
                                }
                            ],
                        }
                        for character in text
                    ]
                    pieces.append(
                        {
                            **who,
                            "choices": [
                                {"index": 0, "delta": {}, "finish_reason": "stop"}
                            ],
                        }
                    )
                    pieces.append({**who, "choices": [], "usage": usage})
                    self._stream(pieces)
                    return
                choice = {
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
                if body.get("logprobs"):
                    # One token per character, each with two candidates, and
                    # an end-of-answer token with no text, as llama.cpp sends.
                    content = [token(character) for character in text]
                    content.append({"token": "", "bytes": [], "logprob": -0.01})
                    choice["logprobs"] = {"content": content}
                self._send({**who, "choices": [choice], "usage": usage})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture(autouse=True)
def private_cache(tmp_path, monkeypatch):
    """hermeval's cache (the installation id) in the test's own folder, never
    the user's."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))


@pytest.fixture
def engine():
    fake = FakeEngine()
    yield fake
    fake.server.shutdown()


DATASET = [
    {"question": "What is 2 + 3?", "answer": "2 + 3 = 5\n#### 5"},
    {"question": "What is 10 * 100?", "answer": "#### 1,000"},
    {"question": "What is 7 - 9?", "answer": "#### -2"},
    {"question": "What is 1 / 2?", "answer": "#### 0.5"},
]


@pytest.fixture
def write_spec(tmp_path, engine):
    """Write a dataset and a spec that points at the fake engine."""
    dataset = tmp_path / "data.jsonl"
    dataset.write_text("".join(json.dumps(item) + "\n" for item in DATASET))

    def write(
        name="example",
        repeats=1,
        engine_version="77",
        dataset_sha256="",
        engine_name="hosted",
        model_sha256="aa",
        model_weights_sha256="",
        template="Question: {question}",
        tokens_sha256="",
        concurrency=1,
        cold_start="false",
        settings="",
        seeds="",
        engine_extra="",
        local_extra="",
        prompt_extra="",
    ):
        path = tmp_path / f"{name}.toml"
        path.write_text(
            f"""
[run]
name = "{name}"

[local]
endpoint = "{engine.endpoint}"
dataset_path = "data.jsonl"
{local_extra}

[engine]
name = "{engine_name}"
version = "{engine_version}"
{engine_extra}

[model]
name = "fake-model"
format = "none"
sha256 = "{model_sha256}"
weights_sha256 = "{model_weights_sha256}"

[dataset]
name = "sums"
sha256 = "{dataset_sha256}"

[prompt]
system = "Answer with a number."
template = "{template}"
tokens_sha256 = "{tokens_sha256}"
{prompt_extra}

[settings]
temperature = 0.0
seed = 0
context_length = 4096
{settings}

[determinism]
repeats = {repeats}
cold_start = {cold_start}
{seeds}

[batching]
concurrency = {concurrency}
"""
        )
        return path

    return write


def _string(text):
    data = text.encode()
    return struct.pack("<Q", len(data)) + data


def write_gguf(path, metadata, tensors):
    """A small GGUF file. `metadata`: {key: text}; `tensors`: {name: bytes}.

    Entries are written in the order given.
    """
    header = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(metadata))
    for key, value in metadata.items():
        header += _string(key) + struct.pack("<I", 8) + _string(value)
    data = b""
    for name, content in tensors.items():
        header += _string(name) + struct.pack("<IQIQ", 1, len(content), 24, len(data))
        data += content + b"\0" * (-len(content) % 32)
    header += b"\0" * (-len(header) % 32)
    path.write_bytes(header + data)
    return path


@pytest.fixture(autouse=True)
def _online_again():
    """`hermeval --offline` sets HERMEVAL_OFFLINE for the process; a test
    that runs it must not leave later tests offline."""
    import os

    os.environ.pop("HF_HUB_OFFLINE", None)
    yield
    os.environ.pop("HERMEVAL_OFFLINE", None)
