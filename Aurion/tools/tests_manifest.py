from __future__ import annotations

import ast
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class TestFunctionInfo:
    file: str
    function: str
    docstring: str
    lineno: int
    end_lineno: int
    loc: int
    asserts: int
    raises: int
    snapshot_like: bool
    imports: List[str]
    category: str
    owner: str


SNAPSHOT_TOKENS: Tuple[str, ...] = (
    "golden",
    "baseline",
    "snapshot",
    "sha256",
    "hash",
    "digest",
    "proof",
    "contract",
)


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _count_asserts_and_raises(node: ast.AST) -> Tuple[int, int]:
    asserts = 0
    raises = 0
    for n in ast.walk(node):
        if isinstance(n, ast.Assert):
            asserts += 1
        elif isinstance(n, ast.Raise):
            raises += 1
        elif isinstance(n, ast.With):
            # pytest.raises
            for item in n.items:
                ctx = item.context_expr
                if isinstance(ctx, ast.Call):
                    fn = ctx.func
                    if isinstance(fn, ast.Attribute) and fn.attr == "raises":
                        raises += 1
                    elif isinstance(fn, ast.Name) and fn.id == "raises":
                        raises += 1
    return asserts, raises


def _collect_imports(mod: ast.Module) -> List[str]:
    imps: List[str] = []
    for n in mod.body:
        if isinstance(n, ast.Import):
            for a in n.names:
                imps.append(a.name)
        elif isinstance(n, ast.ImportFrom):
            base = n.module or ""
            imps.append(base)
    # Deterministic order
    return sorted({x for x in imps if x})


def _is_snapshot_like(text: str, file_name: str) -> bool:
    s = (text + "\n" + file_name).lower()
    return any(tok in s for tok in SNAPSHOT_TOKENS)


def _category_for(file_path: str, imports: Sequence[str], text: str) -> str:
    fp = file_path.lower()
    imp = "\n".join(imports).lower()
    blob = (fp + "\n" + imp + "\n" + text.lower())

    # Laws / constitution
    law_tokens = (
        "forbidden",
        "determin",
        "canonical",
        "lock",
        "freeze",
        "idempot",
        "seq",
        "outbox",
        "truth",
        "proof",
        "scoreboard",
        "ops",
        "contract",
        "schema",
    )
    econ_tokens = (
        "loot",
        "cap",
        "warehouse",
        "negative",
        "econom",
        "market",
        "ledger",
        "spell",
        "cooldown",
        "double",
        "replay",
        "report_id",
        "collision",
    )
    loop_tokens = (
        "travel",
        "map",
        "tile",
        "expedition",
        "dungeon",
        "village",
        "build",
        "quest",
        "battle",
        "raid",
    )

    if any(t in blob for t in law_tokens):
        return "laws"
    if any(t in blob for t in econ_tokens):
        return "economy"
    if any(t in blob for t in loop_tokens):
        return "loops"

    # If nothing matches, keep it in historical bucket for triage
    return "historical"


def extract_tests(repo_root: Path) -> List[TestFunctionInfo]:
    tests_dir = repo_root / "tests"
    out: List[TestFunctionInfo] = []

    for p in sorted(tests_dir.glob("test_*.py")):
        text = _read_text(p)
        mod = ast.parse(text)
        imports = _collect_imports(mod)

        snapshot_like = _is_snapshot_like(text=text, file_name=p.name)
        category = _category_for(str(p.relative_to(repo_root)), imports, text)

        def _emit(node: ast.FunctionDef, qualname: str) -> None:
            lineno = int(getattr(node, "lineno", 0) or 0)
            end_lineno = int(getattr(node, "end_lineno", lineno) or lineno)
            asserts, raises = _count_asserts_and_raises(node)
            out.append(
                TestFunctionInfo(
                    file=str(p.relative_to(repo_root)).replace("\\", "/"),
                    function=qualname,
                    docstring=ast.get_docstring(node) or "",
                    lineno=lineno,
                    end_lineno=end_lineno,
                    loc=max(0, end_lineno - lineno + 1),
                    asserts=asserts,
                    raises=raises,
                    snapshot_like=snapshot_like,
                    imports=imports,
                    category=category,
                    owner="unassigned",
                )
            )

        for n in mod.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                _emit(n, n.name)
            elif isinstance(n, ast.ClassDef) and n.name.startswith("Test"):
                # pytest-style class tests: collect `test_*` methods (qualified Class.method).
                for m in n.body:
                    if isinstance(m, ast.FunctionDef) and m.name.startswith("test_"):
                        _emit(m, f"{n.name}.{m.name}")

    return out


def _canonical_json(obj: Any) -> str:
    # Local canonical JSON: sorted keys, stable separators, UTF-8
    import json

    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n"


def build_manifest(repo_root: Path) -> Dict[str, Any]:
    tests = extract_tests(repo_root)

    by_file: Dict[str, Dict[str, Any]] = {}
    for t in tests:
        f = t.file
        entry = by_file.get(f)
        if entry is None:
            entry = {
                "file": f,
                "imports": t.imports,
                "tests": [],
            }
            by_file[f] = entry

        entry["tests"].append(
            {
                "function": t.function,
                "lineno": t.lineno,
                "end_lineno": t.end_lineno,
                "loc": t.loc,
                "asserts": t.asserts,
                "raises": t.raises,
                "snapshot_like": bool(t.snapshot_like),
                "category": t.category,
                "owner": t.owner,
                "docstring": t.docstring,
            }
        )

    # Deterministic ordering
    files = [by_file[k] for k in sorted(by_file.keys())]
    for f in files:
        f["tests"] = sorted(f["tests"], key=lambda x: (x["lineno"], x["function"]))

    # NOTE: Manifest must be stable across different checkout folder names
    # (Windows users often unpack zips into different directory names).
    # Therefore we do NOT include repo_root.name or any absolute paths.
    return {
        "version": "tests_manifest_v1",
        "files": files,
        "stats": {
            "files": len(files),
            "tests": len(tests),
        },
    }


def write_manifest(repo_root: Path, out_path: Path) -> None:
    manifest = build_manifest(repo_root)
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(_canonical_json(manifest))


def main(argv: Optional[Sequence[str]] = None) -> int:
    _ = argv
    repo_root = Path(__file__).resolve().parents[1]
    out_path = repo_root / "tests" / "TEST_MANIFEST.json"
    write_manifest(repo_root, out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
