"""Truth formalization (CORE PRAVDA).

This module is deliberately small and deterministic.
It defines:
  - Truth Contract (which files constitute truth)
  - Truth Bundle (ordered list of files + bytes)
  - Truth Hash (sha256 over the bundle)
  - Truth Epoch Log (append-only)
  - Truth Event Log helpers (append-only JSONL)

Notes:
  - Wall-clock time is forbidden in truth scope.
  - Paths are relative to a *workdir* (AURION_DATA_DIR).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple, Any

from aurion_core.canonical_json import canonical_dumps


# -----------------------------
# Truth Contract (v1)
# -----------------------------

DEFAULT_TRUTH_FILES_V1: Tuple[str, ...] = (
    # Core world state
    "world.json",
    "players.json",
    "villages.json",
    "heroes.json",
    "expeditions.json",
    "alliances.json",
    "market.json",
    "dungeons.json",
    "poi_state.json",
    "occupied_tiles.json",
    "tiles.json",
    "economy_state.json",
    "economy_metrics.json",
    "season_state.json",
    "season_ruleset.json",

    # Tech/progression (alpha, but truth-scoped)
    "research.json",

    # Audit / rules
    "audit.json",
    "ruleset.json",
    "world_meta.json",
    "economy_state.json",
    "economy_metrics.json",
    "season_state.json",
    "season_ruleset.json",

    # Replay drivers (append-only logs)
    "commands.jsonl",
    "events.jsonl",
    "epoch_log.jsonl",
    "ledger.jsonl",
    "wallet_ledger.jsonl",

    # Activity (append-only log used for quest evaluation)
    "activity_events.jsonl",
)

# Files that are explicitly NOT truth.
# (These can exist in workdir, but they must be excluded from truth_hash.)
DEFAULT_NON_TRUTH_HINTS: Tuple[str, ...] = (
    "ticker_status.json",
    "latest_tick_summary.json",
    "last_tick_summary.json",
    "leaderboard.json",
    "player_stats.json",
    "health.json",
    "status.json",
    "ops_status.json",
)


@dataclass(frozen=True)
class TruthContract:
    version: str
    truth_files: Tuple[str, ...]
    non_truth_hints: Tuple[str, ...]

    @staticmethod
    def v1() -> "TruthContract":
        return TruthContract(
            version="truth_contract_v1",
            truth_files=DEFAULT_TRUTH_FILES_V1,
            non_truth_hints=DEFAULT_NON_TRUTH_HINTS,
        )


# -----------------------------
# Truth Bundle + Hash
# -----------------------------

def _existing_truth_paths(workdir: Path, contract: TruthContract) -> List[Path]:
    """Return existing truth file paths (relative order preserved)."""
    out: List[Path] = []
    for rel in contract.truth_files:
        p = workdir / rel
        if p.exists() and p.is_file():
            out.append(p)
    # Keep order as defined by the contract (NOT filesystem order).
    return out


def truth_bundle(workdir: Path, contract: Optional[TruthContract] = None) -> List[Tuple[str, bytes]]:
    """Return ordered list of (relative_path, bytes) for truth hashing."""
    contract = contract or TruthContract.v1()
    workdir = Path(workdir)
    items: List[Tuple[str, bytes]] = []
    for p in _existing_truth_paths(workdir, contract):
        rel = p.relative_to(workdir).as_posix()
        items.append((rel, p.read_bytes()))
    return items


def truth_hash(workdir: Path, contract: Optional[TruthContract] = None) -> str:
    """Compute sha256 over the truth bundle bytes.

    Hash format:
      sha256( for each file: b"FILE\0" + relpath + b"\0" + len(bytes) + b"\0" + bytes )
    """
    h = hashlib.sha256()
    for rel, b in truth_bundle(Path(workdir), contract):
        h.update(b"FILE\0")
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(str(len(b)).encode("ascii"))
        h.update(b"\0")
        h.update(b)
    return h.hexdigest()


# -----------------------------
# Epoch Log (append-only JSONL)
# -----------------------------

def epoch_log_path(workdir: Path) -> Path:
    return Path(workdir) / "epoch_log.jsonl"


def append_epoch(
    workdir: Path,
    *,
    epoch_id: int,
    kind: str,
    truth_hash_before: str,
    truth_hash_after: str,
    meta: Optional[Dict[str, Any]] = None,
) -> None:
    """Append a deterministic epoch record to epoch_log.jsonl.

    meta must be JSON-serializable and should avoid wall-clock time.
    """
    rec: Dict[str, Any] = {
        "epoch_id": int(epoch_id),
        "kind": str(kind),
        "truth_hash_before": str(truth_hash_before),
        "truth_hash_after": str(truth_hash_after),
    }
    if meta:
        rec["meta"] = meta
    p = epoch_log_path(Path(workdir))
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(rec) + "\n")


def next_epoch_id(workdir: Path) -> int:
    """Compute next epoch id from the log (purely by reading the file).

    LOCKED: epoch_log.jsonl is evidence. Malformed lines must not be ignored.
    """
    from .errors import InvariantError

    p = epoch_log_path(Path(workdir))
    if not p.exists():
        return 1
    last = 0
    with p.open('r', encoding='utf-8') as f:
        for idx, line in enumerate(f, start=1):
            raw = line.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                last = max(last, int(obj.get('epoch_id', 0)))
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                raise InvariantError(f'epoch_log.jsonl malformed at line {idx}: {raw!r}') from exc
    return last + 1


# -----------------------------
# Event Log helpers (append-only JSONL)
# -----------------------------

def append_event(workdir: Path, *, event: Dict[str, Any], file_name: str = "events.jsonl") -> None:
    """Append an event record to the event log.

    NOTE: the event is written canonically (sorted keys).
    """
    p = Path(workdir) / file_name
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical_dumps(event) + "\n")


# -----------------------------
# Truth snapshots (for promote/rollback)
# -----------------------------

def snapshots_root(workdir: Path) -> Path:
    return Path(workdir) / "truth_snapshots"


def snapshot_truth(
    workdir: Path,
    *,
    contract: Optional[TruthContract] = None,
    truth_hash_value: Optional[str] = None,
) -> Path:
    """Create/refresh a snapshot directory for the current truth.

    Snapshot path:
      <workdir>/truth_snapshots/<truth_hash>/

    The snapshot stores only truth files (bytes), never ops.
    """
    wd = Path(workdir)
    contract = contract or TruthContract.v1()
    th = truth_hash_value or truth_hash(wd, contract)
    root = snapshots_root(wd) / th
    root.mkdir(parents=True, exist_ok=True)

    present = set()
    for rel, b in truth_bundle(wd, contract):
        present.add(rel)
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)

    # Best-effort cleanup: remove stale files from previous snapshots.
    for p in sorted(root.rglob("*"), key=lambda _p: _p.as_posix()):
        if p.is_dir():
            continue
        rel = p.relative_to(root).as_posix()
        if rel not in present:
            p.unlink(missing_ok=True)

    return root


def restore_truth_from_snapshot(
    workdir: Path,
    *,
    snapshot_hash: str,
    contract: Optional[TruthContract] = None,
) -> None:
    """Restore truth files in workdir from a snapshot.

    This overwrites existing truth files and deletes truth files that are not present
    in the snapshot (within the contract list).
    """
    wd = Path(workdir)
    contract = contract or TruthContract.v1()
    src = snapshots_root(wd) / str(snapshot_hash)
    if not src.exists() or not src.is_dir():
        raise FileNotFoundError(f"snapshot not found: {src}")

    # Apply snapshot bytes
    present: set[str] = set()
    for rel in contract.truth_files:
        sp = src / rel
        wp = wd / rel
        if sp.exists() and sp.is_file():
            wp.parent.mkdir(parents=True, exist_ok=True)
            wp.write_bytes(sp.read_bytes())
            present.add(rel)

    # Remove truth files in workdir that are contract-listed but missing in snapshot
    for rel in contract.truth_files:
        if rel in present:
            continue
        p = wd / rel
        if p.exists() and p.is_file():
            p.unlink(missing_ok=True)