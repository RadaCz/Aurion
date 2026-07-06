from __future__ import annotations

import ast
from pathlib import Path


OPS_SCOPE = [
    "aurion",
    "clients",
    "tools",
]


def _call_has_kw(call: ast.Call, kw: str) -> bool:
    for k in call.keywords:
        if k.arg == kw:
            return True
    return False


def _kw_is_true(call: ast.Call, kw: str) -> bool:
    for k in call.keywords:
        if k.arg == kw:
            return isinstance(k.value, ast.Constant) and k.value.value is True
    return False


def test_ops_json_dumps_and_dump_are_canonical_parametrized() -> None:
    """OPS outputs must never drift into becoming implicit truth inputs.

    Guardrail: any json.dumps/json.dump in ops scope must specify:
      - sort_keys=True
      - ensure_ascii=False

    If you need byte-truth, prefer aurion_core.canonical_json.canonical_dumps.
    """
    repo = Path(__file__).resolve().parents[1]
    offenders: list[str] = []

    for top in OPS_SCOPE:
        base = repo / top
        if not base.exists():
            continue
        for py in base.rglob("*.py"):
            if "__pycache__" in py.parts:
                continue
            src = py.read_text(encoding="utf-8")
            try:
                t = ast.parse(src)
            except SyntaxError:
                continue
            for node in ast.walk(t):
                if not isinstance(node, ast.Call):
                    continue
                fn = node.func
                if not isinstance(fn, ast.Attribute):
                    continue
                if not isinstance(fn.value, ast.Name):
                    continue
                if fn.value.id != "json":
                    continue
                if fn.attr not in ("dumps", "dump"):
                    continue

                # Must explicitly pin params.
                if not _kw_is_true(node, "sort_keys"):
                    offenders.append(f"{py}:{getattr(node, 'lineno', 0)} missing sort_keys=True")
                if not _call_has_kw(node, "ensure_ascii"):
                    offenders.append(f"{py}:{getattr(node, 'lineno', 0)} missing ensure_ascii=False")
                else:
                    # ensure_ascii must be False
                    for k in node.keywords:
                        if k.arg == "ensure_ascii":
                            if not (isinstance(k.value, ast.Constant) and k.value.value is False):
                                offenders.append(f"{py}:{getattr(node, 'lineno', 0)} ensure_ascii must be False")

    assert offenders == [], "Non-canonical JSON output in ops scope:\n" + "\n".join(offenders)
