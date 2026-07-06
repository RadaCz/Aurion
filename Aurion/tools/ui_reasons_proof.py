"""UI reasons proof.

Goal: ensure no player-facing reject code exists without a human-readable explanation.

This is an offline deterministic proof:
  - It scans the game tick runner for reject reason codes (string literals)
  - It validates that every used code exists in game/content/ui/reasons_v1.json
  - It rejects empty text or text identical to the raw code

Fail-closed: if parsing fails, the report is ok=false with explicit violations.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any, Final, Optional

from aurion_core.canonical_json import canonical_dumps
import json


SCHEMA: Final[str] = "ui_reasons_proof_v1"


_GEAR_LAW_PATTERNS: Final[list[re.Pattern[str]]] = [
    re.compile(r"GearLawError\(\"([^\"]+)\"\)"),
    re.compile(r"GearLawViolation\(\"([^\"]+)\"\)"),
]


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _tick_runner_path(repo_root: Path) -> Path:
    return repo_root / "game" / "mvp" / "tick_runner.py"


def _load_reasons(repo_root: Path) -> dict[str, str]:
    p = repo_root / "game" / "content" / "ui" / "reasons_v1.json"
    doc = json.loads(p.read_text(encoding="utf-8"))
    if str(doc.get("schema") or "") not in ("ui_reasons_v1", "ui_reasons_v1.json"):
        # Be tolerant: older files might omit schema key. If it's missing, accept.
        pass
    items = doc.get("items")
    if isinstance(items, dict):
        # Some variants store directly as dict.
        return {str(k): str(v) for k, v in items.items()}
    if isinstance(doc.get("reasons"), dict):
        return {str(k): str(v) for k, v in (doc.get("reasons") or {}).items()}
    if isinstance(doc, dict):
        # If the file is just a mapping.
        if all(isinstance(k, str) for k in doc.keys()) and "schema" not in doc:
            return {str(k): str(v) for k, v in doc.items()}
    raise ValueError("REASONS_V1_FORMAT_UNKNOWN")


def _extract_reason_codes(tick_runner_src: str) -> list[str]:
    """Extract player-facing reject reason codes.

    This proof is intentionally static (no imports from game runtime).

    We collect codes from:
      - Any literal payload field "reason": "CODE" (including inside events / API responses).
      - reject_command(..., reason="CODE" ...) and reject_command(..., reject_reason="CODE" ...).
      - _require(..., "CODE", ...) calls (these propagate to player-facing rejects in practice).
      - Explicit gear-law error constructors (string literals).

    Note: this is a "fail-closed" tool by design — if new codes are introduced in code
    but not added to game/content/ui/reasons_v1.json, the proof fails.
    """
    def _looks_like_reason_code(code: str) -> bool:
        # Public reason codes are either ALLCAPS (e.g. WORLD_FROZEN) or snake_case
        # (e.g. missing_client_tx_id). Exclude plain words like "farm" that may
        # appear as reasons in other internal contexts.
        if not code:
            return False
        return ("_" in code) or (code.upper() == code)

    found: set[str] = set()

    # 1) reject_command(... reason="CODE" ...) / reject_command(... reject_reason="CODE" ...)
    # Capture inside the call only.
    for m in re.finditer(r"reject_command\([^\)]*\)", tick_runner_src, flags=re.DOTALL):
        call = m.group(0)
        for pat in (
            re.compile(r"\breason\s*=\s*\"([^\"]+)\""),
            re.compile(r"\breject_reason\s*=\s*\"([^\"]+)\""),
        ):
            for mm in pat.finditer(call):
                code = str(mm.group(1) or "").strip()
                if _looks_like_reason_code(code):
                    found.add(code)

    # 2) Any literal dict field: {"reason": "CODE"} or {'reason': 'CODE'}.
    for m in re.finditer(r"[\"']reason[\"']\s*:\s*([\"'])([A-Za-z0-9_\-]+)\1", tick_runner_src):
        code = str(m.group(2) or "").strip()
        if _looks_like_reason_code(code):
            found.add(code)

    # 3) _require(..., "CODE", ...) second positional arg as a string literal.
    for m in re.finditer(r"\b_require\s*\(\s*[^,]+,\s*([\"'])([A-Za-z0-9_\-]+)\1", tick_runner_src):
        code = str(m.group(2) or "").strip()
        if _looks_like_reason_code(code):
            found.add(code)

    # 4) Gear law explicit errors.
    for pat in _GEAR_LAW_PATTERNS:
        for m in pat.finditer(tick_runner_src):
            code = str(m.group(1) or "").strip()
            if _looks_like_reason_code(code):
                found.add(code)

    return sorted(found)


def export_ui_reasons_proof(*, repo_root: Optional[Path] = None, work_root: Path) -> Path:
    repo_root = Path(repo_root) if repo_root is not None else _repo_root()
    work_root = Path(work_root)

    violations: list[dict[str, Any]] = []

    tick_p = _tick_runner_path(repo_root)
    if not tick_p.exists():
        violations.append({"code": "missing_tick_runner", "path": str(tick_p)})
        used_codes: list[str] = []
        reasons: dict[str, str] = {}
    else:
        src = tick_p.read_text(encoding="utf-8")
        used_codes = _extract_reason_codes(src)
        try:
            reasons = _load_reasons(repo_root)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            reasons = {}
            violations.append({"code": "reasons_v1_load_failed", "detail": str(e)})

    missing: list[str] = []
    suspicious: list[dict[str, str]] = []

    for code in used_codes:
        txt = reasons.get(code)
        if txt is None:
            missing.append(code)
            continue
        t = str(txt).strip()
        if not t:
            suspicious.append({"code": code, "issue": "empty_text"})
        if t == code:
            suspicious.append({"code": code, "issue": "text_equals_code"})

    if missing:
        violations.append({"code": "missing_reason_codes", "missing": sorted(missing)})
    if suspicious:
        violations.append({"code": "suspicious_reason_texts", "items": suspicious})

    out_doc: dict[str, Any] = {
        "schema": SCHEMA,
        "ok": len(violations) == 0,
        "used_codes_total": len(used_codes),
        "used_codes": used_codes,
        "missing_codes_total": len(missing),
        "missing_codes": sorted(missing),
        "violations": violations,
    }

    out_path = work_root / "reports" / "ui_reasons_proof.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(canonical_dumps(out_doc) + "\n", encoding="utf-8")
    return out_path


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args(argv)
    export_ui_reasons_proof(work_root=Path(args.work_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
