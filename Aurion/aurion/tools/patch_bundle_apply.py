"""aurion.tools.patch_bundle_apply

Deterministic patch application for Aurion Autopilot.

This module intentionally does NOT implement a full diff/unified patch engine.
Instead it applies a simple *patch bundle* JSON structure that can be generated
by external tools (Cursor, humans) and executed deterministically by Aurion.

PatchBundle schema (JSON object)
--------------------------------

A PatchBundle is a JSON object with optional keys:

- writes: list of objects, each with:
    - path: str (relative, no ..)
    - content: str
    - encoding: str (default: "utf-8")

- deletes: list of objects, each with:
    - path: str (relative, no ..)

Rules:
- All paths are relative to repo_root.
- Paths must match at least one scope prefix and must not match any forbidden prefix.
- Order is deterministic: normalized paths are sorted.
- Writes are atomic at the file level: write to a deterministic temp sibling and replace.
- No timestamps/uuids/random are used.

This is ops/glue code; any JSON output must pin ensure_ascii=False and sort_keys=True.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _hash_bundle(bundle: Dict[str, Any]) -> str:
    """Deterministic hash of a PatchBundle.

    The hash covers only declared intent: the raw 'writes' and 'deletes' lists.
    No timestamps/uuids/random are used.
    """
    writes_raw = bundle.get("writes", [])
    deletes_raw = bundle.get("deletes", [])
    payload: Dict[str, Any] = {"writes": writes_raw, "deletes": deletes_raw}
    s = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    import hashlib

    h = hashlib.sha256()
    h.update(s.encode("utf-8"))
    return h.hexdigest()


@dataclass(frozen=True)
class PatchApplyResult:
    writes_applied: int
    deletes_applied: int
    touched_files: Tuple[str, ...]  # normalized posix paths, sorted
    bundle_hash: str



@dataclass(frozen=True)
class PatchBackup:
    """In-memory rollback snapshot for a PatchBundle application.

@dataclass(frozen=True)
class PatchRollbackResult:
    restored_files: int
    deleted_files: int
    touched_files: Tuple[str, ...]  # normalized posix paths, sorted
    backup_hash: str


    original_bytes is None when the path did not exist before applying the bundle.
    """
    originals: Tuple[Tuple[str, Optional[bytes]], ...]  # (rel_path, original_bytes_or_None), sorted
    bundle_hash: str


@dataclass(frozen=True)
class PatchRollbackResult:
    """Deterministic stats returned by rollback_patch_backup."""

    restored_files: int
    deleted_files: int
    touched_files: Tuple[str, ...]  # normalized posix paths, sorted
    backup_hash: str


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".aurion_tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def capture_patch_backup(repo_root: Path, bundle: Any, scopes: Sequence[str], forbidden: Sequence[str]) -> PatchBackup:
    """Capture deterministic rollback snapshot for a PatchBundle.

    This validates the bundle and path policy but does not modify the repo.
    """
    root_resolved = repo_root.resolve()
    if not root_resolved.exists():
        raise FileNotFoundError(f"repo_root does not exist: {repo_root}")
    if not isinstance(bundle, dict):
        raise ValueError("patch bundle must be a JSON object")

    bundle_hash = _hash_bundle(bundle)

    writes_raw = bundle.get("writes", [])
    deletes_raw = bundle.get("deletes", [])

    if not isinstance(writes_raw, list) or not all(isinstance(x, dict) for x in writes_raw):
        raise ValueError("bundle.writes must be list[object]")
    if not isinstance(deletes_raw, list) or not all(isinstance(x, dict) for x in deletes_raw):
        raise ValueError("bundle.deletes must be list[object]")

    touched: List[str] = []
    writes: List[str] = []
    deletes: List[str] = []

    for w in writes_raw:
        rp = _norm_rel_path(str(w.get("path", "")))
        _validate_path_policy(rp, scopes=scopes, forbidden=forbidden)
        writes.append(rp)

    for d in deletes_raw:
        rp = _norm_rel_path(str(d.get("path", "")))
        _validate_path_policy(rp, scopes=scopes, forbidden=forbidden)
        deletes.append(rp)

    writes.sort()
    deletes.sort()
    touched = sorted(set(writes + deletes))

    originals: List[Tuple[str, Optional[bytes]]] = []
    for rp in touched:
        abs_path = (root_resolved / rp).resolve()
        if root_resolved not in abs_path.parents and abs_path != root_resolved:
            raise ValueError("resolved path escapes repo_root")
        if abs_path.exists() and abs_path.is_file():
            originals.append((rp, abs_path.read_bytes()))
        else:
            originals.append((rp, None))

    return PatchBackup(originals=tuple(originals), bundle_hash=bundle_hash)


def rollback_patch_backup(repo_root: Path, backup: PatchBackup) -> PatchRollbackResult:
    """Rollback a previously applied PatchBundle using a captured PatchBackup.

    Returns deterministic rollback stats for audit purposes.
    """
    root_resolved = repo_root.resolve()

    def _content_sha256(b: Optional[bytes]) -> Optional[str]:
        if b is None:
            return None
        import hashlib

        h = hashlib.sha256()
        h.update(b)
        return h.hexdigest()

    # Deterministic hash of the backup snapshot (paths + content hashes).
    backup_manifest = [{"path": rp, "original_sha256": _content_sha256(orig)} for rp, orig in backup.originals]
    backup_hash = _sha256_hex(_canonical_bytes(backup_manifest))

    restored = 0
    deleted = 0
    touched_files = tuple(rp for rp, _ in backup.originals)

    for rp, original in backup.originals:
        abs_path = (root_resolved / rp).resolve()
        if root_resolved not in abs_path.parents and abs_path != root_resolved:
            raise ValueError("resolved rollback path escapes repo_root")

        if original is None:
            # Path did not exist originally.
            if abs_path.exists():
                if abs_path.is_file():
                    abs_path.unlink()
                    deleted += 1
                else:
                    # If it became a directory, delete it only if empty to avoid collateral damage.
                    try:
                        abs_path.rmdir()
                        deleted += 1
                    except OSError:
                        raise RuntimeError(f"rollback refused to delete non-empty directory: {rp}")
        else:
            _atomic_write_bytes(abs_path, original)
            restored += 1

    return PatchRollbackResult(
        restored_files=restored,
        deleted_files=deleted,
        touched_files=touched_files,
        backup_hash=backup_hash,
    )

def _norm_rel_path(p: str) -> str:
    s = p.replace("\\", "/").strip()
    if not s:
        raise ValueError("patch path must be non-empty")
    if s.startswith("/") or s.startswith("~"):
        raise ValueError("patch path must be relative (no leading / or ~)")
    parts = [x for x in s.split("/") if x not in ("", ".")]
    if any(x == ".." for x in parts):
        raise ValueError("patch path must not contain ..")
    return "/".join(parts)


def _norm_prefix(p: str) -> str:
    s = p.replace("\\", "/").strip()
    if not s:
        raise ValueError("scope/forbidden prefix must be non-empty")
    s = s.lstrip("/")
    if not s.endswith("/"):
        s = s + "/"
    return s


def _matches_prefix(path_posix: str, prefix: str) -> bool:
    return path_posix.startswith(prefix)


def _validate_path_policy(path_posix: str, scopes: Sequence[str], forbidden: Sequence[str]) -> None:
    scope_norm = [_norm_prefix(x) for x in scopes]
    forb_norm = [_norm_prefix(x) for x in forbidden]
    if not any(_matches_prefix(path_posix, s) for s in scope_norm):
        raise ValueError(f"path '{path_posix}' is outside scope")
    if any(_matches_prefix(path_posix, f) for f in forb_norm):
        raise ValueError(f"path '{path_posix}' is forbidden")


def _sha256_hex(data: bytes) -> str:
    import hashlib

    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _canonical_bytes(obj: Any) -> bytes:
    s = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return s.encode("utf-8")


def _atomic_write_text(path: Path, content: str, encoding: str) -> None:
    tmp = path.with_name(path.name + ".aurion_tmp")
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(content, encoding=encoding)
    tmp.replace(path)


def apply_patch_bundle(
    *,
    repo_root: Path,
    bundle: Dict[str, Any],
    scopes: Sequence[str],
    forbidden: Sequence[str],
) -> PatchApplyResult:
    if not isinstance(bundle, dict):
        raise ValueError("patch bundle must be a JSON object")

    writes_raw = bundle.get("writes", [])
    deletes_raw = bundle.get("deletes", [])

    if not isinstance(writes_raw, list) or not all(isinstance(x, dict) for x in writes_raw):
        raise ValueError("bundle.writes must be list[object]")
    if not isinstance(deletes_raw, list) or not all(isinstance(x, dict) for x in deletes_raw):
        raise ValueError("bundle.deletes must be list[object]")

    writes: List[Tuple[str, str, str]] = []
    deletes: List[str] = []

    for w in writes_raw:
        rp = _norm_rel_path(str(w.get("path", "")))
        _validate_path_policy(rp, scopes=scopes, forbidden=forbidden)
        content = w.get("content")
        if not isinstance(content, str):
            raise ValueError(f"writes[{rp}].content must be string")
        enc = w.get("encoding", "utf-8")
        if not isinstance(enc, str) or not enc:
            raise ValueError(f"writes[{rp}].encoding must be non-empty string")
        writes.append((rp, content, enc))

    for d in deletes_raw:
        rp = _norm_rel_path(str(d.get("path", "")))
        _validate_path_policy(rp, scopes=scopes, forbidden=forbidden)
        deletes.append(rp)

    writes.sort(key=lambda t: t[0])
    deletes.sort()

    touched = sorted({p for p, _, _ in writes} | set(deletes))
    bundle_hash = _sha256_hex(_canonical_bytes({"writes": writes_raw, "deletes": deletes_raw}))

    root_resolved = repo_root.resolve()

    deletes_applied = 0
    for rp in deletes:
        abs_path = (root_resolved / rp).resolve()
        if root_resolved not in abs_path.parents and abs_path != root_resolved:
            raise ValueError("resolved delete path escapes repo_root")
        if abs_path.exists():
            abs_path.unlink()
            deletes_applied += 1

    writes_applied = 0
    for rp, text, enc in writes:
        abs_path = (root_resolved / rp).resolve()
        if root_resolved not in abs_path.parents and abs_path != root_resolved:
            raise ValueError("resolved write path escapes repo_root")
        _atomic_write_text(abs_path, text, enc)
        writes_applied += 1

    return PatchApplyResult(
        writes_applied=writes_applied,
        deletes_applied=deletes_applied,
        touched_files=tuple(touched),
        bundle_hash=bundle_hash,
    )
