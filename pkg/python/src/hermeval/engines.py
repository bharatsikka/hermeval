"""What differs between engines beyond the OpenAI-compatible endpoint.

- the rendered prompt: the token sequence the model actually receives, after
  the engine applies the model's chat template and tokenizer
- unloading a model, so that a request cannot reuse work from an earlier one
"""

import json
import time
import urllib.request
from typing import Any

from hermeval.spec import canonical_json, sha256_text


def call(url: str, body: dict | None = None, timeout: float = 60.0) -> Any:
    """GET `url`, or POST `body` to it as JSON; the JSON reply."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def _base(endpoint: str) -> str:
    return endpoint.removesuffix("/v1")


def rendered_prompt(endpoint: str, engine: str, body: dict) -> dict[str, Any] | None:
    """The prompt as the model receives it: its token count and hashes.

    - llama.cpp: `/apply-template` renders the chat template, `/tokenize`
      tokenizes the result.
    - vLLM: `/tokenize` takes the chat messages and returns the tokens.
    - other engines (Ollama, SGLang): no way to ask, so None.
    """
    base = _base(endpoint)
    if engine == "llama.cpp":
        text = call(f"{base}/apply-template", {"messages": body["messages"]})["prompt"]
        tokens = call(
            f"{base}/tokenize",
            {"content": text, "add_special": True, "parse_special": True},
        )["tokens"]
    elif engine == "vllm":
        text = None
        tokens = call(
            f"{base}/tokenize",
            {
                "model": body["model"],
                "messages": body["messages"],
                "add_generation_prompt": True,
            },
        )["tokens"]
    else:
        return None
    return {
        "token_count": len(tokens),
        "tokens_sha256": sha256_text(canonical_json(tokens)),
        "text_sha256": sha256_text(text) if text is not None else None,
    }


def rendered_text(endpoint: str, engine: str, body: dict) -> str | None:
    """The prompt as text after the chat template, where the engine can say."""
    if engine != "llama.cpp":
        return None
    reply = call(f"{_base(endpoint)}/apply-template", {"messages": body["messages"]})
    return reply["prompt"]


def unload(endpoint: str, engine: str, served_name: str, wait: float = 60.0) -> None:
    """Unload the model, so the next request starts from nothing.

    Only Ollama needs this: it reuses work from earlier requests and has no
    setting to stop it. (llama.cpp has one: `cache_prompt = false`.)
    """
    if engine != "ollama":
        raise ValueError(
            f"cold_start is for Ollama; {engine} does not need or support it"
            + (" (use `cache_prompt = false`)" if engine == "llama.cpp" else "")
        )
    base = _base(endpoint)
    call(f"{base}/api/generate", {"model": served_name, "keep_alive": 0})
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        loaded = [model["name"] for model in call(f"{base}/api/ps")["models"]]
        if not any(name.split(":")[0] == served_name.split(":")[0] for name in loaded):
            return
        time.sleep(0.2)
    raise TimeoutError(f"Ollama did not unload {served_name} within {wait} seconds")
