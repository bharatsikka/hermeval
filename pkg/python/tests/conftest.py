"""A fake engine: an OpenAI-compatible server that answers from a function."""

import json
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeEngine:
    def __init__(self):
        self.requests = []
        # The weights file the engine says it loaded (/props, /api/show).
        self.model_path = None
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
                    self._send({"model_path": engine.model_path})
                else:
                    self._send({"data": [{"id": "fake-model"}]})

            def do_POST(self):
                length = int(self.headers["Content-Length"])
                body = json.loads(self.rfile.read(length))
                if self.path == "/api/show":
                    self._send({"modelfile": f"# shown\nFROM {engine.model_path}\n"})
                    return
                engine.requests.append(body)
                question = body["messages"][-1]["content"]
                text = engine.answer(question, len(engine.requests))
                self._send(
                    {
                        "choices": [
                            {
                                "message": {"role": "assistant", "content": text},
                                "finish_reason": "stop",
                            }
                        ]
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
        engine_version="1",
        dataset_sha256="",
        engine_name="fake",
        model_sha256="aa",
        model_weights_sha256="",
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
template = "Question: {{question}}"

[settings]
temperature = 0.0
seed = 0
context_length = 4096

[determinism]
repeats = {repeats}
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
