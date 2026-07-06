from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union


def _normalize_rel_path(p: str) -> str:
    return p.replace("\\", "/").lstrip("./")


def _canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _sha256_hex_bytes(data: bytes) -> str:
    h = hashlib.sha256()
    h.update(data)
    return h.hexdigest()


def _sha256_hex_obj(obj: Any) -> str:
    return _sha256_hex_bytes(_canonical_json_bytes(obj))


def _path_within_policy(rel_posix: str, scopes: Optional[Sequence[str]], forbidden: Optional[Sequence[str]]) -> bool:
    rp = _normalize_rel_path(rel_posix)
    if forbidden is not None:
        for f in forbidden:
            ff = _normalize_rel_path(str(f))
            if ff and rp.startswith(ff):
                return False
    if scopes is None:
        return True
    for s in scopes:
        ss = _normalize_rel_path(str(s))
        if ss and rp.startswith(ss):
            return True
    return False


@dataclass(frozen=True)
class ContextSnippet:
    path: str
    start_line: int
    end_line: int
    text: str
    sha256: str


def _read_lines_utf8(abs_path: Path) -> List[str]:
    return abs_path.read_text(encoding="utf-8").splitlines()


def _render_window(lines: List[str], start: int, end: int) -> str:
    """Render lines from start to end (1-indexed, inclusive).
    
    Args:
        lines: List of lines (0-indexed)
        start: Start line number (1-indexed)
        end: End line number (1-indexed, inclusive)
    
    Returns:
        Formatted string with line numbers
    """
    out: List[str] = []
    # Clamp to valid range
    start = max(1, start)
    end = min(end, len(lines))
    if start > end or len(lines) == 0:
        return ""
    for i in range(start, end + 1):
        # i is 1-indexed, so lines[i-1] is the actual line
        if i - 1 < len(lines):
            out.append(f"{i}: {lines[i-1]}")
    return "\n".join(out)


def build_context_reply(
    *,
    repo_root: Path,
    context_request: Dict[str, Any],
    scopes: Optional[Sequence[str]],
    forbidden: Optional[Sequence[str]],
    max_total_chars: int = 8000,
) -> Dict[str, Any]:
    """Build a deterministic, scope-safe context reply.

    Input schema (context_request):
      {
        "files": [
          {"path": "...", "lines": "full"} OR {"path": "...", "lines": "<start>:<end>"}
        ],
        "reason": "..."
      }

    Output:
      {
        "reason": "...",
        "snippets": [{path,start_line,end_line,text,sha256}],
        "snippets_hash": "..."
      }
    """

    if not isinstance(context_request, dict):
        raise ValueError("context_request must be object")
    files = context_request.get("files")
    reason = context_request.get("reason")
    if not isinstance(files, list):
        raise ValueError("context_request.files must be array")
    if not isinstance(reason, str):
        raise ValueError("context_request.reason must be string")

    root = repo_root.resolve()
    total = 0
    snippets: List[Dict[str, Any]] = []

    # Deterministic: normalize + validate + sort by path.
    reqs: List[Tuple[str, Union[str, Tuple[int, int]]]] = []
    for item in files:
        if not isinstance(item, dict):
            continue
        p = item.get("path")
        ln = item.get("lines")
        if not isinstance(p, str):
            continue
        rel = _normalize_rel_path(p)
        if not rel or rel.startswith(".."):
            continue
        if not _path_within_policy(rel, scopes, forbidden):
            continue
        if isinstance(ln, str) and ln == "full":
            reqs.append((rel, "full"))
        elif isinstance(ln, str) and ":" in ln:
            # Format: "<start>:<end>" (1-indexed, inclusive)
            parts = ln.split(":", 1)
            try:
                start, end = int(parts[0]), int(parts[1])
            except ValueError:
                continue
            if start <= 0 or end <= 0:
                continue
            if end < start:
                start, end = end, start
            reqs.append((rel, (start, end)))

    reqs = sorted(reqs, key=lambda t: t[0])

    for rel, ln in reqs:
        abs_path = (root / rel).resolve()
        try:
            abs_path.relative_to(root)
        except ValueError:
            continue
        if not abs_path.exists() or not abs_path.is_file():
            continue
        try:
            lines = _read_lines_utf8(abs_path)
        except OSError:
            continue
        if ln == "full":
            start_line = 1
            end_line = len(lines)
        else:
            start_line, end_line = ln
            # Clamp to valid range (1-indexed)
            if len(lines) == 0:
                continue  # Skip empty files
            end_line = min(end_line, len(lines))
            start_line = max(1, min(start_line, len(lines)))
            if end_line < start_line:
                end_line = start_line
        text = _render_window(lines, start_line, end_line)
        if not text:
            continue  # Skip if no text rendered (empty file or invalid range)
        if total + len(text) > max_total_chars:
            break
        total += len(text)
        sha = _sha256_hex_bytes(text.encode("utf-8"))
        snippets.append(
            {
                "path": rel,
                "start_line": int(start_line),
                "end_line": int(end_line),
                "text": text,
                "sha256": sha,
            }
        )

    out: Dict[str, Any] = {
        "reason": reason,
        "snippets": snippets,
    }
    out["snippets_hash"] = _sha256_hex_obj(snippets)
    return out
