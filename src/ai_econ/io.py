"""Bounded JSON input and deterministic JSON output for local files."""

import hashlib
import json
import os
import stat
from pathlib import Path

MAX_JSON_BYTES = 8 * 1024 * 1024


def _unique_items(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"invalid JSON number: {value}")


def read_regular_bytes(path, *, limit):
    """Read at most limit bytes from a regular file, including through a symlink."""
    path = Path(path)
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError(f"expected a regular file: {path}")
        with open(descriptor, "rb", closefd=False) as stream:
            content = stream.read(limit + 1)
    finally:
        os.close(descriptor)
    if len(content) > limit:
        raise ValueError(f"file exceeds {limit} bytes: {path}")
    return content


def read_json(path, *, limit=MAX_JSON_BYTES):
    """Load a finite, uniquely keyed JSON object from a local file."""
    content = read_regular_bytes(path, limit=limit)
    value = json.loads(
        content.decode("utf-8"), object_pairs_hook=_unique_items, parse_constant=_invalid_constant
    )
    if not isinstance(value, dict):
        raise TypeError(f"expected a JSON object: {path}")
    # Encoding also rejects float overflow such as 1e999.
    canonical_json(value)
    return value


def canonical_json(value):
    return json.dumps(
        value, allow_nan=False, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


def json_digest(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def display_json(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
