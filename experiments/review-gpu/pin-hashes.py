# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""Compute, on the machine, the hashes the specs leave to fill in, and write
them to pins.json for make-specs.py:

    python experiments/review-gpu/pin-hashes.py

It reads every spec under specs/ and, for the files it names: the weights
hash of each GGUF file (`hermeval weights`), the hash of each model
directory (the one `hermeval check` compares), and the hash of the rendered
prompts' text (the one `check` offers as `prompt.text_sha256`), by model
and number of questions. Nothing is sent to an engine: with
`render = "hermeval"`, hermeval renders the prompts itself from the model's
own chat template. A model that is not on the machine yet is skipped and
said so. Run it after every model is downloaded and converted, commit
pins.json, and run make-specs.py to write the pinned specs.
"""

import json
import sys
import tomllib
from pathlib import Path

from hermeval import gguf, runner
from hermeval.spec import sha256_model_directory, sha256_text

HERE = Path(__file__).parent
MODEL_KEYS = {
    "Qwen2.5-1.5B-Instruct": "1.5b",
    "Qwen2.5-7B-Instruct": "7b",
    "Mistral-7B-Instruct-v0.3": "mistral-7b",
    "DeepSeek-R1-Distill-Qwen-7B": "r1-7b",
}


def main() -> int:
    pins = {"files": {}, "directories": {}, "text": {}}
    missing = []
    for path in sorted(HERE.glob("specs/*/*.toml")):
        spec = tomllib.loads(path.read_text())
        # Not resolved: a link keeps the name the spec uses.
        model = (path.parent / spec["local"]["model_path"]).absolute()
        if not model.exists():
            missing.append(f"{path.relative_to(HERE)}: {model.name} is not here")
            continue
        if model.is_dir():
            if model.name not in pins["directories"]:
                pins["directories"][model.name] = sha256_model_directory(model)
        elif gguf.is_gguf(model) and model.name not in pins["files"]:
            pins["files"][model.name] = gguf.weights_hashes(model)["weights_sha256"]
        key = f"{MODEL_KEYS[spec['model']['name']]}:{spec['dataset']['items']}"
        if key not in pins["text"]:
            dataset = (path.parent / spec["local"]["dataset_path"]).resolve()
            items = runner.load_items(dataset, spec["dataset"].get("items"))
            # The text does not depend on the engine: hermeval applies the
            # chat template itself. Rendering as for SGLang, which hermeval
            # does not ask to tokenize, needs no engine running; the token
            # counts the other engines report are not part of this hash.
            alike = {**spec, "engine": {**spec["engine"], "name": "sglang"}}
            found = runner.render_all(alike, path, "http://127.0.0.1:9/v1", items)
            pins["text"][key] = sha256_text(
                "\n".join(p["text_sha256"] for p in found["prompts"])
            )
        print(f"{path.relative_to(HERE)}: ok", flush=True)
    (HERE / "pins.json").write_text(json.dumps(pins, indent=2, sort_keys=True) + "\n")
    for line in missing:
        print(f"skipped {line}", file=sys.stderr)
    print(
        f"pins.json: {len(pins['files'])} files, {len(pins['directories'])} "
        f"directories, {len(pins['text'])} prompt sets"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
