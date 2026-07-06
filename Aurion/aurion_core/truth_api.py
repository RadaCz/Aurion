from __future__ import annotations

"""Truth API (Phase: TRUTH FIREWALL).

This module is an additive, explicit boundary for TRUTH IO.

Design goals
  - Single place to perform canonical TRUTH writes.
  - Single place to compute TRUTH bundle hash.
  - No wall-clock usage, no randomness.
  - Deterministic behavior for identical inputs.

Important
  - This file intentionally does not refactor existing call paths.
  - New call paths should use this API so TRUTH writes remain uniform.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Sequence

from .canonical_json import canonical_dumps
from .scoped_fs import write_json
from .truth import TruthContract, DEFAULT_NON_TRUTH_HINTS, truth_hash


@dataclass(frozen=True)
class TruthHash:
    """Return type for TRUTH hash operations."""

    bundle_hash: str


def compute_truth_hash(*, workdir: str | Path, truth_files: Sequence[str]) -> TruthHash:
    """Compute deterministic TRUTH bundle hash for the given workdir.

    Inputs
      workdir: str|Path (0..1), read-only, must exist
      truth_files: Sequence[str] (1..N), read-only, explicit allowlist

    Output
      TruthHash.bundle_hash is sha256 hex of the canonical bundle.
    """
    wd = Path(workdir)
    # Build an explicit contract so callers can supply a narrowed allowlist
    # (tests do this) while keeping the same non-truth exclusions as v1.
    tc = TruthContract(
        version=TruthContract.v1().version,
        truth_files=tuple(truth_files),
        non_truth_hints=DEFAULT_NON_TRUTH_HINTS,
    )
    h = truth_hash(wd, tc)
    return TruthHash(bundle_hash=h)


def write_truth_json(
    *,
    workdir: str | Path,
    rel_path: str,
    obj: Any,
) -> Path:
    """Write a canonical JSON file into TRUTH scope.

    This is a thin wrapper around aurion_core.scoped_fs.write_json(..., scope="truth").
    """
    wd = Path(workdir)
    return write_json(wd, "truth", rel_path, obj)


def canonicalize_dict(obj: Mapping[str, Any]) -> str:
    """Canonical JSON string for hashing/debugging (no trailing newline)."""
    return canonical_dumps(dict(obj))


def apply_truth_writes(
    *,
    workdir: str | Path,
    writes: Iterable[tuple[str, Any]],
    truth_files: Sequence[str],
) -> Dict[str, Any]:
    """Apply a set of TRUTH writes and return the new TRUTH hash.

    Inputs
      writes: iterable of (rel_path, obj)
      truth_files: the TruthContract allowlist to hash

    Output
      dict with keys: {"bundle_hash": <sha256hex>}

    Failure modes
      - OSError when write fails
      - ValueError when rel_path is invalid for scope rules
    """
    wd = Path(workdir)
    for rel_path, obj in writes:
        write_truth_json(workdir=wd, rel_path=str(rel_path), obj=obj)
    h = compute_truth_hash(workdir=wd, truth_files=truth_files)
    return {"bundle_hash": h.bundle_hash}
