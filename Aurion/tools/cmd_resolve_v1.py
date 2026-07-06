"""Resolve root .cmd text — follows one-hop cmd_legacy forwarders."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_root_cmd(name: str) -> str:
    path = ROOT / name
    text = path.read_text(encoding="utf-8")
    legacy = ROOT / "cmd_legacy" / name
    if legacy.is_file() and "cmd_legacy" in text.replace("/", "\\"):
        return legacy.read_text(encoding="utf-8")
    return text


def root_cmd_exists(name: str) -> bool:
    return (ROOT / name).is_file()
