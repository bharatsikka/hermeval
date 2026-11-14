"""What differs between engines beyond the OpenAI-compatible endpoint.

- the rendered prompt: the token sequence the model actually receives, after
  the engine applies the model's chat template and tokenizer
- unloading a model, so that a request cannot reuse work from an earlier one
"""

import json
import os
import time
import urllib.request
from typing import Any

from hermeval.spec import canonical_json, sha256_text


# API keys for hosted services, by endpoint. Only the name of the
# environment variable is in the spec; the key itself is read when needed
# and never written anywhere.
_KEYS: dict[str, str] = {}


def use_key(endpoint: str, variable: str | None) -> None:
    """Send the key in environment variable `variable` with every request to
    `endpoint`. Raises when the variable is named but not set."""
    if not variable:
        return
    key = os.environ.get(variable)
    if not key:
        raise ValueError(
            f"the environment variable {variable} (local.api_key_env) is not set"
        )
    _KEYS[_base(endpoint)] = key


def auth(url: str) -> dict[str, str]:
    """The authorisation header for `url`, if its endpoint has a key."""
    for base, key in _KEYS.items():
        if url.startswith(base):
            return {"Authorization": f"Bearer {key}"}
    return {}


def call(url: str, body: dict | None = None, timeout: float = 60.0) -> Any:
    """GET `url`, or POST `body` to it as JSON; the JSON reply."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json", **auth(url)}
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


def observed(endpoint: str, engine: str, served_name: str) -> dict[str, Any]:
    """What the engine says about itself, beyond the weights it loaded.

    - `version`: the engine's own version or build.
    - `generation_defaults`: the settings it applies when a request does not
      give them. These are the "hidden defaults" that change results without
      appearing in any spec (a repetition penalty, a sampling cut-off).
    - `chat_template`: the template it wraps the messages in.
    - `bos_token`: the token it may put at the start of a prompt.

    A field is None when the engine has no way to report it.
    """
    base = _base(endpoint)
    found: dict[str, Any] = {
        "version": None,
        "generation_defaults": None,
        "chat_template": None,
        "bos_token": None,
    }
    try:
        if engine == "llama.cpp":
            props = call(f"{base}/props")
            found["version"] = props.get("build_info")
            defaults = props.get("default_generation_settings", {}).get("params", {})
            found["generation_defaults"] = {
                key: value
                for key, value in defaults.items()
                if not isinstance(value, list | dict)
            }
            found["chat_template"] = props.get("chat_template")
            found["bos_token"] = props.get("bos_token")
        elif engine == "ollama":
            found["version"] = call(f"{base}/api/version").get("version")
            shown = call(f"{base}/api/show", {"model": served_name})
            # Ollama lists only what the model's Modelfile sets; anything not
            # listed is left to Ollama's own built-in default.
            found["generation_defaults"] = {
                parts[0]: parts[1].strip()
                for line in (shown.get("parameters") or "").splitlines()
                if len(parts := line.split(None, 1)) == 2
            }
            found["chat_template"] = shown.get("template")
        elif engine == "vllm":
            found["version"] = call(f"{base}/version").get("version")
    except (OSError, ValueError, KeyError) as error:
        found["error"] = str(error)
    return found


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
