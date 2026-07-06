"""Studio -> Oracle bridge (ops scope).

This creates an oracle request from Studio artifacts.

Constraints:
- Deterministic output (sorted keys, stable ordering)
- No network calls here
- No broad exception handlers (ops discipline)
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from aurion_core.canonical_json import canonical_dumps


@dataclass(frozen=True)
class StudioOracleRequest:
    request_id: str
    payload: Dict[str, Any]


def _sha256_hex(data: bytes) -> str:
    import hashlib

    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _read_text(path: Path, *, limit_chars: int) -> str:
    # Deterministic truncation.
    s = path.read_text(encoding="utf-8")
    if len(s) <= limit_chars:
        return s
    return s[:limit_chars]


def _safe_rel(p: Path) -> str:
    return str(p).replace("\\", "/")


def build_studio_oracle_request(
    *,
    work_root: Path,
    goal: str,
    scope: Sequence[str],
    forbidden: Sequence[str],
    failure_summary_path: Optional[Path],
    extra_files: Sequence[Path] = (),
    max_excerpt_chars: int = 4000,
) -> StudioOracleRequest:
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("goal must be non-empty string")

    scope_list = [str(x) for x in scope]
    if not scope_list:
        raise ValueError("scope must be non-empty")

    outbox = work_root / ".aurion" / "oracle" / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)

    # Deterministic request id.
    seed_obj = {
        "goal": goal,
        "scope": scope_list,
        "forbidden": [str(x) for x in forbidden],
        "cwd": os.getcwd(),
    }
    seed_hash = _sha256_hex(canonical_dumps(seed_obj).encode("utf-8"))
    request_id = f"studio_{seed_hash[:16]}"

    evidence_files: list[Dict[str, Any]] = []

    if failure_summary_path is not None and failure_summary_path.exists():
        txt = _read_text(failure_summary_path, limit_chars=max_excerpt_chars)
        evidence_files.append(
            {
                "path": _safe_rel(failure_summary_path),
                "kind": "summary",
                "sha256": _sha256_hex(txt.encode("utf-8")),
                "excerpt": txt.splitlines()[-200:],
            }
        )

    for p in sorted([Path(x) for x in extra_files], key=lambda q: _safe_rel(Path(q))):
        if not p.exists() or not p.is_file():
            continue
        txt = _read_text(p, limit_chars=max_excerpt_chars)
        evidence_files.append(
            {
                "path": _safe_rel(p),
                "kind": "extra",
                "sha256": _sha256_hex(txt.encode("utf-8")),
                "excerpt": txt.splitlines()[-200:],
            }
        )

    payload: Dict[str, Any] = {
        "request_id": request_id,
        "origin": "studio",
        "goal": goal,
        "contract_scope": scope_list,
        "contract_forbidden": [str(x) for x in forbidden],
        "evidence": {
            "files": evidence_files,
        },
    }

    # Optional Evidence Reasoner pack (if present in this build).
    try:
        from aurion.evidence.reasoner_v1 import build_evidence_pack_v1

        ev = build_evidence_pack_v1(
            verdict="STUDIO_FAIL",
            baseline_hash=None,
            baseline_diff_hash=None,
            failing_tests=(),
            file_refs=tuple(f.get("path", "") for f in evidence_files),
            output_excerpt=tuple(),
        )
        payload["evidence_pack"] = ev.pack
        payload["evidence_pack_hash"] = ev.pack_hash
    except ImportError:
        # Evidence module missing: keep payload minimal.
        pass

    return StudioOracleRequest(request_id=request_id, payload=payload)


def write_studio_oracle_request(req: StudioOracleRequest, *, work_root: Path) -> Path:
    outbox = work_root / ".aurion" / "oracle" / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / f"req_{req.request_id}.json"
    # ops JSON discipline.
    path.write_text(json.dumps(req.payload, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
    return path
