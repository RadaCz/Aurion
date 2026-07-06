from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Sequence


def _canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _sha256_hex(b: bytes) -> str:
    import hashlib

    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


@dataclass(frozen=True)
class OracleLoopDecision:
    allowed: bool
    reason: Optional[str]
    request_attempts: int
    diff_attempts: int
    max_attempts: int


def _state_path(work_root: Path) -> Path:
    return work_root / ".aurion" / "oracle" / "state.json"


def load_oracle_state(work_root: Path) -> Dict[str, Any]:
    path = _state_path(work_root)
    if not path.exists():
        return {"by_request": {}, "by_diff": {}, "by_diff_bundle": {}, "by_diff_bundle_first": {}}
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        return {"by_request": {}, "by_diff": {}, "by_diff_bundle": {}, "by_diff_bundle_first": {}}
    by_request = obj.get("by_request")
    by_diff = obj.get("by_diff")
    if not isinstance(by_request, dict):
        by_request = {}
    if not isinstance(by_diff, dict):
        by_diff = {}
    by_diff_bundle = obj.get("by_diff_bundle")
    if not isinstance(by_diff_bundle, dict):
        by_diff_bundle = {}
    by_diff_bundle_first = obj.get("by_diff_bundle_first")
    if not isinstance(by_diff_bundle_first, dict):
        by_diff_bundle_first = {}

    return {
        "by_request": dict(by_request),
        "by_diff": dict(by_diff),
        "by_diff_bundle": dict(by_diff_bundle),
        "by_diff_bundle_first": dict(by_diff_bundle_first),
    }


def save_oracle_state(work_root: Path, state: Dict[str, Any]) -> None:
    path = _state_path(work_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")


def decide_oracle_send(
    *,
    state: Dict[str, Any],
    request_id: str,
    diff_hash: Optional[str],
    max_attempts: int,
) -> OracleLoopDecision:
    by_request = state.get("by_request", {})
    by_diff = state.get("by_diff", {})
    req_attempts = int(by_request.get(request_id, 0)) if isinstance(by_request, dict) else 0
    diff_attempts = 0
    if diff_hash is not None and isinstance(by_diff, dict):
        diff_attempts = int(by_diff.get(diff_hash, 0))

    if req_attempts >= max_attempts:
        return OracleLoopDecision(False, "max_attempts_per_request_exceeded", req_attempts, diff_attempts, max_attempts)
    if diff_hash is not None and diff_attempts >= max_attempts:
        return OracleLoopDecision(False, "max_attempts_per_baseline_diff_exceeded", req_attempts, diff_attempts, max_attempts)
    return OracleLoopDecision(True, None, req_attempts, diff_attempts, max_attempts)


def record_oracle_send(
    *,
    state: Dict[str, Any],
    request_id: str,
    diff_hash: Optional[str],
) -> Dict[str, Any]:
    by_request = state.get("by_request")
    if not isinstance(by_request, dict):
        by_request = {}
    by_diff = state.get("by_diff")
    if not isinstance(by_diff, dict):
        by_diff = {}

    by_request[request_id] = int(by_request.get(request_id, 0)) + 1
    if diff_hash is not None:
        by_diff[diff_hash] = int(by_diff.get(diff_hash, 0)) + 1

    # Preserve other state keys if present.
    out: Dict[str, Any] = {"by_request": by_request, "by_diff": by_diff}
    for k in ("by_diff_bundle", "by_diff_bundle_first"):
        if k in state:
            out[k] = state[k]
    return out


def hash_patch_bundle(bundle: Any) -> str:
    """Deterministic hash of an oracle patch_bundle (writes/deletes).

    NOTE: This is ORACLE-space hashing (ops), not truth hashing.
    It must still be stable.
    """
    if not isinstance(bundle, dict):
        raise ValueError("patch_bundle must be an object")
    return _sha256_hex(_canonical_json_bytes(bundle))


@dataclass(frozen=True)
class OraclePatchDecision:
    allowed: bool
    reason: Optional[str]
    diff_hash: Optional[str]
    bundle_hash: str
    seen_count_for_diff: int
    max_same_bundle: int


def decide_oracle_accept_patch(
    *,
    state: Dict[str, Any],
    diff_hash: Optional[str],
    bundle_hash: str,
    max_same_bundle: int,
) -> OraclePatchDecision:
    """Block repeated identical oracle patches for the same baseline_diff.

    This prevents infinite loops where the oracle keeps returning the same patch_bundle.
    """
    seen = 0
    if diff_hash is not None:
        by_diff_bundle = state.get("by_diff_bundle")
        if isinstance(by_diff_bundle, dict):
            per = by_diff_bundle.get(diff_hash)
            if isinstance(per, dict):
                seen = int(per.get(bundle_hash, 0))
    if seen >= max_same_bundle:
        return OraclePatchDecision(
            False,
            "stuck_oracle_same_patch_repeated",
            diff_hash,
            bundle_hash,
            seen,
            max_same_bundle,
        )
    return OraclePatchDecision(True, None, diff_hash, bundle_hash, seen, max_same_bundle)


def record_oracle_patch_response(
    *,
    state: Dict[str, Any],
    request_id: str,
    diff_hash: Optional[str],
    bundle_hash: str,
) -> Dict[str, Any]:
    """Record that the oracle responded with a given patch bundle hash."""
    by_request = state.get("by_request")
    if not isinstance(by_request, dict):
        by_request = {}
    by_diff = state.get("by_diff")
    if not isinstance(by_diff, dict):
        by_diff = {}
    by_diff_bundle = state.get("by_diff_bundle")
    if not isinstance(by_diff_bundle, dict):
        by_diff_bundle = {}
    by_diff_bundle_first = state.get("by_diff_bundle_first")
    if not isinstance(by_diff_bundle_first, dict):
        by_diff_bundle_first = {}

    # Ensure request/diff counters persist.
    # (Send counters are recorded by record_oracle_send; keep them here too.)
    if request_id not in by_request:
        by_request[request_id] = int(by_request.get(request_id, 0))
    if diff_hash is not None and diff_hash not in by_diff:
        by_diff[diff_hash] = int(by_diff.get(diff_hash, 0))

    if diff_hash is not None:
        per = by_diff_bundle.get(diff_hash)
        if not isinstance(per, dict):
            per = {}
        per[bundle_hash] = int(per.get(bundle_hash, 0)) + 1
        by_diff_bundle[diff_hash] = per

        first = by_diff_bundle_first.get(diff_hash)
        if not isinstance(first, dict):
            first = {}
        # First-seen request id for this exact patch.
        if bundle_hash not in first:
            first[bundle_hash] = request_id
        by_diff_bundle_first[diff_hash] = first

    return {
        "by_request": by_request,
        "by_diff": by_diff,
        "by_diff_bundle": by_diff_bundle,
        "by_diff_bundle_first": by_diff_bundle_first,
    }


def validate_patch_bundle_policy(*, patch_bundle: Any, scopes: Any, forbidden: Any) -> Tuple[bool, Tuple[str, ...]]:
    '''Validate an oracle patch_bundle against scope/forbidden policy.

    This is an OPS-scope validator: deterministic and side-effect free.
    It validates:
      - patch_bundle schema minimally (writes/deletes arrays)
      - each path is relative (no .., no absolute)
      - each path matches at least one scope prefix
      - no path matches forbidden prefixes

    Returns (ok, errors).
    '''

    if not isinstance(patch_bundle, dict):
        return False, ("patch_bundle_not_object",)

    if not isinstance(scopes, list) or not scopes or not all(isinstance(x, str) and x.strip() for x in scopes):
        return False, ("missing_or_invalid_contract_scope",)

    forb_list = []
    if forbidden is None:
        forb_list = []
    elif isinstance(forbidden, list) and all(isinstance(x, str) for x in forbidden):
        forb_list = list(forbidden)
    else:
        return False, ("invalid_contract_forbidden",)

    def _norm_prefix(p: str) -> str:
        s = p.replace('\\', '/').strip().lstrip('/')
        if not s:
            raise ValueError('empty_prefix')
        if not s.endswith('/'):
            s += '/'
        return s

    scope_norm = [_norm_prefix(x) for x in scopes]
    forb_norm = [_norm_prefix(x) for x in forb_list if x.strip()]

    def _norm_path(p: str) -> str:
        s = p.replace('\\', '/').strip()
        if not s:
            raise ValueError('empty_path')
        if s.startswith('/') or s.startswith('~'):
            raise ValueError('absolute_path')
        parts = [x for x in s.split('/') if x not in ('', '.')]
        if any(x == '..' for x in parts):
            raise ValueError('dotdot')
        return '/'.join(parts)

    def _in_scope(path_posix: str) -> bool:
        return any(path_posix.startswith(pref) for pref in scope_norm)

    def _is_forbidden(path_posix: str) -> bool:
        return any(path_posix.startswith(pref) for pref in forb_norm)

    errors = []
    writes = patch_bundle.get('writes', [])
    deletes = patch_bundle.get('deletes', [])
    if not isinstance(writes, list) or not all(isinstance(x, dict) for x in writes):
        errors.append('bundle_writes_invalid')
        writes = []
    if not isinstance(deletes, list) or not all(isinstance(x, dict) for x in deletes):
        errors.append('bundle_deletes_invalid')
        deletes = []

    # Validate paths in deterministic order (writes then deletes, by index).
    for i, w in enumerate(writes):
        rp = w.get('path')
        if not isinstance(rp, str):
            errors.append(f'writes[{i}].path_missing')
            continue
        try:
            np = _norm_path(rp)
        except ValueError as e:
            errors.append(f'writes[{i}].path_{e.args[0]}')
            continue
        if not _in_scope(np):
            errors.append(f'writes[{i}].outside_scope:{np}')
            continue
        if _is_forbidden(np):
            errors.append(f'writes[{i}].forbidden:{np}')

    for i, d in enumerate(deletes):
        rp = d.get('path')
        if not isinstance(rp, str):
            errors.append(f'deletes[{i}].path_missing')
            continue
        try:
            np = _norm_path(rp)
        except ValueError as e:
            errors.append(f'deletes[{i}].path_{e.args[0]}')
            continue
        if not _in_scope(np):
            errors.append(f'deletes[{i}].outside_scope:{np}')
            continue
        if _is_forbidden(np):
            errors.append(f'deletes[{i}].forbidden:{np}')

    if errors:
        # deterministic unique ordering
        uniq = sorted(set(errors))
        return False, tuple(uniq)
    return True, ()
