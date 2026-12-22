# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""A reference engine: Hugging Face transformers, one request at a time.

Pape et al. and Masoudian et al. compare every engine with plain
transformers, the slowest and simplest way to run a model: no batching, no
caching across requests, no custom kernels. `hermeval reference-server`
serves a model that way, by default in fp32 (the precision Yuan et al.
recommend for a single greedy run), so that runs on other engines can be
compared with it like any other run:

    hermeval reference-server models/Qwen2.5-1.5B-Instruct --port 8100

It answers on the routes hermeval uses with vLLM (`/v1/models`,
`/tokenize`, `/v1/completions` with token probabilities, `echo` for
multiple choice by probability, and `/v1/chat/completions`), and says how
it runs at `/reference/info` (precision, device, library versions), which
the checklist reads. Requests are served one at a time, so a request never
shares a batch. Decoding is greedy only: a request with a temperature above
0 is refused.

It needs PyTorch and transformers, which hermeval does not install:
`pip install "hermeval[reference]"`. A lock file that pins them
(`engines/transformers/uv.lock`) is to be made at the first GPU session; it
has not been run on a GPU yet.

The server only routes and formats; the model sits behind `Backend`, so
the routes are tested with a small fake backend.
"""

import json
import os
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Protocol

DTYPES = ("float32", "bfloat16", "float16")


class Backend(Protocol):
    """What the server needs of a model."""

    def info(self) -> dict[str, Any]: ...
    def encode(self, text: str, special: bool = True) -> list[int]: ...
    def chat(self, messages: list[dict[str, str]]) -> list[int]: ...
    def piece(self, token: int) -> str: ...
    def decode(self, tokens: list[int]) -> str: ...
    def is_end(self, token: int) -> bool: ...
    def generate(
        self, tokens: list[int], limit: int, top: int
    ) -> Iterator[tuple[int, float, list[tuple[int, float]]]]: ...
    def prompt_logprobs(
        self, tokens: list[int]
    ) -> list[tuple[float, list[tuple[int, float]]] | None]: ...


class TransformersBackend:
    """A model loaded with transformers. Greedy decoding with the model's
    own key-value cache within a request, nothing kept between requests,
    and PyTorch's deterministic algorithms."""

    def __init__(self, path: str, dtype: str = "float32", device: str | None = None):
        try:
            import torch
            import transformers
        except ImportError as error:
            raise SystemExit(
                "hermeval reference-server needs PyTorch and transformers: "
                'pip install "hermeval[reference]"'
            ) from error
        if dtype not in DTYPES:
            raise ValueError(f"dtype must be one of {', '.join(DTYPES)}, not {dtype}")
        # No kernels from the Hugging Face Hub: transformers (5.25 and later)
        # downloads and runs them for some layers (FP8 and NVFP4 among
        # them) unless this is NO, and hermeval neither pins nor records
        # them. transformers reads it each time it would load one, so
        # setting it here, before the model loads, is enough. It overrides
        # a YES in the environment: the reference engine runs no custom
        # kernels.
        os.environ["USE_HUB_KERNELS"] = "NO"
        self.torch = torch
        # Deterministic algorithms only: an operation without one raises an
        # error rather than giving answers that may not repeat. cuBLAS needs
        # this workspace setting to be deterministic (PyTorch's
        # reproducibility notes); it must be set before CUDA starts.
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        torch.use_deterministic_algorithms(True)
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.path = path
        self.dtype = dtype
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(path)
        self.model = transformers.AutoModelForCausalLM.from_pretrained(
            path, torch_dtype=getattr(torch, dtype)
        ).to(self.device)
        self.model.eval()
        self.versions = {
            "torch": torch.__version__,
            "transformers": transformers.__version__,
        }
        ends = self.model.generation_config.eos_token_id
        self.ends = set(ends if isinstance(ends, list) else [ends] if ends else [])
        if self.tokenizer.eos_token_id is not None:
            self.ends.add(self.tokenizer.eos_token_id)

    def info(self) -> dict[str, Any]:
        torch = self.torch
        return {
            "model_path": self.path,
            "dtype": self.dtype,
            "device": self.device,
            "device_name": torch.cuda.get_device_name(0)
            if self.device.startswith("cuda")
            else "cpu",
            "context_length": getattr(
                self.model.config, "max_position_embeddings", None
            ),
            **self.versions,
        }

    def encode(self, text: str, special: bool = True) -> list[int]:
        return list(self.tokenizer(text, add_special_tokens=special)["input_ids"])

    def chat(self, messages: list[dict[str, str]]) -> list[int]:
        return list(
            self.tokenizer.apply_chat_template(
                messages, add_generation_prompt=True, tokenize=True
            )
        )

    def piece(self, token: int) -> str:
        return self.tokenizer.decode([token])

    def decode(self, tokens: list[int]) -> str:
        return self.tokenizer.decode(tokens)

    def is_end(self, token: int) -> bool:
        return token in self.ends

    def _distribution(self, logits, top: int) -> tuple[int, float, list]:
        logprobs = self.torch.log_softmax(logits.float(), dim=-1)
        token = int(self.torch.argmax(logprobs))
        values, indices = self.torch.topk(logprobs, max(top, 1))
        alternatives = [
            (int(i), float(v)) for v, i in zip(values, indices, strict=True)
        ]
        return token, float(logprobs[token]), alternatives[:top]

    def generate(self, tokens, limit, top):
        torch = self.torch
        with torch.no_grad():
            ids = torch.tensor([tokens], device=self.device)
            out = self.model(input_ids=ids, use_cache=True)
            for _ in range(limit):
                token, logprob, alternatives = self._distribution(
                    out.logits[0, -1], top
                )
                yield token, logprob, alternatives
                if self.is_end(token):
                    return
                out = self.model(
                    input_ids=torch.tensor([[token]], device=self.device),
                    past_key_values=out.past_key_values,
                    use_cache=True,
                )

    def prompt_logprobs(self, tokens):
        torch = self.torch
        with torch.no_grad():
            logits = self.model(torch.tensor([tokens], device=self.device)).logits[0]
            logprobs = torch.log_softmax(logits.float(), dim=-1)
        found: list = [None]
        for position in range(1, len(tokens)):
            row = logprobs[position - 1]
            best = int(torch.argmax(row))
            found.append((float(row[tokens[position]]), [(best, float(row[best]))]))
        return found


def make_server(
    backend: Backend, served_name: str, host: str = "127.0.0.1", port: int = 8100
) -> ThreadingHTTPServer:
    """The HTTP server. Requests that use the model are served one at a time
    (a lock around the backend), so none shares a batch with another."""
    from hermeval import __version__

    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *arguments):  # quiet
            pass

        def _send(self, payload: Any, status: int = 200) -> None:
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _refuse(self, message: str, status: int = 400) -> None:
            self._send(
                {"error": {"message": message, "type": "invalid_request"}}, status
            )

        def do_GET(self):
            info = backend.info()
            if self.path == "/v1/models":
                self._send(
                    {
                        "object": "list",
                        "data": [
                            {
                                "id": served_name,
                                "object": "model",
                                "root": info["model_path"],
                                "max_model_len": info.get("context_length"),
                            }
                        ],
                    }
                )
            elif self.path == "/version":
                self._send({"version": f"hermeval-reference-{__version__}"})
            elif self.path == "/reference/info":
                self._send(
                    {
                        **info,
                        "engine": "hermeval reference-server",
                        "hermeval": __version__,
                        "batch_size": 1,
                        "decoding": "greedy",
                        "prefix_caching": False,
                    }
                )
            else:
                self._refuse(f"no route {self.path}", 404)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                self._refuse("the body is not JSON")
                return
            try:
                with lock:
                    if self.path == "/tokenize":
                        self._tokenize(body)
                    elif self.path == "/v1/completions":
                        self._complete(body, chat=False)
                    elif self.path == "/v1/chat/completions":
                        self._complete(body, chat=True)
                    else:
                        self._refuse(f"no route {self.path}", 404)
            except (KeyError, TypeError, ValueError) as error:
                self._refuse(str(error))

        def _tokenize(self, body: dict) -> None:
            if "messages" in body:
                tokens = backend.chat(body["messages"])
            else:
                tokens = backend.encode(
                    body["prompt"], body.get("add_special_tokens", True)
                )
            self._send(
                {
                    "tokens": tokens,
                    "count": len(tokens),
                    "max_model_len": backend.info().get("context_length"),
                }
            )

        def _complete(self, body: dict, chat: bool) -> None:
            if float(body.get("temperature") or 0.0) != 0.0:
                self._refuse(
                    "the reference server decodes greedily: set temperature = 0"
                )
                return
            limit = int(body.get("max_tokens", 16))
            if chat:
                top = int(body.get("top_logprobs") or 0) if body.get("logprobs") else 0
            else:
                top = int(body.get("logprobs") or 0)
            stops = body.get("stop") or []
            stops = [stops] if isinstance(stops, str) else list(stops)
            if chat:
                prompt = backend.chat(body["messages"])
            else:
                prompts = _prompts(backend, body["prompt"])
                if len(prompts) > 1 or _batched(body["prompt"]):
                    # Several prompts in one request, as the OpenAI API and
                    # lm-evaluation-harness's local-completions send them:
                    # answered one at a time, in order, so each answer is
                    # the one it would get alone.
                    if body.get("stream"):
                        self._refuse(
                            "streaming answers to several prompts is not supported"
                        )
                        return
                    self._send(
                        _batch(
                            [
                                _completion(
                                    backend,
                                    served_name,
                                    one,
                                    limit,
                                    top,
                                    stops,
                                    bool(body.get("echo")),
                                )
                                for one in prompts
                            ]
                        )
                    )
                    return
                (prompt,) = prompts
                if body.get("echo"):
                    self._send(
                        _completion(
                            backend, served_name, prompt, limit, top, stops, True
                        )
                    )
                    return
            pieces = _decode(backend, prompt, limit, max(top, 1), stops)
            if body.get("stream"):
                self._stream(pieces, prompt, chat, top)
            else:
                self._send(_whole(served_name, pieces, prompt, chat, top))

        def _stream(self, pieces, prompt, chat: bool, top: int) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            count, finish = 0, "length"
            for token, text, logprob, alternatives, reason in pieces:
                if reason:
                    finish = reason
                if token is None:
                    continue
                count += 1
                entry = _token_entry(text, logprob, alternatives, top)
                if chat:
                    choice = {
                        "index": 0,
                        "delta": {"content": text},
                        "logprobs": {"content": [entry]} if top else None,
                    }
                else:
                    choice = {
                        "index": 0,
                        "text": text,
                        "logprobs": _legacy([entry]) if top else None,
                    }
                self._event({"choices": [choice]})
            self._event(
                {
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": finish,
                            **({"delta": {}} if chat else {"text": ""}),
                        }
                    ],
                    "usage": {"prompt_tokens": len(prompt), "completion_tokens": count},
                }
            )
            self.wfile.write(b"data: [DONE]\n\n")

        def _event(self, payload: dict) -> None:
            self.wfile.write(b"data: " + json.dumps(payload).encode() + b"\n\n")
            self.wfile.flush()

    return ThreadingHTTPServer((host, port), Handler)


def _decode(backend, prompt, limit, top, stops, keep_end=False):
    """(token, text, logprob, alternatives, finish) for each generated token,
    then a last entry with the finish reason. Generation stops at the end
    token (not included, as other engines do, unless `keep_end`: then it is
    an entry with no text, as vLLM's echo gives it), at a stop string (the
    answer is cut before it), or at the limit. Tokens whose text could be
    the start of a stop string are held back until it is clear whether it
    is one."""
    produced: list[int] = []
    held: list[tuple] = []  # (token, logprob, alternatives) not yet sent
    sent = 0  # characters of the answer already sent

    def entries(upto: int):
        nonlocal sent
        # Each held token gets its own new text, cut at `upto` characters.
        done: list[int] = produced[: len(produced) - len(held)]
        for token, logprob, alternatives in held:
            done.append(token)
            text = backend.decode(done)[:upto]
            if len(text) > sent:
                yield (
                    token,
                    text[sent:],
                    logprob,
                    [(backend.piece(i), v) for i, v in alternatives],
                    None,
                )
                sent = len(text)

    for token, logprob, alternatives in backend.generate(prompt, limit, top):
        if backend.is_end(token):
            yield from entries(len(backend.decode(produced)))
            if keep_end:
                yield (
                    token,
                    "",
                    logprob,
                    [(backend.piece(i), v) for i, v in alternatives],
                    None,
                )
            yield None, "", None, [], "stop"
            return
        produced.append(token)
        held.append((token, logprob, alternatives))
        text = backend.decode(produced)
        found = [text.index(stop) for stop in stops if stop and stop in text]
        if found:
            yield from entries(min(found))
            yield None, "", None, [], "stop"
            return
        partial = any(
            text.endswith(stop[:size]) for stop in stops for size in range(1, len(stop))
        )
        if not partial:
            yield from entries(len(text))
            held.clear()
    yield from entries(len(backend.decode(produced)))
    yield None, "", None, [], "length"


def _token_entry(text: str, logprob: float, alternatives: list, top: int) -> dict:
    return {
        "token": text,
        "bytes": list(text.encode("utf-8")),
        "logprob": logprob,
        "top_logprobs": [
            {"token": piece, "bytes": list(piece.encode("utf-8")), "logprob": value}
            for piece, value in alternatives[:top]
        ],
    }


def _legacy(entries: list[dict]) -> dict:
    """Token probabilities in the completions format vLLM uses."""
    return {
        "tokens": [e["token"] for e in entries],
        "token_logprobs": [e["logprob"] for e in entries],
        "top_logprobs": [
            {t["token"]: t["logprob"] for t in e["top_logprobs"]} for e in entries
        ],
    }


def _whole(served_name, pieces, prompt, chat: bool, top: int) -> dict:
    entries, texts, finish = [], [], "length"
    for token, text, logprob, alternatives, reason in pieces:
        if reason:
            finish = reason
        if token is None:
            continue
        texts.append(text)
        entries.append(_token_entry(text, logprob, alternatives, top))
    text = "".join(texts)
    usage = {"prompt_tokens": len(prompt), "completion_tokens": len(entries)}
    if chat:
        choice = {
            "index": 0,
            "message": {"role": "assistant", "content": text},
            "finish_reason": finish,
            "logprobs": {"content": entries} if top else None,
        }
        kind = "chat.completion"
    else:
        choice = {
            "index": 0,
            "text": text,
            "finish_reason": finish,
            "logprobs": _legacy(entries) if top else None,
        }
        kind = "text_completion"
    return {"object": kind, "model": served_name, "choices": [choice], "usage": usage}


def _batched(raw) -> bool:
    """Whether a completions request's prompt is a list of prompts (texts,
    or token lists) rather than one prompt."""
    return isinstance(raw, list) and bool(raw) and isinstance(raw[0], str | list)


def _prompts(backend, raw) -> list[list[int]]:
    """A completions request's prompt as token lists: a text, a token list,
    or a list of either (the OpenAI API's forms)."""
    if isinstance(raw, str):
        return [backend.encode(raw)]
    if not isinstance(raw, list):
        raise ValueError("prompt must be a text, a token list, or a list of them")
    if not raw:
        raise ValueError("the prompt is empty")
    if not _batched(raw):
        return [[int(t) for t in raw]]
    return [
        backend.encode(one) if isinstance(one, str) else [int(t) for t in one]
        for one in raw
    ]


def _completion(backend, served_name, prompt, limit, top, stops, echo) -> dict:
    """One prompt's answer. With `echo`, the prompt's tokens come first,
    with their log-probabilities (the first has none), then any generated
    tokens: the OpenAI completions API's echo, as lm-evaluation-harness
    reads it (it sends max_tokens 1 and reads the prompt's part)."""
    if not echo:
        return _whole(
            served_name, _decode(backend, prompt, limit, max(top, 1), stops),
            prompt, False, top,
        )  # fmt: skip
    echoed = _echo(backend, served_name, prompt, top)
    if limit == 0:
        return echoed
    # The end token is kept, with no text: lm-evaluation-harness reads a
    # choice's log-probability as the echoed tokens minus the last one, so
    # the reply must hold the generated token even when it is the end.
    generated = _whole(
        served_name,
        _decode(backend, prompt, limit, max(top, 1), stops, keep_end=True),
        prompt, False, max(top, 1),
    )  # fmt: skip
    head, tail = echoed["choices"][0], generated["choices"][0]
    head["text"] += tail["text"]
    head["finish_reason"] = tail["finish_reason"]
    for key in ("tokens", "token_logprobs", "top_logprobs"):
        head["logprobs"][key] += tail["logprobs"][key]
    echoed["usage"]["completion_tokens"] = generated["usage"]["completion_tokens"]
    return echoed


def _batch(answers: list[dict]) -> dict:
    """Several prompts' answers as one reply: their choices in order, each
    with its index, and the usage summed."""
    choices = []
    for index, answer in enumerate(answers):
        (choice,) = answer["choices"]
        choices.append({**choice, "index": index})
    return {
        "object": "text_completion",
        "model": answers[0]["model"],
        "choices": choices,
        "usage": {
            key: sum(a["usage"][key] for a in answers)
            for key in ("prompt_tokens", "completion_tokens")
        },
    }


def _echo(backend, served_name, prompt: list[int], top: int) -> dict:
    """The prompt's own tokens with their log-probabilities, as vLLM gives
    them with `echo` and `max_tokens` 0: the first token has none."""
    found = backend.prompt_logprobs(prompt)
    names = [backend.piece(t) for t in prompt]
    chosen, alternatives = [], []
    for entry in found:
        if entry is None:
            chosen.append(None)
            alternatives.append(None)
        else:
            logprob, best = entry
            chosen.append(logprob)
            alternatives.append({backend.piece(i): v for i, v in best[: max(top, 1)]})
    return {
        "object": "text_completion",
        "model": served_name,
        "choices": [
            {
                "index": 0,
                "text": backend.decode(prompt),
                "finish_reason": "length",
                "logprobs": {
                    "tokens": names,
                    "token_logprobs": chosen,
                    "top_logprobs": alternatives,
                },
            }
        ],
        "usage": {"prompt_tokens": len(prompt), "completion_tokens": 0},
    }


def serve(
    path: str,
    served_name: str,
    host: str,
    port: int,
    dtype: str,
    device: str | None,
) -> None:
    backend = TransformersBackend(path, dtype, device)
    server = make_server(backend, served_name, host, port)
    info = backend.info()
    print(
        f"hermeval reference-server: {served_name} from {path}, {info['dtype']} on "
        f"{info['device']}, one request at a time, at http://{host}:{port}/v1",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
