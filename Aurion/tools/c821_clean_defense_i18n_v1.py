#!/usr/bin/env python
"""One-shot: rebuild en.js/cs.js as 05a82697 + defense.* only (no reports churn)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _rebuild(lang: str) -> None:
    parent = subprocess.check_output(
        ["git", "show", f"05a82697:aurion_web/i18n/{lang}.js"], cwd=ROOT,
    ).decode("utf-8")
    committed = subprocess.check_output(
        ["git", "show", f"2065811:aurion_web/i18n/{lang}.js"], cwd=ROOT,
    ).decode("utf-8")
    plines = parent.splitlines()
    clines = committed.splitlines()
    start = next(i for i, l in enumerate(clines) if '"defense.loading"' in l)
    end = next(i for i, l in enumerate(clines) if '"defense.travelLabel"' in l)
    block = [l.rstrip() for l in clines[start : end + 1]]
    ins = next(i for i, l in enumerate(plines) if '"vs.title"' in l)
    prefix = plines[:ins]
    while prefix and not prefix[-1].strip():
        prefix.pop()
    block = [l.rstrip() for l in clines[start : end + 1]]
    out = prefix + [""] + block + [""] + plines[ins:]
    path = ROOT / "aurion_web" / "i18n" / f"{lang}.js"
    path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    print(f"{lang}: +{len(block)} defense keys")


def main() -> int:
    _rebuild("en")
    _rebuild("cs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
