# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""What differs between engines beyond the OpenAI-compatible endpoint.

- the rendered prompt: the token sequence the model actually receives, after
  the engine applies the model's chat template and tokenizer
- unloading a model, so that a request cannot reuse work from an earlier one
"""

import json
import os
import re
import time
import urllib.error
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
    elif engine in ("vllm", "transformers"):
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
        # The text itself, to compare with the model's own template.
        "text": text,
    }


# ---- Sending finished text, for render = "hermeval"

# Settings with another name in Ollama's native API.
_OLLAMA_OPTIONS = {"max_tokens": "num_predict"}


# The neutral value of every sampling setting each engine accepts in a
# request, sent with every request unless the spec declares the setting.
# An engine then has no default left to apply (a model's
# generation_config.json in vLLM, a sampler an engine turns on by default),
# whatever the spec leaves out. The values switch each sampler off: top-k
# over every token (0 on llama.cpp and Ollama; -1 on vLLM, which every
# release accepts, and SGLang), top-p
# 1, min-p 0, no penalties, no Mirostat, DRY or XTC. Temperature, seed and
# the token limit have no neutral value and are the spec's to declare. The
# transformers reference engine decodes greedily with no sampler, so it
# needs none. A hosted service gets only what the spec declares: its
# defaults are its own, and some reject sampling keys (reasoning models).
# Ollama through its OpenAI-compatible chat route takes only
# the OpenAI keys (its repetition penalty is checked from the Modelfile).
NEUTRAL_SAMPLING: dict[str, dict[str, Any]] = {
    "llama.cpp": {
        "top_k": 0,
        "top_p": 1.0,
        "min_p": 0.0,
        "typical_p": 1.0,
        "repeat_penalty": 1.0,
        "presence_penalty": 0.0,
        "frequency_penalty": 0.0,
        "mirostat": 0,
        "dry_multiplier": 0.0,
        "xtc_probability": 0.0,
        "top_n_sigma": -1.0,
    },
    "ollama": {
        "top_k": 0,
        "top_p": 1.0,
        "min_p": 0.0,
        "typical_p": 1.0,
        "repeat_penalty": 1.0,
        "presence_penalty": 0.0,
        "frequency_penalty": 0.0,
    },
    "ollama-chat": {"top_p": 1.0, "presence_penalty": 0.0, "frequency_penalty": 0.0},
    "vllm": {
        "top_k": -1,
        "top_p": 1.0,
        "min_p": 0.0,
        "repetition_penalty": 1.0,
        "presence_penalty": 0.0,
        "frequency_penalty": 0.0,
    },
    "sglang": {
        "top_k": -1,
        "top_p": 1.0,
        "min_p": 0.0,
        "repetition_penalty": 1.0,
        "presence_penalty": 0.0,
        "frequency_penalty": 0.0,
    },
    "hosted": {},
    "transformers": {},
}

# The same setting under another engine's name: a spec that declares one
# overrides the neutral value of the other.
_SAME_SETTING = {
    "repeat_penalty": "repetition_penalty",
    "repetition_penalty": "repeat_penalty",
}


def sampling(spec: dict[str, Any], route: str = "chat") -> dict[str, Any]:
    """Every setting sent with a request: the engine's neutral sampling
    block (`NEUTRAL_SAMPLING`), overridden by what the spec declares.
    `context_length` is set when the engine starts, so it is not sent."""
    engine = spec["engine"]["name"]
    key = "ollama-chat" if engine == "ollama" and route == "chat" else engine
    declared = {k: v for k, v in spec["settings"].items() if k != "context_length"}
    if spec.get("_declared_only"):
        # Requests another tool makes: only what they set themselves.
        return declared
    neutral = dict(NEUTRAL_SAMPLING.get(key, {}))
    for name in declared:
        neutral.pop(_SAME_SETTING.get(name, ""), None)
    return {**neutral, **declared}


def ignored_settings(spec: dict[str, Any]) -> list[str]:
    """Declared sampling settings this engine does not take under that name
    (vLLM's `repetition_penalty` on llama.cpp, say), which it would ignore."""
    engine = spec["engine"]["name"]
    accepted = NEUTRAL_SAMPLING.get(engine)
    if not accepted:
        return []
    sampler_names = {k for block in NEUTRAL_SAMPLING.values() for k in block}
    return sorted(
        k for k in spec["settings"] if k in sampler_names and k not in accepted
    )


def raw_route(engine: str) -> str:
    """Where finished text goes. Ollama's OpenAI-style completions endpoint
    wraps the text in the model's template again, so Ollama gets it through
    its native API with `raw` set; the other engines take it as it is on
    `/v1/completions`."""
    return "ollama-generate" if engine == "ollama" else "completions"


def raw_body(spec: dict[str, Any], text: str) -> dict[str, Any]:
    """The request for finished prompt text, with every setting."""
    settings = sampling(spec, raw_route(spec["engine"]["name"]))
    model = spec["model"].get("served_name", spec["model"]["name"])
    logprobs = settings.pop("logprobs", False)
    top = settings.pop("top_logprobs", 0)
    if spec["engine"]["name"] == "ollama":
        stream = bool(settings.pop("stream", False))
        settings.pop("cache_prompt", None)
        body: dict[str, Any] = {
            "model": model,
            "prompt": text,
            "raw": True,
            "stream": stream,
        }
        if logprobs:
            body["logprobs"] = True
            body["top_logprobs"] = top
        body["options"] = {_OLLAMA_OPTIONS.get(k, k): v for k, v in settings.items()}
        return body
    body = {"model": model, "prompt": text, **settings}
    if logprobs:
        # The completions API asks for the number of alternatives.
        body["logprobs"] = top or 1
    if settings.get("stream"):
        body["stream_options"] = {"include_usage": True}
    return body


def route_url(endpoint: str, route: str) -> str:
    if route == "ollama-generate":
        return f"{_base(endpoint)}/api/generate"
    return (
        f"{endpoint}/{'completions' if route == 'completions' else 'chat/completions'}"
    )


def legacy_tokens(logprobs: dict | None) -> list[dict]:
    """Token probabilities in the older completions format (separate lists
    of tokens, their log-probabilities and their alternatives) in the format
    the rest of hermeval reads."""
    if not logprobs:
        return []
    if "content" in logprobs:
        return list(logprobs["content"] or [])
    tokens = logprobs.get("tokens") or []
    chosen = logprobs.get("token_logprobs") or []
    alternatives = logprobs.get("top_logprobs") or []
    found = []
    for index, token in enumerate(tokens):
        others = alternatives[index] if index < len(alternatives) else None
        found.append(
            {
                "token": token,
                "bytes": list(token.encode("utf-8")),
                "logprob": chosen[index] if index < len(chosen) else None,
                "top_logprobs": [
                    {"token": key, "bytes": list(key.encode("utf-8")), "logprob": value}
                    for key, value in (others or {}).items()
                ],
            }
        )
    return found


def as_chat(text: str, finish: Any, tokens: list[dict], rest: dict[str, Any]) -> dict:
    """A reply in the shape of a chat completion, whatever route it took."""
    choice: dict[str, Any] = {
        "index": 0,
        "message": {"role": "assistant", "content": text},
        "finish_reason": finish,
    }
    if tokens:
        choice["logprobs"] = {"content": tokens}
    return {**rest, "object": "chat.completion", "choices": [choice]}


def normalise(route: str, reply: dict[str, Any]) -> dict[str, Any]:
    """Any engine's reply, as a chat completion."""
    if route == "chat":
        return reply
    if route == "completions":
        choice = (reply.get("choices") or [{}])[0]
        rest = {k: v for k, v in reply.items() if k != "choices"}
        return as_chat(
            choice.get("text") or "",
            choice.get("finish_reason"),
            legacy_tokens(choice.get("logprobs")),
            rest,
        )
    # Ollama's native reply: counts and timing under other names.
    rest = {
        "model": reply.get("model"),
        "usage": {
            "prompt_tokens": reply.get("prompt_eval_count"),
            "completion_tokens": reply.get("eval_count"),
        },
        "engine_reply": {
            k: v
            for k, v in reply.items()
            if k not in ("context", "response", "logprobs")
        },
    }
    return as_chat(
        reply.get("response") or "",
        reply.get("done_reason"),
        list(reply.get("logprobs") or []),
        rest,
    )


def text_prompt(endpoint: str, engine: str, model: str, text: str) -> dict[str, Any]:
    """Finished prompt text: its hash, and its tokens where the engine can
    tokenize it without adding anything."""
    found: dict[str, Any] = {
        "text_sha256": sha256_text(text),
        "token_count": None,
        "tokens_sha256": None,
    }
    base = _base(endpoint)
    tokens = None
    if engine == "llama.cpp":
        tokens = call(
            f"{base}/tokenize",
            {"content": text, "add_special": True, "parse_special": True},
        )["tokens"]
    elif engine in ("vllm", "transformers"):
        tokens = call(f"{base}/tokenize", {"model": model, "prompt": text})["tokens"]
    if (
        engine in TOKEN_PROMPTS
        and tokens is not None
        and len(tokens) > 1
        and tokens[0] == tokens[1]
    ):
        # The chat template wrote the start token and the engine would add
        # its own: the prompt is sent as these tokens without the extra
        # one, so the model gets it once, as the template wrote it.
        tokens = tokens[1:]
        found["send_tokens"] = tokens
    if tokens is not None:
        found["token_count"] = len(tokens)
        found["tokens_sha256"] = sha256_text(canonical_json(tokens))
        # The same token twice at the start: the chat template wrote a start
        # token and the engine added its own (llama.cpp with Mistral's).
        if len(tokens) > 1 and tokens[0] == tokens[1]:
            found["repeated_start"] = tokens[0]
    return found


# Engines that take a prompt as a list of token ids on /v1/completions, so
# a start token written by the template is not added again.
TOKEN_PROMPTS = ("llama.cpp", "vllm")

# Engines that report no tokens for text, whose start token is measured:
# every engine but those that report their tokens. "hosted" is any other
# OpenAI-compatible server (TGI, LMDeploy, a provider), so a start token
# doubled by an engine hermeval does not name is measured too.
MEASURED_START = ("ollama", "sglang", "hosted")


def doubles_start(
    endpoint: str, engine: str, model: str, start: str
) -> bool | int | None:
    """Whether the engine adds its own start token to finished text that
    already begins with one: True or False. A number (more than one): the
    engine adds that many tokens of its own to every prompt, more than a
    start token (a chat template applied to completions). None when it
    cannot be measured."""
    if engine == "ollama":
        return ollama_doubles_start(endpoint, model, start)
    return completions_doubles_start(endpoint, model, start)


def completions_doubles_start(
    endpoint: str, model: str, start: str
) -> bool | int | None:
    """SGLang adds its tokenizer's start token to every text prompt, the
    review found (Mistral's `<s>`: 94 prompt tokens for 93), as most
    engines that tokenize text do. Measured on `/v1/completions`, which any
    OpenAI-compatible server has, from
    the prompt token counts of the start token alone and written twice:
    their difference is the start token's own size (one, when it is read
    as the special token), and what is left over in the first is what the
    engine adds: none (False), the start token (True), or more (their
    number: the review found Ollama's `/v1/completions` wrapping the text
    in the model's template again, 10 tokens). None when the engine does
    not say, or the start token is not read as one token.

    The probes share at most the start token with the prompts that follow,
    so a server's prompt cache holds nothing of theirs that a prompt
    reuses beyond it."""
    counts = []
    for prompt in (start, start + start):
        try:
            reply = call(
                route_url(endpoint, "completions"),
                {"model": model, "prompt": prompt, "max_tokens": 1, "temperature": 0},
            )
        except (OSError, ValueError):
            return None
        used = (reply.get("usage") or {}).get("prompt_tokens")
        if used is None:
            return None
        counts.append(int(used))
    size = counts[1] - counts[0]
    if size != 1:
        return None
    added = counts[0] - size
    if added < 0:
        return None
    return added if added > 1 else added == 1


def ollama_doubles_start(endpoint: str, model: str, start: str) -> bool | None:
    """Whether Ollama adds its own start token to raw text that already
    begins with one: two short probes of the same length, with and without
    `start`, and their prompt token counts. Ollama 0.32 adds one only when
    it is missing (both counts equal); an Ollama that always adds one counts
    one more with it. None when Ollama does not say. The probes differ in
    their text, so Ollama's prompt cache does not shorten the second count."""
    counts = []
    for prefix, word in ((start, "alpha"), ("", "omega")):
        try:
            reply = call(
                f"{_base(endpoint)}/api/generate",
                {
                    "model": model,
                    "prompt": f"{prefix}hermeval start-token check {word}",
                    "raw": True,
                    "stream": False,
                    "options": {"num_predict": 1, "temperature": 0},
                },
            )
        except (OSError, ValueError):
            return None
        if reply.get("prompt_eval_count") is None:
            return None
        counts.append(int(reply["prompt_eval_count"]))
    return counts[0] > counts[1]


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
            # A key may be present with null (llama-server with no model
            # loaded): treat it as absent.
            settings = props.get("default_generation_settings") or {}
            defaults = settings.get("params") or {}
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
        elif engine in ("vllm", "transformers"):
            found["version"] = call(f"{base}/version").get("version")
    except (OSError, ValueError, KeyError) as error:
        found["error"] = str(error)
    return found


def _text(url: str, timeout: float = 20.0) -> str:
    """GET `url`; the reply as text."""
    request = urllib.request.Request(url, headers=auth(url))
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


_LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


def _prometheus(text: str, name: str) -> list[tuple[dict[str, str], float]]:
    """The samples of metric `name` in Prometheus text: (labels, value)."""
    found = []
    for line in text.splitlines():
        if not line.startswith(name) or line[len(name) : len(name) + 1] not in "{ ":
            continue
        labels_text, _, value = line.rpartition(" ")
        try:
            found.append((dict(_LABEL.findall(labels_text)), float(value)))
        except ValueError:
            continue
    return found


def configuration(endpoint: str, engine: str) -> dict[str, Any]:
    """How the engine says it was started, where it can say.

    - `context_length`: the most tokens one request may have (prompt and
      answer together).
    - `prefix_caching`: whether the engine keeps the work done on one
      request's prompt to reuse for a later prompt that starts the same way.
    - `reported`: what the engine reported, as it reported it.

    - llama.cpp: `/props` gives the context of each slot (`n_ctx`) and the
      number of slots (`-np`). Its prompt cache is a per-request setting,
      `cache_prompt`, so `prefix_caching` is None.
    - vLLM: `/v1/models` gives `max_model_len`; `/metrics` gives the KV
      cache configuration (`vllm:cache_config_info`, which includes
      `enable_prefix_caching`) and how many prompt tokens the prefix cache
      was asked for and found so far. (Its `/server_info` exists only with
      VLLM_SERVER_DEV_MODE=1, so it is not used.)
    - SGLang: `/server_info` gives every startup argument as resolved, and
      the command line it was started with; its radix cache is its prefix
      cache.
    - Ollama and hosted services: nothing, so every field is None.
    """
    base = _base(endpoint)
    found: dict[str, Any] = {
        "source": None,
        "context_length": None,
        "prefix_caching": None,
        "reported": None,
    }
    errors = []
    if engine == "llama.cpp":
        found["source"] = "llama.cpp /props"
        try:
            props = call(f"{base}/props")
            slot = props.get("default_generation_settings") or {}
            reported = {
                "n_ctx": slot.get("n_ctx"),
                "total_slots": props.get("total_slots"),
            }
            found["reported"] = reported
            found["context_length"] = reported["n_ctx"]
        except (OSError, ValueError, AttributeError) as error:
            errors.append(f"/props: {error}")
    elif engine == "vllm":
        found["source"] = "vllm /v1/models and /metrics"
        reported: dict[str, Any] = {}
        try:
            card = (call(f"{endpoint}/models").get("data") or [{}])[0]
            reported["max_model_len"] = card.get("max_model_len")
            found["context_length"] = card.get("max_model_len")
        except (OSError, ValueError, AttributeError) as error:
            errors.append(f"/v1/models: {error}")
        try:
            text = _text(f"{base}/metrics")
            cache = _prometheus(text, "vllm:cache_config_info")
            if cache:
                labels = {k: v for k, v in cache[0][0].items() if k != "engine"}
                reported["cache_config"] = labels
                if "enable_prefix_caching" in labels:
                    found["prefix_caching"] = labels["enable_prefix_caching"] == "True"
            for key in ("prefix_cache_queries", "prefix_cache_hits"):
                samples = _prometheus(text, f"vllm:{key}_total")
                if samples:
                    reported[key] = sum(value for _, value in samples)
        except (OSError, ValueError) as error:
            errors.append(f"/metrics: {error}")
        found["reported"] = reported or None
    elif engine == "transformers":
        # hermeval's reference server says how it runs: precision, device,
        # library versions; one request at a time, nothing reused.
        found["source"] = "hermeval reference-server /reference/info"
        try:
            info = call(f"{base}/reference/info")
            found["reported"] = {
                key: value
                for key, value in info.items()
                if not isinstance(value, list | dict)
            }
            found["context_length"] = info.get("context_length")
            found["prefix_caching"] = bool(info.get("prefix_caching"))
        except (OSError, ValueError, AttributeError) as error:
            errors.append(f"/reference/info: {error}")
    elif engine == "sglang":
        found["source"] = "sglang /server_info"
        try:
            try:
                info = call(f"{base}/server_info")
            except urllib.error.HTTPError:
                info = call(f"{base}/get_server_info")  # before /server_info
            reported = {
                key: value
                for key, value in info.items()
                if not isinstance(value, list | dict) or key == "launch_command"
            }
            found["reported"] = reported
            found["context_length"] = reported.get("context_length")
            if isinstance(reported.get("disable_radix_cache"), bool):
                found["prefix_caching"] = not reported["disable_radix_cache"]
        except (OSError, ValueError, AttributeError) as error:
            errors.append(f"/server_info: {error}")
    if errors:
        found["error"] = "; ".join(errors)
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


# ---- Multiple choice by probability: log-probabilities of prompt tokens

# Why an engine cannot score a choice by its probability. Engines not listed
# here (vLLM, SGLang) can, and the checklist confirms it on the first item.
NO_PROMPT_LOGPROBS = {
    "llama.cpp": "llama.cpp's server reports token probabilities only for the "
    "tokens it generates (n_probs), not for the tokens of the prompt, so it "
    "cannot score a choice by its probability",
    "ollama": "Ollama reports token probabilities only for the tokens it "
    "generates, not for the tokens of the prompt, so it cannot score a choice "
    "by its probability",
    "hosted": "hosted services seldom report the log-probabilities of prompt "
    "tokens, and hermeval cannot tokenize for them; multiple choice by "
    "probability is not supported for them yet",
}


def split_context(context: str, continuation: str) -> tuple[str, str]:
    """Spaces at the end of the context belong to the continuation, as
    lm-evaluation-harness moves them, so that a choice is tokenized with the
    space before it, as it would be written."""
    kept = context.rstrip()
    return kept, context[len(kept) :] + continuation


def tokenize(endpoint: str, engine: str, model: str, text: str, special: bool) -> list:
    """The engine's tokens for `text`, with or without the special tokens
    (a BOS) it adds at the start of a prompt."""
    reply = call(
        f"{_base(endpoint)}/tokenize",
        {"model": model, "prompt": text, "add_special_tokens": special},
    )
    return list(reply["tokens"])


def context_tokens(endpoint: str, engine: str, model: str, text: str) -> list:
    """The context's tokens with the engine's special tokens, as
    lm-evaluation-harness tokenizes it, but with one start token where the
    chat template already wrote one: the engine's own is then left out,
    as for generation (`text_prompt`). The review found vLLM scoring
    Mistral's prompts with `[1, 1, ...]`."""
    special = tokenize(endpoint, engine, model, text, True)
    if len(special) > 1 and special[0] == special[1]:
        plain = tokenize(endpoint, engine, model, text, False)
        if len(special) == len(plain) + 1 and special[1:] == plain:
            return plain
    return special


def _prompt_logprobs(
    endpoint: str, engine: str, model: str, ids: list, timeout: float
) -> tuple[dict, dict, list[dict]]:
    """Log-probabilities of every token of a prompt given as token ids:
    (request, reply, one {id, token, logprob, greedy} per token; the first
    token has no log-probability)."""
    if engine in ("vllm", "transformers"):
        # echo with max_tokens 0: the prompt's own tokens, nothing generated.
        body = {
            "model": model,
            "prompt": ids,
            "max_tokens": 0,
            "echo": True,
            "logprobs": 1,
            "temperature": 0.0,
        }
        reply = call(f"{endpoint}/completions", body, timeout)
        found = ((reply.get("choices") or [{}])[0]).get("logprobs") or {}
        chosen = found.get("token_logprobs") or []
        names = found.get("tokens") or []
        tops = found.get("top_logprobs") or []
        tokens = []
        for index, token_id in enumerate(ids):
            logprob = chosen[index] if index < len(chosen) else None
            top = tops[index] if index < len(tops) else None
            best = max(top.values()) if top else None
            tokens.append(
                {
                    "id": token_id,
                    "token": names[index] if index < len(names) else None,
                    "logprob": logprob,
                    "greedy": None
                    if logprob is None or best is None
                    else logprob >= best - 1e-6,
                }
            )
        return body, reply, tokens
    if engine == "sglang":
        body = {
            "input_ids": ids,
            "sampling_params": {"max_new_tokens": 0, "temperature": 0.0},
            "return_logprob": True,
            "logprob_start_len": 0,
            "top_logprobs_num": 1,
            "return_text_in_logprobs": True,
        }
        reply = call(f"{_base(endpoint)}/generate", body, timeout)
        if isinstance(reply, list):
            reply = reply[0]
        meta = reply.get("meta_info") or {}
        entries = meta.get("input_token_logprobs") or []
        tops = meta.get("input_top_logprobs") or []
        tokens = []
        for index, token_id in enumerate(ids):
            entry = entries[index] if index < len(entries) else None
            logprob = entry[0] if entry else None
            top = tops[index] if index < len(tops) else None
            best = (
                max((t[0] for t in top if t and t[0] is not None), default=None)
                if top
                else None
            )
            tokens.append(
                {
                    "id": token_id,
                    "token": entry[2] if entry and len(entry) > 2 else None,
                    "logprob": logprob,
                    "greedy": None
                    if logprob is None or best is None
                    else logprob >= best - 1e-6,
                }
            )
        return body, reply, tokens
    raise ValueError(NO_PROMPT_LOGPROBS.get(engine, f"{engine} cannot score choices"))


def score_choices(
    endpoint: str,
    engine: str,
    model: str,
    context: str,
    continuations: list[str],
    timeout: float = 600.0,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Each continuation's log-probability after the context, as
    lm-evaluation-harness computes it: the context is tokenized (with the
    engine's special tokens), the continuation's tokens are those that
    follow the context's in the tokens of both together, and their
    log-probabilities after the context are summed.

    Returns (one result per continuation, the requests, the replies). Raises
    ValueError when the engine cannot report what is needed, never guessing.
    """
    return score_pairs(
        endpoint, engine, model, [(context, c) for c in continuations], timeout
    )


def score_pairs(
    endpoint: str,
    engine: str,
    model: str,
    pairs: list[tuple[str, str]],
    timeout: float = 600.0,
) -> tuple[list[dict], list[dict], list[dict]]:
    """`score_choices` for choices that each have their own context (the
    harness's multiple inputs): each (context, continuation) pair scored as
    the harness scores it."""
    if engine in NO_PROMPT_LOGPROBS:
        raise ValueError(NO_PROMPT_LOGPROBS[engine])
    results, requests, replies = [], [], []
    contexts: dict[str, list] = {}
    for context, continuation in pairs:
        before, after = split_context(context, continuation)
        if before not in contexts:
            contexts[before] = context_tokens(endpoint, engine, model, before)
        context_ids = contexts[before]
        # As lm-evaluation-harness encodes a pair: the context and the
        # continuation tokenized together, and the continuation's tokens
        # taken as what follows the context's own tokens. Tokenized alone,
        # a continuation can begin differently (SentencePiece tokenizers
        # give " was" a lone "▁" token there, and a merged one after a word).
        whole = context_tokens(endpoint, engine, model, before + after)
        continuation_ids = whole[len(context_ids) :]
        if not continuation_ids:
            raise ValueError(f"the choice {continuation!r} has no tokens")
        # Where the context's tokens are not the start of the whole (a token
        # spans the boundary), the harness scores the same ids; recorded.
        boundary_differs = whole[: len(context_ids)] != context_ids
        ids = context_ids + continuation_ids
        body, reply, tokens = _prompt_logprobs(endpoint, engine, model, ids, timeout)
        scored = tokens[len(context_ids) :]
        if len(tokens) != len(ids) or any(t["logprob"] is None for t in scored):
            raise ValueError(
                f"{engine} did not report a log-probability for every token of the "
                "choice, so it cannot be scored"
            )
        results.append(
            {
                "continuation": after,
                "context_tokens": len(context_ids),
                **({"boundary_differs": True} if boundary_differs else {}),
                "tokens": scored,
                "logprob": sum(t["logprob"] for t in scored),
                "greedy": all(t["greedy"] for t in scored)
                if all(t["greedy"] is not None for t in scored)
                else None,
            }
        )
        requests.append(body)
        replies.append(reply)
    return results, requests, replies
