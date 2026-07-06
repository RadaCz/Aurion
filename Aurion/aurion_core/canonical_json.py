from __future__ import annotations

import hashlib
import json
from typing import Any, TextIO


def canonical_dumps(obj: Any) -> str:
    """Deterministic JSON serialization for proof/replay/hash.

    This is the only approved byte-truth for hashing and replay/proof artifacts.
    It is NOT meant for human-readable logs.
    """
    return json.dumps(
        obj,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def canonical_dump(obj: Any, fp: TextIO) -> None:
    """Write canonical JSON string to a file-like object."""
    fp.write(canonical_dumps(obj))


def canonical_hash(obj: Any) -> str:
    """sha256 hex of canonical JSON UTF-8 bytes."""
    b = canonical_dumps(obj).encode("utf-8")
    return hashlib.sha256(b).hexdigest()
