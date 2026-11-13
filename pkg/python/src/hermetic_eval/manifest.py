"""The environment manifest: what a run actually ran on.

The spec says what was declared; the manifest records what was observed, so
that two results can be compared input by input.
"""

import json
import platform
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermetic_eval.spec import sha256_file, spec_hash, unpinned


def _command(*arguments: str, cwd: Path | None = None) -> str | None:
    """A command's output, or None when it is missing or fails."""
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
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "cpu": cpu,
        "python": sys.version.split()[0],
    }


def gpus() -> list[str] | None:
    """NVIDIA GPUs with driver version, or None without `nvidia-smi`."""
    output = _command(
        "nvidia-smi",
        "--query-gpu=name,driver_version,memory.total",
        "--format=csv,noheader",
    )
    return output.splitlines() if output else None


def repository(start: Path) -> dict[str, Any]:
    """The commit and flake.lock of the repository the spec is in."""
    root = _command("git", "rev-parse", "--show-toplevel", cwd=start)
    if root is None:
        return {}
    lock = Path(root) / "flake.lock"
    return {
        "commit": _command("git", "rev-parse", "HEAD", cwd=start),
        "dirty": bool(_command("git", "status", "--porcelain", cwd=start)),
        "flake_lock_sha256": sha256_file(lock) if lock.exists() else None,
    }


def engine_reported(endpoint: str) -> Any:
    """What the engine says about itself: its `/models` listing."""
    try:
        with urllib.request.urlopen(f"{endpoint}/models", timeout=20) as response:
            return json.loads(response.read())
    except (OSError, ValueError) as error:
        return {"error": str(error)}


def build(
    spec: dict[str, Any],
    spec_path: Path,
    endpoint: str,
    dataset_sha256: str,
    model_sha256: str | None,
) -> dict[str, Any]:
    from hermetic_eval import __version__

    missing = unpinned(spec)
    model_verified = model_sha256 is not None and model_sha256 == spec["model"].get(
        "sha256"
    )
    return {
        "spec": spec,
        "spec_hash": spec_hash(spec),
        "unpinned": missing,
        # Hermetic only if every hash is declared and the model file on this
        # machine was checked against it.
        "hermetic": not missing and model_verified,
        "model": {"sha256_observed": model_sha256, "verified": model_verified},
        "dataset": {"sha256_observed": dataset_sha256},
        "engine_reported": engine_reported(endpoint),
        "host": host(),
        "gpus": gpus(),
        "repository": repository(spec_path.parent),
        "hermetic_eval_version": __version__,
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
