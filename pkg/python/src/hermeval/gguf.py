# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""An order-independent hash of a GGUF model file.

A GGUF file holds metadata (tokenizer, chat template, settings) and named
tensors (the weights). Two files can hold exactly the same metadata and
tensors in a different order, and then their file hashes differ: Ollama, for
one, reorders a GGUF file when it imports it. `weights_hash` hashes each
entry on its own and combines them sorted by name, so the order in the file
does not matter and any change to a value or a weight does.
"""

import hashlib
import mmap
import struct
from pathlib import Path
from typing import Any

MAGIC = b"GGUF"
_SCALARS = {
    0: "B",
    1: "b",
    2: "H",
    3: "h",
    4: "I",
    5: "i",
    6: "f",
    7: "?",
    10: "Q",
    11: "q",
    12: "d",
}
_STRING, _ARRAY = 8, 9


def is_gguf(path: str | Path) -> bool:
    with open(path, "rb") as file:
        return file.read(4) == MAGIC


class _Reader:
    def __init__(self, data: mmap.mmap):
        self.data = data
        self.position = 0

    def scalar(self, code: str):
        (value,) = struct.unpack_from("<" + code, self.data, self.position)
        self.position += struct.calcsize("<" + code)
        return value

    def string(self) -> bytes:
        length = self.scalar("Q")
        value = self.data[self.position : self.position + length]
        self.position += length
        return value

    def value(self, kind: int, digest) -> None:
        """Read one metadata value and feed it to `digest`, with its type."""
        if kind == _STRING:
            text = self.string()
            digest.update(b"s%d:" % len(text) + text)
        elif kind == _ARRAY:
            item_kind = self.scalar("I")
            count = self.scalar("Q")
            digest.update(b"a%d:" % count)
            for _ in range(count):
                self.value(item_kind, digest)
        else:
            code = _SCALARS[kind]
            # The type code is part of the hash; the value is hashed as its
            # exact bytes in the file.
            size = struct.calcsize("<" + code)
            end = self.position + size
            digest.update(code.encode() + self.data[self.position : end])
            self.position = end


def weights_hash(path: str | Path) -> str:
    """SHA-256 over a GGUF file's metadata and tensors, whatever their order."""
    return _complete(path, _weights_hash)


def _complete(path: str | Path, read: Any, *rest: Any) -> Any:
    """Run `read` on the file; a file that ends early is a clear error."""
    try:
        return read(path, *rest)
    except (struct.error, IndexError, KeyError, UnicodeDecodeError) as error:
        raise ValueError(f"{path} is not a complete GGUF file ({error})") from error


def _weights_hash(path: str | Path) -> str:
    with open(path, "rb") as file:
        data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
    try:
        if data[:4] != MAGIC:
            raise ValueError(f"{path} is not a GGUF file")
        reader = _Reader(data)
        reader.position = 4
        version = reader.scalar("I")
        if version not in (2, 3):
            raise ValueError(f"{path}: GGUF version {version} is not supported")
        tensor_count = reader.scalar("Q")
        metadata_count = reader.scalar("Q")

        entries = []
        alignment = 32
        for _ in range(metadata_count):
            key = reader.string()
            kind = reader.scalar("I")
            start = reader.position
            digest = hashlib.sha256()
            reader.value(kind, digest)
            if key == b"general.alignment":
                alignment = struct.unpack_from("<I", data, start)[0]
            entries.append(b"metadata\t" + key + b"\t" + digest.hexdigest().encode())

        tensors = []
        for _ in range(tensor_count):
            name = reader.string()
            dimensions = [reader.scalar("Q") for _ in range(reader.scalar("I"))]
            kind = reader.scalar("I")
            offset = reader.scalar("Q")
            tensors.append((name, dimensions, kind, offset))

        # A tensor's bytes run to the next tensor's offset (or the file's end).
        base = -(-reader.position // alignment) * alignment
        offsets = sorted(tensor[3] for tensor in tensors) + [len(data) - base]
        end = dict(zip(offsets, offsets[1:], strict=False))
        for name, dimensions, kind, offset in tensors:
            content = hashlib.sha256(data[base + offset : base + end[offset]])
            shape = ",".join(map(str, dimensions)).encode()
            entries.append(
                b"tensor\t%s\t%s\t%d\t%s"
                % (name, shape, kind, content.hexdigest().encode())
            )
    finally:
        data.close()
    return hashlib.sha256(b"\n".join(sorted(entries))).hexdigest()


def _decode(reader: _Reader, kind: int) -> Any:
    """Read one metadata value as a Python value."""
    if kind == _STRING:
        return reader.string().decode("utf-8", errors="replace")
    if kind == _ARRAY:
        item_kind = reader.scalar("I")
        count = reader.scalar("Q")
        return [_decode(reader, item_kind) for _ in range(count)]
    return reader.scalar(_SCALARS[kind])


def metadata(path: str | Path, keys: set[str]) -> dict[str, Any]:
    """The values of the metadata `keys` that a GGUF file has.

    Values not asked for are skipped without being decoded, so asking for a
    few small keys of a large file is quick.
    """
    return _complete(path, _metadata, keys)


def _metadata(path: str | Path, keys: set[str]) -> dict[str, Any]:
    with open(path, "rb") as file:
        data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
    try:
        if data[:4] != MAGIC:
            raise ValueError(f"{path} is not a GGUF file")
        reader = _Reader(data)
        reader.position = 4
        reader.scalar("I")
        reader.scalar("Q")
        metadata_count = reader.scalar("Q")
        found = {}
        for _ in range(metadata_count):
            key = reader.string().decode("utf-8", errors="replace")
            kind = reader.scalar("I")
            if key in keys:
                found[key] = _decode(reader, kind)
            else:
                reader.value(kind, hashlib.sha256())
        return found
    finally:
        data.close()
