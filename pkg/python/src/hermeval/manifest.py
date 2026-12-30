# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The environment manifest: what a run actually ran on.

The spec says what was declared; the manifest records what was observed, so
that two results can be compared input by input.
"""

import functools
import json
import os
import platform
import re
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermeval import gguf, machine
from hermeval.spec import (
    sha256_file,
    sha256_model_directory,
    sha256_path,
    spec_hash,
    unpinned,
)


def portable_path(path: str | Path | None, base: str | Path) -> str | None:
    """A path as a manifest records it: relative to `base` (the spec's
    folder) when it is inside it, with `~` for the home folder otherwise, so
    a manifest does not carry the name of the user's home folder."""
    if path is None:
        return None
    text = str(path)
    if not Path(text).is_absolute():
        return text
    resolved, root = Path(text), Path(base).resolve()
    try:
        return resolved.relative_to(root).as_posix() or "."
    except ValueError:
        pass
    try:
        return "~/" + resolved.relative_to(Path.home()).as_posix()
    except (ValueError, RuntimeError):
        return text


def portable_source(source: str | None, base: str | Path) -> str | None:
    """A template's source ("gguf /path", "file /path") with its path made
    portable."""
    if not source:
        return source
    kind, _, path = source.partition(" ")
    return f"{kind} {portable_path(path, base)}" if path else source


def _command(*arguments: str, cwd: Path | None = None) -> str | None:
    """A command's output, or None when it is missing or fails."""
    arguments = (machine.program(arguments[0]), *arguments[1:])
    try:
        result = subprocess.run(
            arguments, capture_output=True, text=True, timeout=20, cwd=cwd
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def host() -> dict[str, Any]:
    cpu = _command("sysctl", "-n", "machdep.cpu.brand_string")
    if cpu is None and Path("/proc/cpuinfo").exists():
        cpu = cpu_name(Path("/proc/cpuinfo").read_text())
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "cpu": cpu,
        # On a CPU, the instruction sets decide which kernels an engine uses,
        # and the thread count how work is split; both can change answers.
        "cpu_features": cpu_features(),
        "logical_cpus": os.cpu_count(),
        "python": sys.version.split()[0],
    }


def cpu_name(cpuinfo: str) -> str | None:
    """The processor's name in /proc/cpuinfo: its `model name` (x86), else,
    on Arm, the implementer and part codes of its cores (Arm's /proc/cpuinfo
    has no name), such as "Arm implementer 0x41 part 0xd0c"; cores of more
    than one kind are joined with " + ". The codes, not a table of names,
    so that a machine's name does not change with hermeval's version."""
    lines = cpuinfo.splitlines()
    for line in lines:
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip() or None
    cores: list[tuple[str, str]] = []
    implementer = None
    for line in lines:
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip().lower()
        if key == "CPU implementer":
            implementer = value
        elif key == "CPU part" and implementer:
            if (implementer, value) not in cores:
                cores.append((implementer, value))
    if not cores:
        return None
    return " + ".join(f"Arm implementer {i} part {p}" for i, p in sorted(cores))


# Instruction sets that change which kernels llama.cpp and other CPU
# engines use.
CPU_FEATURES = (
    "sse4_2", "avx", "avx2", "fma", "f16c", "avx512f", "avx512bw", "avx512vl",
    "avx512_vnni", "avx512_bf16", "amx_tile", "neon", "asimd", "sve", "sme",
    "dotprod", "i8mm", "bf16",
)  # fmt: skip


def cpu_features() -> list[str] | None:
    """The processor's instruction sets among CPU_FEATURES, from
    /proc/cpuinfo on Linux or sysctl on macOS; None when unknown."""
    words: set[str] = set()
    info = Path("/proc/cpuinfo")
    if info.exists():
        for line in info.read_text().splitlines():
            if line.startswith(("flags", "Features")):
                words |= set(line.split(":", 1)[1].lower().split())
    else:
        for key in (
            "machdep.cpu.features",
            "machdep.cpu.leaf7_features",
            "machdep.cpu.extfeatures",
        ):
            words |= set((_command("sysctl", "-n", key) or "").lower().split())
        for flag, name in (
            ("hw.optional.arm.FEAT_DotProd", "dotprod"),
            ("hw.optional.arm.FEAT_I8MM", "i8mm"),
            ("hw.optional.arm.FEAT_BF16", "bf16"),
            ("hw.optional.arm.FEAT_SME", "sme"),
            ("hw.optional.neon", "neon"),
        ):
            if (_command("sysctl", "-n", flag) or "").strip() == "1":
                words.add(name)
        # macOS spells some of them differently.
        aliases = {"sse4.2": "sse4_2", "avx1.0": "avx", "avx512vnni": "avx512_vnni"}
        words |= {aliases[w] for w in list(words) if w in aliases}
    if not words:
        return None
    return [name for name in CPU_FEATURES if name in words]


def gpus() -> list[str] | None:
    """NVIDIA GPUs with driver version, or None without `nvidia-smi`."""
    output = _command(
        "nvidia-smi",
        "--query-gpu=name,driver_version,memory.total",
        "--format=csv,noheader",
    )
    return output.splitlines() if output else None


def gpu_memory_used() -> list[int] | None:
    """Memory in use on each NVIDIA GPU, in MiB, as `nvidia-smi` reports it;
    None without one. Recorded when a run starts and when it ends."""
    output = _command(
        "nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"
    )
    if not output:
        return None
    return [int(value) for value in output.split() if value.isdigit()]


def cuda_version() -> str | None:
    """The CUDA version the driver supports, as `nvidia-smi` prints it."""
    output = _command("nvidia-smi")
    match = re.search(r"CUDA Version:\s*([0-9.]+)", output or "")
    return match.group(1) if match else None


def engine_lock(
    engine: str, start: Path, process: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    """The lock file an engine was installed from (`engines/<engine>/uv.lock`),
    with its hash: beside the environment the engine's process runs from
    (`engines/<engine>/.venv/bin/python`), or in the spec's repository or
    the current directory. The first finds it for a spec kept apart from
    the hermeval checkout the engine was installed in."""
    names = {"vllm": "vllm", "sglang": "sglang", "transformers": "transformers"}
    if engine not in names:
        return None
    bases = []
    marker = f"/engines/{names[engine]}/.venv/"
    for path in (process or {}).get("interpreter"), (process or {}).get("executable"):
        if path and marker in path:
            bases.append(path.split(marker)[0])
    root = _command("git", "rev-parse", "--show-toplevel", cwd=start)
    for base in filter(None, [*bases, root, str(Path.cwd())]):
        lock = Path(base) / "engines" / names[engine] / "uv.lock"
        if lock.is_file():
            return {"path": str(lock), "sha256": sha256_file(lock)}
    return None


def repository(start: Path) -> dict[str, Any]:
    """The commit and flake.lock of the repository the spec is in."""
    root = _command("git", "rev-parse", "--show-toplevel", cwd=start)
    if root is None:
        return {}
    lock = Path(root) / "flake.lock"
    return {
        "commit": _command("git", "rev-parse", "HEAD", cwd=start),
        # Changes to tracked files only: a run's own results, and other
        # untracked files, do not make the checkout "dirty".
        "dirty": bool(
            _command("git", "status", "--porcelain", "--untracked-files=no", cwd=start)
        ),
        "flake_lock_sha256": sha256_file(lock) if lock.exists() else None,
    }


def hermeval_revision() -> str | None:
    """The commit hermeval itself was built from: written into the package by
    its Nix build, or read from git when hermeval runs from its own checkout.

    Installed with pip, hermeval often sits in a virtual environment inside
    another project's repository; that project's commit is not hermeval's,
    so git is asked only when the repository around this file is hermeval's
    own (this file is its `pkg/python/src/hermeval`). Otherwise None: the
    version (`hermeval_version`) is then what identifies the code."""
    try:
        from hermeval._build import REVISION

        return REVISION
    except ImportError:
        pass
    source = Path(__file__).resolve().parent
    top = _command("git", "rev-parse", "--show-toplevel", cwd=source)
    if not top:
        return None
    try:
        own = (Path(top) / "pkg/python/src/hermeval").resolve() == source
    except OSError:
        own = False
    if not own:
        return None
    commit = _command("git", "rev-parse", "HEAD", cwd=source)
    if commit and _command(
        "git", "status", "--porcelain", "--untracked-files=no", "--", ".", cwd=source
    ):
        commit += "-dirty"
    return commit


def environment() -> dict[str, Any]:
    """The pinned environment, when run in this repository's Nix shell.

    The shell sets HERMEVAL_NIX_REVISION to the repository's commit, which
    with flake.lock fixes Python, llama.cpp, Ollama and uv.
    """
    return {"nix_revision": os.environ.get("HERMEVAL_NIX_REVISION")}


def engine_reported(endpoint: str) -> Any:
    """What the engine says about itself: its `/models` listing."""
    from hermeval import engines

    try:
        return engines.call(f"{endpoint}/models", timeout=20)
    except (OSError, ValueError) as error:
        return {"error": str(error)}


def _get_json(url: str, body: dict | None = None) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    from hermeval import engines

    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **engines.auth(url)},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read())


@functools.lru_cache(maxsize=32)
def _hashes_of(path: str, signature: tuple) -> dict[str, Any]:
    hashes = {
        "path": path,
        "sha256": sha256_model_directory(path),
        "weights_sha256": None,
    }
    if Path(path).is_dir():
        # Before 0.4.0, a directory's hash covered every file in it.
        hashes["sha256_all_files"] = sha256_path(path)
    if Path(path).is_file() and gguf.is_gguf(path):
        hashes.update(gguf.weights_hashes(path))
    return hashes


def _hashes(path: str) -> dict[str, Any]:
    """A model's hashes. Hashing gigabytes takes a while, so the result is
    kept for as long as no file's size or modification time changes."""
    root = Path(path)
    files = (
        sorted(p for p in root.rglob("*") if p.is_file()) if root.is_dir() else [root]
    )
    signature = tuple(
        (str(file), status.st_size, status.st_mtime_ns)
        for file in files
        for status in [file.stat()]
    )
    return dict(_hashes_of(path, signature))


def served_model(endpoint: str, engine: str, served_name: str) -> dict[str, Any]:
    """The weights the engine itself says it loaded, hashed.

    A file on disk is not proof: Ollama, for one, serves its own reordered
    copy of an imported GGUF file, with a different file hash.

    - llama.cpp: `/props` names the file the server loaded.
    - Ollama: `/api/show` names the blob it serves.
    - vLLM: `/v1/models` names what was loaded as `root`; when that is a
      directory on this machine, all its files are hashed.
    - SGLang: `/get_model_info` names the directory it loaded (its
      `/v1/models` gives only the served name as `root`).
    - other engines, or a model named only by its hub id: not known, so the
      hashes are None.

    The path the engine names is hashed only when it can only mean one file:
    the engine runs on this machine (its endpoint is local) and the path is
    absolute. A relative path is relative to where the engine was started,
    which hermeval cannot know, so hashing a file of the same name here could
    verify the wrong model. Then what the engine says about the model it
    serves (its parameter count, vocabulary, width, trained context) is
    compared with the file: `mismatch` lists every difference, and the
    checklist stops the run on any.
    """
    base = endpoint.removesuffix("/v1")
    unknown = {"source": engine, "sha256": None, "weights_sha256": None}
    shown: dict[str, Any] = {}
    try:
        if engine == "llama.cpp":
            source = "llama.cpp /props"
            path = _get_json(f"{base}/props").get("model_path")
        elif engine == "ollama":
            source = "ollama /api/show"
            shown = _get_json(f"{base}/api/show", {"model": served_name})
            match = re.search(
                r"^FROM (\S*sha256-[0-9a-f]{64})$", shown["modelfile"], re.M
            )
            path = match.group(1) if match else None
        elif engine in ("vllm", "transformers"):
            source = f"{engine} /v1/models"
            path = _get_json(f"{endpoint}/models")["data"][0].get("root")
        elif engine == "sglang":
            source = "sglang /get_model_info"
            path = _get_json(f"{base}/get_model_info").get("model_path")
        else:
            return unknown
        if not path:
            return {
                **unknown,
                "source": source,
                "error": "the engine did not name what it loaded",
            }
        if not Path(path).is_absolute():
            return {
                **unknown,
                "source": source,
                "path": path,
                "relative": True,
                "error": f"the engine reported a relative path ({path}), which is "
                "relative to where the engine was started, not to hermeval",
            }
        if not machine.is_local(endpoint):
            return {
                **unknown,
                "source": source,
                "path": path,
                "error": "the engine runs on another machine, so the file it "
                "names cannot be read here",
            }
        if not Path(path).exists():
            return {
                **unknown,
                "source": source,
                "path": path,
                "error": f"file not found: {path}",
            }
        found = {"source": source, **_hashes(path)}
        reported = engine_model_facts(endpoint, engine, shown)
        if reported:
            in_file = file_model_facts(path)
            found["engine_reports"] = reported
            found["file_has"] = in_file
            found["mismatch"] = [
                f"{key}: the engine reports {value}, the file has {in_file[key]}"
                for key, value in reported.items()
                if key in in_file and in_file[key] is not None and value != in_file[key]
            ]
        return found
    except (OSError, ValueError, KeyError) as error:
        return {**unknown, "error": str(error)}


def engine_model_facts(endpoint: str, engine: str, shown: dict) -> dict[str, Any]:
    """What the engine says about the model it serves, beyond its path:
    llama.cpp's `/v1/models` `meta` and Ollama's `/api/show` `model_info`.
    Empty when the engine says nothing of the kind."""
    found: dict[str, Any] = {}
    try:
        if engine == "llama.cpp":
            meta = (_get_json(f"{endpoint}/models").get("data") or [{}])[0].get(
                "meta"
            ) or {}
            # size: the weights' bytes, which tell two quantisations of one
            # model apart where the other numbers are the same.
            for key in ("n_params", "n_vocab", "n_embd", "n_ctx_train", "size"):
                if isinstance(meta.get(key), int):
                    found[key] = meta[key]
        elif engine == "ollama":
            info = shown.get("model_info") or {}
            architecture = info.get("general.architecture")
            pairs = {
                "n_params": info.get("general.parameter_count"),
                "n_embd": info.get(f"{architecture}.embedding_length"),
                "n_ctx_train": info.get(f"{architecture}.context_length"),
            }
            found = {k: v for k, v in pairs.items() if isinstance(v, int)}
    except (OSError, ValueError, KeyError, IndexError, AttributeError):
        return {}
    return found


def file_model_facts(path: str) -> dict[str, Any]:
    """The same facts, read from a GGUF file: the number of parameters (the
    tensors' elements), the vocabulary, the width and the trained context.
    Empty for anything that is not a GGUF file."""
    try:
        if not (Path(path).is_file() and gguf.is_gguf(path)):
            return {}
        tensors = gguf.tensor_infos(path)
        architecture = gguf.metadata(path, {"general.architecture"}).get(
            "general.architecture"
        )
        keys = {
            "tokenizer.ggml.tokens",
            f"{architecture}.embedding_length",
            f"{architecture}.context_length",
        }
        values = gguf.metadata(path, keys)
    except (OSError, ValueError):
        return {}
    count = 0
    sizes = []
    for tensor in tensors:
        size = 1
        for dimension in tensor["shape"]:
            size *= dimension
        count += size
        sizes.append(gguf.tensor_bytes(tensor["type"], tensor["shape"]))
    tokens = values.get("tokenizer.ggml.tokens")
    return {
        "n_params": count,
        # The tensors' bytes, as llama.cpp counts the model's size; None when
        # a tensor's type has a layout hermeval does not know.
        "size": sum(sizes) if all(s is not None for s in sizes) else None,
        "n_vocab": len(tokens) if isinstance(tokens, list) else None,
        "n_embd": values.get(f"{architecture}.embedding_length"),
        "n_ctx_train": values.get(f"{architecture}.context_length"),
    }


def weights_match(model: dict[str, Any], served: dict[str, Any]) -> str | None:
    """Which of the served model's hashes matches the declared one, if any:
    "weights_sha256", "weights_sha256_padded", "weights_sha256_legacy",
    "sha256" or "sha256_all_files".

    `weights_sha256` is compared when declared (it holds across engines);
    otherwise the file or directory hash is. Hashes earlier versions computed
    also match (see `gguf.weights_hashes`; a directory's hash over every
    file, before 0.4.0), so that specs pinned before still verify.
    """
    if model.get("weights_sha256"):
        for field in (
            "weights_sha256",
            "weights_sha256_padded",
            "weights_sha256_legacy",
        ):
            if served.get(field) and served[field] == model["weights_sha256"]:
                return field
        return None
    if model.get("sha256"):
        for field in ("sha256", "sha256_all_files"):
            if served.get(field) and served[field] == model["sha256"]:
                return field
    return None


def model_verified(model: dict[str, Any], served: dict[str, Any]) -> bool:
    """Do the served weights match the declared hash (see `weights_match`),
    with nothing the engine says about its model contradicting the file?"""
    return weights_match(model, served) is not None and not served.get("mismatch")


def _engine_observed(endpoint: str, spec: dict[str, Any]) -> dict[str, Any]:
    """The engine's own account of itself, with the chat template stored
    once as text and once as a hash that is easy to compare."""
    from hermeval import engines
    from hermeval.spec import sha256_text

    model = spec["model"]
    found = engines.observed(
        endpoint, spec["engine"]["name"], model.get("served_name", model["name"])
    )
    template = found.get("chat_template")
    found["chat_template_sha256"] = sha256_text(template) if template else None
    return found


def _engine_configuration(endpoint: str, spec: dict[str, Any]) -> dict[str, Any]:
    from hermeval import engines

    return engines.configuration(endpoint, spec["engine"]["name"])


def build(
    spec: dict[str, Any],
    spec_path: Path,
    endpoint: str,
    dataset_sha256: str,
    model_file_sha256: str | None,
) -> dict[str, Any]:
    from hermeval import __version__

    model = spec["model"]
    served = served_model(
        endpoint, spec["engine"]["name"], model.get("served_name", model["name"])
    )
    missing = unpinned(spec)
    verified = model_verified(model, served)
    model_path = spec.get("local", {}).get("model_path")
    model_location = (spec_path.parent / model_path).resolve() if model_path else None
    base = spec_path.parent
    if served.get("path"):
        served = {**served, "path": portable_path(served["path"], base)}
    process = (
        machine.engine_process(endpoint) if spec["engine"]["name"] != "hosted" else None
    )
    lock = engine_lock(spec["engine"]["name"], spec_path.parent, process)
    if lock:
        lock = {**lock, "path": portable_path(lock["path"], base)}
    if process and process.get("executable"):
        process = {
            **process,
            "executable": portable_path(process["executable"], base),
        }
    return {
        "spec": spec,
        "spec_hash": spec_hash(spec),
        "unpinned": missing,
        # Whether the dataset and weights were pinned and the weights
        # verified. The run sets `level` and `hermetic` from the whole
        # checklist (see preflight.level), replacing this first value.
        "hermetic": not missing and verified,
        "model": {
            "served": served,
            "file_sha256": model_file_sha256,
            "verified": verified,
            # The served hash that matched the declared one.
            "matched": weights_match(model, served),
        },
        "dataset": {"sha256_observed": dataset_sha256},
        # For a hosted service: who provides it, and that the result belongs
        # to the day it was made (the service can change behind the name).
        "hosted": (
            {
                "provider": spec["engine"].get("provider"),
                "router": spec["engine"].get("router"),
                "evaluated_on": datetime.now(UTC).date().isoformat(),
            }
            if spec["engine"]["name"] == "hosted"
            else None
        ),
        "engine_reported": engine_reported(endpoint),
        "engine_observed": _engine_observed(endpoint, spec),
        # How the engine says it was started (context, prefix caching, and
        # for SGLang every startup argument), where it can say.
        "engine_configuration": _engine_configuration(endpoint, spec),
        "engine_lock": lock,
        "host": {
            **host(),
            "memory_mib": machine.memory_mib(),
            # Where the model is read from: a reload from a slow disk takes
            # longer, which changes timing but not answers.
            "model_storage": machine.storage(model_location),
        },
        # Tells two machines apart without saying which they are: two runs
        # of one spec on different machines with identical answers are
        # *reproduced*.
        "machine": machine.fingerprint(),
        # The engine's process on this machine, where it can be found: its
        # executable, and the few environment variables that change answers.
        "engine_process": process,
        "weights_precision": machine.weights_precision(model_location),
        "gpus": gpus(),
        "gpu_count": len(found_gpus) if (found_gpus := gpus()) else 0,
        "cuda": cuda_version(),
        "gpu_memory_used_mib": gpu_memory_used(),
        "repository": repository(spec_path.parent),
        "environment": environment(),
        "hermeval_version": __version__,
        "hermeval_revision": hermeval_revision(),
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
