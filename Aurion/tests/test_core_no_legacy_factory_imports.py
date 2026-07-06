from __future__ import annotations

from pathlib import Path


def test_core_no_legacy_factory_src_imports() -> None:
    """Protected runtime code must not import legacy_factory_src."""
    root = Path(__file__).resolve().parents[1]
    protected_roots = [
        root / "aurion_core",
        root / "game",
        root / "studio",
    ]
    hits: list[str] = []
    for r in protected_roots:
        if not r.exists():
            continue
        for p in sorted(r.rglob("*.py"), key=lambda _p: _p.as_posix()):
            rel = p.relative_to(root).as_posix()
            txt = p.read_text(encoding="utf-8", errors="strict")
            # Strict: import references only (string mentions in docs/tools do not count).
            if "import legacy_factory_src" in txt or "from legacy_factory_src" in txt:
                hits.append(rel)
    assert not hits, "legacy_factory_src referenced from protected scopes: " + ", ".join(hits)