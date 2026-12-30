# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""What the machine and the engine's process can tell about themselves.

Everything here is best effort and never raises: a value that cannot be
found is None, and the checklist then says the input is declared rather
than verified.

- `engine_process`: for an engine on this machine, the process listening on
  the endpoint's port, its executable, and the values of a short list of
  environment variables that change answers (`VLLM_BATCH_INVARIANT`, ...).
  Only those names are read, never the whole environment, which can hold
  keys.
- `memory_mib`, `storage`: the machine's memory, and the filesystem the
  model is read from (a reload from a slow disk takes longer).
- `fingerprint`: a random identifier of this installation, kept in
  hermeval's cache, that tells two installations apart without saying
  anything about the machine, for *reproduced*.
- `weights_precision`: the number formats a model file stores its weights
  in, read from the file.
"""

import json
import os
import re
import secrets
import shutil
import struct
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

# Environment variables that change how an engine computes, read from the
# engine's process where the operating system allows it. Nothing else of
# its environment is read.
ENGINE_VARIABLES = (
    "VLLM_BATCH_INVARIANT",
    "VLLM_ATTENTION_BACKEND",
    "VLLM_USE_FLASHINFER_SAMPLER",
    "VLLM_ENABLE_V1_MULTIPROCESSING",
    "CUBLAS_WORKSPACE_CONFIG",
    "CUDA_VISIBLE_DEVICES",
    "OLLAMA_FLASH_ATTENTION",
    "OLLAMA_KV_CACHE_TYPE",
    "OLLAMA_NUM_PARALLEL",
)

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}

# Where the system keeps the programs hermeval asks about the machine, for
# when they are not on PATH: a Terminal has /usr/sbin and /bin on it, a Nix
# build, launchd or a minimal container does not. macOS's paths first.
SYSTEM_PROGRAMS = {
    "sysctl": ("/usr/sbin/sysctl", "/sbin/sysctl"),
    "lsof": ("/usr/sbin/lsof", "/usr/bin/lsof"),
    "ps": ("/bin/ps", "/usr/bin/ps"),
}


def program(name: str) -> str:
    """The program to run for `name`: the one on PATH, else the system's own
    copy at its fixed place, else `name` (which then fails to run)."""
    if shutil.which(name):
        return name
    for path in SYSTEM_PROGRAMS.get(name, ()):
        if os.access(path, os.X_OK):
            return path
    return name


def _run(*arguments: str) -> str | None:
    arguments = (program(arguments[0]), *arguments[1:])
    try:
        result = subprocess.run(arguments, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _port(endpoint: str) -> int | None:
    parsed = urlparse(endpoint)
    if parsed.hostname not in LOCAL_HOSTS:
        return None
    if parsed.port:
        return parsed.port
    return 443 if parsed.scheme == "https" else 80


def is_local(endpoint: str) -> bool:
    """Whether the endpoint is on this machine (localhost or a loopback
    address), so that a file the engine names is the file hermeval can read."""
    host = urlparse(endpoint).hostname or ""
    return host in LOCAL_HOSTS or host.startswith("127.")


def _listening_pid_proc(port: int, proc: Path = Path("/proc")) -> int | None:
    """On Linux, the process listening on `port`, from /proc alone (no
    `lsof`, which containers often lack): the listening sockets in
    /proc/net/tcp and tcp6, then the process holding one of them open."""
    inodes = set()
    for table in ("tcp", "tcp6"):
        try:
            lines = (proc / "net" / table).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            fields = line.split()
            # local_address is HEX_IP:HEX_PORT; state 0A is LISTEN.
            if len(fields) > 9 and fields[3] == "0A":
                if int(fields[1].rsplit(":", 1)[1], 16) == port:
                    inodes.add(fields[9])
    if not inodes:
        return None
    wanted = {f"socket:[{inode}]" for inode in inodes}
    for entry in sorted(proc.iterdir(), key=lambda p: p.name):
        if not entry.name.isdigit():
            continue
        try:
            for fd in (entry / "fd").iterdir():
                if os.readlink(fd) in wanted:
                    return int(entry.name)
        except OSError:  # gone, or another user's
            continue
    return None


def listening_pid(endpoint: str) -> int | None:
    """The process listening on the endpoint's port, when the engine runs on
    this machine: from /proc on Linux, else (macOS) with `lsof`."""
    port = _port(endpoint)
    if port is None:
        return None
    if Path("/proc/net/tcp").exists():
        found = _listening_pid_proc(port)
        if found is not None:
            return found
    output = _run("lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t")
    if not output:
        return None
    try:
        return int(output.splitlines()[0])
    except ValueError:
        return None


def executable(pid: int) -> str | None:
    """The process's executable, as a full path: /proc on Linux; elsewhere
    (macOS) the process's text file from `lsof`, since `ps` gives only the
    name a program was started by when it was found on PATH; `ps` last."""
    link = Path(f"/proc/{pid}/exe")
    try:
        return os.readlink(link)
    except OSError:
        pass
    output = _run("lsof", "-a", "-p", str(pid), "-d", "txt", "-Fn")
    for line in (output or "").splitlines():
        # The first text file lsof lists is the program itself; libraries
        # come after it.
        if line.startswith("n/"):
            return line[1:]
    output = _run("ps", "-p", str(pid), "-o", "comm=")
    return output or None


def command_line(pid: int) -> list[str] | None:
    """The process's arguments, where they can be read."""
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]
    except OSError:
        pass
    output = _run("ps", "-p", str(pid), "-o", "args=")
    return output.split() if output else None


def engine_variables(pid: int) -> dict[str, str] | None:
    """The values of ENGINE_VARIABLES in the process's environment, or None
    when its environment cannot be read (not Linux, or another user's
    process). A variable that is not set is left out."""
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return None
    found = {}
    for entry in raw.split(b"\0"):
        name, _, value = entry.decode("utf-8", "replace").partition("=")
        if name in ENGINE_VARIABLES:
            found[name] = value
    return found


def engine_process(endpoint: str) -> dict[str, Any] | None:
    """What can be seen of the engine's process, or None when it is not on
    this machine or cannot be found."""
    pid = listening_pid(endpoint)
    if pid is None:
        return None
    path = executable(pid)
    arguments = command_line(pid)
    # A Python engine (vLLM, SGLang) runs under its interpreter: the module
    # it runs is in the arguments.
    # The interpreter as it was started (argv[0]), not resolved: a uv
    # environment's bin/python is a link to the Python it was made with
    # (from the Nix store, in hermeval's shells), so the executable alone
    # does not say which environment, and so which engine build, runs.
    interpreter = arguments[0] if arguments and arguments[0].startswith("/") else None
    found = {
        "executable": path,
        "interpreter": interpreter,
        "nix_store": bool(path and path.startswith("/nix/store/")),
        "python_module": _module(arguments),
        "variables": engine_variables(pid),
    }
    module = found["python_module"] or ""
    if module.startswith("vllm"):
        # Where vLLM takes its default sampling settings from: "auto" (the
        # default: the model's generation_config.json) or "vllm" (its own).
        found["generation_config"] = _option(arguments, "--generation-config")
    return found


def _option(arguments: list[str] | None, name: str) -> str | None:
    """The value of `name` on a command line (`--name value` or
    `--name=value`), or None when it is not there."""
    words = arguments or []
    for index, word in enumerate(words):
        if word == name and index + 1 < len(words):
            return words[index + 1]
        if word.startswith(name + "="):
            return word.split("=", 1)[1]
    return None


def _module(arguments: list[str] | None) -> str | None:
    if not arguments:
        return None
    for index, word in enumerate(arguments[:-1]):
        if word == "-m":
            return arguments[index + 1]
    name = Path(arguments[0]).name
    return name if name in ("vllm", "sglang") else None


def memory_mib() -> int | None:
    """The machine's memory, in MiB."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    output = _run("sysctl", "-n", "hw.memsize")
    try:
        return int(output) // (1024 * 1024) if output else None
    except ValueError:
        return None


def storage(path: str | Path | None) -> dict[str, Any] | None:
    """The filesystem a path is on: its type and device, from the mount
    table, and on Linux whether the disk spins."""
    if not path:
        return None
    try:
        target = Path(path).resolve()
    except OSError:
        return None
    mounts = []
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            device, point, kind, *_ = line.split()
            mounts.append((point.replace("\\040", " "), device, kind))
    except OSError:
        output = _run("mount") or ""
        for line in output.splitlines():
            found = re.match(r"(\S+) on (.+?) \(([^,)]+)", line)
            if found:
                mounts.append((found.group(2), found.group(1), found.group(3)))
    best = None
    for point, device, kind in mounts:
        if (str(target) + "/").startswith(point.rstrip("/") + "/") and (
            best is None or len(point) > len(best[0])
        ):
            best = (point, device, kind)
    if best is None:
        return None
    found = {"filesystem": best[2], "device": Path(best[1]).name}
    rotational = _rotational(best[1])
    if rotational is not None:
        found["rotational"] = rotational
    return found


def _rotational(device: str) -> bool | None:
    name = Path(device).name
    for candidate in (name, re.sub(r"p?\d+$", "", name)):
        try:
            text = Path(f"/sys/block/{candidate}/queue/rotational").read_text()
            return text.strip() == "1"
        except OSError:
            continue
    return None


def cache_directory() -> Path:
    """hermeval's cache: $XDG_CACHE_HOME/hermeval, else ~/.cache/hermeval."""
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "hermeval"


def fingerprint() -> str | None:
    """A random identifier for this installation of hermeval, made once
    (16 hexadecimal digits from `secrets`) and kept in hermeval's cache
    (`machine-id`), so that runs from one installation share it and runs
    from two installations differ. Nothing about the machine goes into it:
    no host name, machine id or hardware identifier is read. A new
    installation, or a container made again, gets a new one. None when the
    cache cannot be read or written."""
    path = cache_directory() / "machine-id"
    try:
        found = path.read_text().strip()
        if re.fullmatch(r"[0-9a-f]{16}", found):
            return found
    except OSError:
        pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        made = secrets.token_hex(8)
        path.write_text(made + "\n")
        return made
    except OSError:
        return None


# ---- weights precision, from the file

# GGUF tensor types by number (ggml's enum), for the common ones.
GGUF_TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 6: "Q5_0", 7: "Q5_1", 8: "Q8_0",
    10: "Q2_K", 11: "Q3_K", 12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 15: "Q8_K",
    30: "BF16",
}  # fmt: skip


def weights_precision(path: str | Path | None) -> dict[str, Any] | None:
    """The number formats a model's weights are stored in: a GGUF file's
    file type and its tensor types' shares of the bytes, or a model
    directory's safetensors dtypes by their shares of the values. None when
    the file cannot be read."""
    if not path:
        return None
    path = Path(path)
    try:
        if path.is_dir():
            return _safetensors_precision(path)
        if path.is_file():
            return _gguf_precision(path)
    except (OSError, ValueError, KeyError, struct.error):
        return None
    return None


def _summary(counts: Counter, source: str) -> dict[str, Any] | None:
    if not counts:
        return None
    total = sum(counts.values())
    return {
        "source": source,
        "main": counts.most_common(1)[0][0],
        "shares": {k: round(v / total, 4) for k, v in counts.most_common()},
    }


def _safetensors_precision(directory: Path) -> dict[str, Any] | None:
    counts: Counter = Counter()
    for file in sorted(directory.glob("*.safetensors")):
        with open(file, "rb") as handle:
            start = handle.read(8)
            if len(start) < 8:
                continue
            (length,) = struct.unpack("<Q", start)
            # A truncated or foreign file: its "length" can be anything.
            if length > file.stat().st_size - 8:
                continue
            try:
                header = json.loads(handle.read(length))
            except ValueError:
                continue
        for name, entry in header.items():
            if name == "__metadata__":
                continue
            size = 1
            for dimension in entry["shape"]:
                size *= dimension
            counts[entry["dtype"]] += size
    return _summary(counts, "safetensors")


# llama.cpp's file types (`general.file_type`), for the common ones.
FILE_TYPES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 7: "Q8_0", 8: "Q5_0", 9: "Q5_1",
    10: "Q2_K", 11: "Q3_K_S", 12: "Q3_K_M", 13: "Q3_K_L", 14: "Q4_K_S",
    15: "Q4_K_M", 16: "Q5_K_S", 17: "Q5_K_M", 18: "Q6_K", 32: "BF16",
}  # fmt: skip


def _gguf_precision(file: Path) -> dict[str, Any] | None:
    """A GGUF file's precision: its file type as the file names it (for a
    quantised file, Q4_K_M rather than the commonest tensor type), and each
    tensor type's share of the weights' bytes."""
    from hermeval import gguf

    counts: Counter = Counter()
    for tensor in gguf.tensor_infos(file):
        size = gguf.tensor_bytes(tensor["type"], tensor["shape"])
        if size is None:  # a type whose layout is not known: count values
            size = 1
            for dimension in tensor["shape"]:
                size *= dimension
        counts[GGUF_TYPES.get(tensor["type"], f"type {tensor['type']}")] += size
    found = _summary(counts, "gguf")
    if found is None:
        return None
    kind = gguf.metadata(file, {"general.file_type"}).get("general.file_type")
    if isinstance(kind, int):
        found["main"] = FILE_TYPES.get(kind, f"file type {kind}")
        found["file_type"] = kind
    return found


def container_image(endpoint: str) -> dict[str, Any] | None:
    """The container publishing the endpoint's port, as docker or podman
    reports it: its image as named, the image's id and its repository
    digests. None when neither tool is here or no container publishes it."""
    port = _port(endpoint)
    if port is None:
        return None
    for tool in ("docker", "podman"):
        found = _run(tool, "ps", "--filter", f"publish={port}", "--format", "{{.ID}}")
        if not found or not found.strip():
            continue
        container = found.split()[0]
        named = _run(tool, "inspect", "--format", "{{.Config.Image}}", container)
        image = _run(tool, "inspect", "--format", "{{.Image}}", container)
        digests = None
        if image:
            digests = _run(
                tool,
                "image",
                "inspect",
                "--format",
                "{{json .RepoDigests}}",
                image.strip(),
            )
        try:
            listed = json.loads(digests) if digests else []
        except ValueError:
            listed = []
        return {
            "tool": tool,
            "container": container,
            "image": (named or "").strip() or None,
            "image_id": (image or "").strip() or None,
            "digests": [d for d in listed if isinstance(d, str)],
        }
    return None


def _distributions(environment: Path) -> dict[str, str]:
    """Installed packages in a virtual environment, name to version, from
    its .dist-info folders (names normalised as uv.lock writes them)."""
    found = {}
    for info in environment.glob("lib/python*/site-packages/*.dist-info"):
        stem = info.name[: -len(".dist-info")]
        name, _, version = stem.rpartition("-")
        if name:
            found[re.sub(r"[-_.]+", "-", name).lower()] = version
    return found


def lock_mismatches(lock_path: str | Path, environment: Path) -> list[str] | None:
    """Packages whose installed version in `environment` differs from the
    version uv.lock pins (or that are missing), as "name lock -> installed";
    None when the lock or the environment cannot be read."""
    try:
        import tomllib

        lock = tomllib.loads(Path(lock_path).read_text())
    except (OSError, ValueError):
        return None
    installed = _distributions(environment)
    if not installed:
        return None
    pinned = {}
    for package in lock.get("package", []):
        source = package.get("source") or {}
        if "editable" in source or "virtual" in source:
            continue  # the project itself
        name = re.sub(r"[-_.]+", "-", str(package.get("name", ""))).lower()
        pinned[name] = str(package.get("version", ""))
    differ = []
    for name, version in sorted(pinned.items()):
        have = installed.get(name)
        # A lock covers every platform; a package for another one is not
        # installed here, so only installed packages are compared.
        if have is not None and have != version:
            differ.append(f"{name} {version} -> {have}")
    return differ
