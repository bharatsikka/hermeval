# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Apply a model's chat template in hermeval instead of in the engine.

The studies hermeval builds on render the prompt themselves and give the
engine finished text, so that no engine can wrap it differently (references
1 and 2 in the README). `[prompt] render = "hermeval"` does the same.

The template comes from the model itself, so it is pinned with the weights:
the `tokenizer.chat_template` of a GGUF file, or the `tokenizer_config.json`
or `chat_template.jinja` of a model directory. `prompt.chat_template_path`
names a template file instead.

Templates are code written by whoever published the model, so they run in
Jinja's sandbox, which cannot reach files, the network or Python objects.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermeval import gguf
from hermeval.spec import sha256_text

GGUF_KEYS = {
    "tokenizer.chat_template",
    "tokenizer.ggml.tokens",
    "tokenizer.ggml.bos_token_id",
    "tokenizer.ggml.eos_token_id",
}


def _token_text(value: Any) -> str | None:
    """A special token as tokenizer_config.json gives it: text or a dict."""
    if isinstance(value, dict):
        return value.get("content")
    return value


def find(spec: dict[str, Any], spec_path: Path) -> dict[str, Any]:
    """The chat template to render with, and where it came from.

    Raises ValueError when there is none.
    """
    prompt, local = spec["prompt"], spec.get("local", {})
    if prompt.get("chat_template_path"):
        path = (spec_path.parent / prompt["chat_template_path"]).resolve()
        if not path.is_file():
            raise ValueError(f"prompt.chat_template_path: {path} does not exist")
        found = {"template": path.read_text(), "source": f"file {path}"}
    elif local.get("model_path"):
        path = (spec_path.parent / local["model_path"]).resolve()
        found = _from_model(path)
    else:
        raise ValueError(
            'render = "hermeval" needs the template: set local.model_path to the '
            "model file or directory, or prompt.chat_template_path to a template file"
        )
    found["sha256"] = sha256_text(found["template"])
    declared = prompt.get("chat_template_sha256")
    if declared and declared != found["sha256"]:
        raise ValueError(
            f"the chat template has sha256 {found['sha256']}, "
            f"the spec declares {declared}"
        )
    return found


def _from_model(path: Path) -> dict[str, Any]:
    if path.is_file() and gguf.is_gguf(path):
        values = gguf.metadata(path, GGUF_KEYS)
        template = values.get("tokenizer.chat_template")
        if not template:
            raise ValueError(f"{path} has no chat template")
        tokens = values.get("tokenizer.ggml.tokens") or []

        def special(key: str) -> str | None:
            index = values.get(key)
            return tokens[index] if index is not None and index < len(tokens) else None

        return {
            "template": template,
            "bos_token": special("tokenizer.ggml.bos_token_id"),
            "eos_token": special("tokenizer.ggml.eos_token_id"),
            "source": f"gguf {path}",
        }
    if path.is_dir():
        config_path = path / "tokenizer_config.json"
        config = json.loads(config_path.read_text()) if config_path.is_file() else {}
        template = config.get("chat_template")
        if isinstance(template, list):
            named = {item.get("name"): item.get("template") for item in template}
            template = named.get("default") or next(iter(named.values()), None)
        jinja_path = path / "chat_template.jinja"
        if not template and jinja_path.is_file():
            template = jinja_path.read_text()
        if not template:
            raise ValueError(f"{path} has no chat template")
        return {
            "template": template,
            "bos_token": _token_text(config.get("bos_token")),
            "eos_token": _token_text(config.get("eos_token")),
            "source": f"directory {path}",
        }
    raise ValueError(f"{path}: not a GGUF file or a model directory")


def prompt_date(spec: dict[str, Any]) -> str:
    """The date a chat template sees (`strftime_now`): `prompt.date`, or
    today's (UTC). Templates such as Llama 3's print it into the prompt, so
    without a pinned date the prompt changes from one day to the next."""
    return spec["prompt"].get("date") or datetime.now(UTC).date().isoformat()


def prints_date(found: dict[str, Any]) -> bool:
    return "strftime_now" in (found.get("template") or "")


def render(
    found: dict[str, Any], messages: list[dict[str, str]], date: str | None = None
) -> str:
    """The prompt as the model should receive it, ready to generate. `date`
    (YYYY-MM-DD) is the date the template sees; today's when None."""
    from jinja2.exceptions import TemplateError
    from jinja2.sandbox import ImmutableSandboxedEnvironment

    environment = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)

    def raise_exception(message: str) -> None:
        raise TemplateError(message)

    environment.globals["raise_exception"] = raise_exception
    moment = datetime.fromisoformat(date) if date else datetime.now(UTC)
    environment.globals["strftime_now"] = lambda form: moment.strftime(form)
    try:
        compiled = environment.from_string(found["template"])
    except TemplateError as error:
        raise ValueError(f"the chat template failed: {error}") from error

    def apply(given: list[dict]) -> str:
        return compiled.render(
            messages=given,
            add_generation_prompt=True,
            bos_token=found.get("bos_token") or "",
            eos_token=found.get("eos_token") or "",
            tools=None,
        )

    try:
        return apply(messages)
    except TemplateError as error:
        # Some templates (Gemma 3's) read a message's content only as a list
        # of parts ([{"type": "text", "text": ...}]), the form newer tools
        # send: the same messages, in that form.
        parts = [
            {**m, "content": [{"type": "text", "text": m["content"]}]}
            if isinstance(m.get("content"), str)
            else m
            for m in messages
        ]
        try:
            return apply(parts)
        except TemplateError:
            raise ValueError(f"the chat template failed: {error}") from error
