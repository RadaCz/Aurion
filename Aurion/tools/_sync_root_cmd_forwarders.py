"""One-shot: create root forwarders for cmd_legacy launchers referenced by tests."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = '@echo off\ncall "%~dp0cmd_legacy\\{name}" %*\nexit /b %ERRORLEVEL%\n'

names: set[str] = set()
for p in sorted((ROOT / "tests").rglob("*.py")):
    t = p.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r'["\']([A-Z][A-Z0-9_]+\.cmd)["\']', t):
        names.add(m.group(1))

created = 0
for name in sorted(names):
    legacy = ROOT / "cmd_legacy" / name
    root = ROOT / name
    if not legacy.is_file() or root.is_file():
        continue
    root.write_text(TEMPLATE.format(name=name), encoding="utf-8")
    created += 1
    print(f"created {name}")

count = len(list(sorted(ROOT.glob("*.cmd"))))
print(f"root .cmd count: {count}, created: {created}")
