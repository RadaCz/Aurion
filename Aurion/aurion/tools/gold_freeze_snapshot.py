"""aurion.tools.gold_freeze_snapshot

Deterministic GOLD FREEZE snapshot creation for Aurion Autopilot.

Purpose
-------
When an Autopilot run returns verdict FREEZE, we materialize a reproducible
"gold bundle" artifact containing the *exact bytes* of touched repo files,
plus a hash-chain for tamper-evidence.

Constraints
-----------
- No timestamps
- No uuid/random
- Deterministic ordering (sorted paths)
- JSON outputs in ops scope must pin: sort_keys=True, ensure_ascii=False
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from aurion.tools.factory_autopilot_cli import _canonical_json_bytes, _sha256_hex


@dataclass(frozen=True)
class GoldBundleWriteResult:
    bundle_relpath: str  # posix path, relative to work_root
    bundle_hash: str
    prev_hash: Optional[str]


def _posix_rel(p: Path, base: Path) -> str:
    return str(p.relative_to(base)).replace("\\", "/")


def _gold_dir(work_root: Path) -> Path:
    return (work_root / ".aurion" / "gold")


def _gold_chain_path(work_root: Path) -> Path:
    return (work_root / ".aurion" / "gold_chain.jsonl")

def _gold_latest_path(work_root: Path) -> Path:
    return (work_root / ".aurion" / "gold_latest.json")


def read_gold_latest(work_root: Path) -> Optional[Dict[str, Any]]:
    lp = _gold_latest_path(work_root)
    if not lp.exists():
        return None
    obj = json.loads(lp.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("gold_latest.json must be an object")
    return obj


def write_gold_latest(
    *,
    work_root: Path,
    seq: int,
    contract_id: str,
    bundle_relpath: str,
    bundle_hash: str,
    prev_hash: Optional[str],
) -> None:
    lp = _gold_latest_path(work_root)
    lp.parent.mkdir(parents=True, exist_ok=True)
    obj: Dict[str, Any] = {
        "seq": int(seq),
        "contract_id": contract_id,
        "bundle_path": bundle_relpath,
        "bundle_hash": bundle_hash,
        "prev_hash": prev_hash,
    }
    lp.write_text(json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2), encoding="utf-8")



def _read_prev_chain_hash(work_root: Path) -> Optional[str]:
    cp = _gold_chain_path(work_root)
    if not cp.exists():
        return None
    # read last non-empty line
    last: Optional[str] = None
    for line in cp.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s:
            last = s
    if last is None:
        return None
    obj = json.loads(last)
    if isinstance(obj, dict):
        v = obj.get("bundle_hash")
        return str(v) if isinstance(v, str) else None
    return None


def _file_sha256_bytes(data: bytes) -> str:
    return _sha256_hex(data)


def write_gold_bundle(
    *,
    work_root: Path,
    seq: int,
    contract_id: str,
    repo_root: Path,
    touched_files: Sequence[str],
    contract: Mapping[str, Any],
    contract_hash: str,
    work_item_hash: str,
) -> GoldBundleWriteResult:
    """Write deterministic gold bundle + append chain entry.

    touched_files are normalized posix paths relative to repo_root.
    """
    if seq <= 0:
        raise ValueError("seq must be positive")
    if not contract_id:
        raise ValueError("contract_id must be non-empty")
    repo_root_r = repo_root.resolve()
    if not repo_root_r.exists():
        raise FileNotFoundError(f"repo_root does not exist: {repo_root_r}")

    prev_hash = _read_prev_chain_hash(work_root)

    td = sorted({p.replace("\\", "/") for p in touched_files if p})
    files_obj: Dict[str, Dict[str, str]] = {}

    for rel in td:
        abs_path = (repo_root_r / rel).resolve()
        # Ensure file is inside repo_root
        if repo_root_r not in abs_path.parents and abs_path != repo_root_r:
            raise ValueError(f"touched file escapes repo_root: {rel}")
        if not abs_path.exists():
            # Snapshot must represent reality; missing file is an error.
            raise FileNotFoundError(f"touched file missing: {rel}")

        data = abs_path.read_bytes()
        files_obj[rel] = {
            "sha256": _file_sha256_bytes(data),
            "b64": base64.b64encode(data).decode("ascii"),
        }

    bundle_obj: Dict[str, Any] = {
        "seq": int(seq),
        "contract_id": contract_id,
        "prev_hash": prev_hash,
        "contract_hash": contract_hash,
        "work_item_hash": work_item_hash,
        "touched_files": td,
        "files": files_obj,
        "contract": dict(contract),
    }

    bundle_hash = _sha256_hex(_canonical_json_bytes(bundle_obj))

    gd = _gold_dir(work_root)
    gd.mkdir(parents=True, exist_ok=True)

    bundle_name = f"gold_{seq:06d}_{contract_id}.json"
    bundle_path = gd / bundle_name

    # Pretty file for humans; hash is computed from canonical bytes above.
    bundle_path.write_text(
        json.dumps(bundle_obj, sort_keys=True, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Append chain entry (append-only)
    chain_entry = {
        "seq": int(seq),
        "contract_id": contract_id,
        "bundle_path": _posix_rel(bundle_path, work_root),
        "bundle_hash": bundle_hash,
        "prev_hash": prev_hash,
    }
    cp = _gold_chain_path(work_root)
    cp.parent.mkdir(parents=True, exist_ok=True)
    with cp.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(chain_entry, sort_keys=True, ensure_ascii=False) + "\n")

    write_gold_latest(work_root=work_root, seq=seq, contract_id=contract_id, bundle_relpath=_posix_rel(bundle_path, work_root), bundle_hash=bundle_hash, prev_hash=prev_hash)

    return GoldBundleWriteResult(
        bundle_relpath=_posix_rel(bundle_path, work_root),
        bundle_hash=bundle_hash,
        prev_hash=prev_hash,
    )
