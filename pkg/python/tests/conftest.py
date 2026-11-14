"""A fake engine: an OpenAI-compatible server that answers from a function."""

import json
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeEngine:
    def __init__(self):
        self.requests = []
        # The weights file the engine says it loaded (/props, /api/show).
        self.model_path = None
        self.version = "b77-test"
        # Ollama: what the model's Modelfile sets.
        self.parameters = ""
        # The log-probability reported for every generated token.
        self.logprob = -0.1
        # Tokens the engine adds to a prompt on its own (a hidden BOS).
        self.extra_prompt_tokens = 0
        # vLLM and SGLang name what they loaded as `root` in /v1/models.
        self.root = None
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

            def _send(self, payload):
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/props":
                    self._send(
                        {
                            "model_path": engine.model_path,
                            "build_info": engine.version,
                            "chat_template": "<{role}>{content}</{role}>",
                            "bos_token": "<s>",
                            "default_generation_settings": {
                                "params": {"repeat_penalty": 1.0, "top_k": 40}
                            },
                        }
                    )
                elif self.path in ("/api/version", "/version"):
                    self._send({"version": engine.version})
                elif self.path == "/api/ps":
                    loaded = [{"name": "fake-model:latest"}] if engine.loaded else []
                    self._send({"models": loaded})
                else:
                    model = {"id": "fake-model"}
                    if engine.root:
                        model["root"] = engine.root
                    self._send({"data": [model]})

            def do_POST(self):
                length = int(self.headers["Content-Length"])
                body = json.loads(self.rfile.read(length))
                if self.path == "/api/show":
                    self._send(
                        {
                            "modelfile": f"# shown\nFROM {engine.model_path}\n",
                            "parameters": engine.parameters,
                            "template": "{{ .Prompt }}",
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
                    # A tokenizer: one token per character. llama.cpp sends
                    # the rendered text, vLLM the chat messages.
                    text = body.get("content") or "".join(
                        m["content"] for m in body["messages"]
                    )
                    self._send({"tokens": [ord(c) for c in text]})
                    return
                if self.path == "/api/generate":
                    engine.unloads += 1
                    engine.loaded = False
                    self._send({"done": True})
                    return
                engine.loaded = True
                with engine.lock:
                    engine.in_flight += 1
                    engine.most_in_flight = max(engine.most_in_flight, engine.in_flight)
                time.sleep(engine.delay)
                with engine.lock:
                    engine.in_flight -= 1
                engine.requests.append(body)
                question = body["messages"][-1]["content"]
                text = engine.answer(question, len(engine.requests))
                choice = {
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
                if body.get("logprobs"):
                    # One token per character, each with two candidates.
                    choice["logprobs"] = {
                        "content": [
                            {
                                "token": character,
                                "logprob": engine.logprob,
                                "top_logprobs": [
                                    {"token": character, "logprob": engine.logprob},
                                    {"token": "?", "logprob": -5.0},
                                ],
                            }
                            for character in text
                        ]
                    }
                self._send(
                    {
                        "choices": [choice],
                        "usage": {
                            "prompt_tokens": len(question) + engine.extra_prompt_tokens,
                            "completion_tokens": len(text),
                        },
                    }
                )

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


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
        engine_name="fake",
        model_sha256="aa",
        model_weights_sha256="",
        template="Question: {question}",
        tokens_sha256="",
        concurrency=1,
        cold_start="false",
        settings="",
        seeds="",
    ):
        path = tmp_path / f"{name}.toml"
        path.write_text(
            f"""
[run]
name = "{name}"

[local]
endpoint = "{engine.endpoint}"
dataset_path = "data.jsonl"

[engine]
name = "{engine_name}"
version = "{engine_version}"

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
