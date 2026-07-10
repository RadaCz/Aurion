"""Parallel-run port safety: no silent port theft, no bind-close-rebind.

Two mechanisms made full `pytest -n auto` runs flake a different pair of
infrastructure-heavy tests each sweep (2026-07-10 forensics):

1. Both HTTP server families set allow_reuse_address=True. On Windows that
   is SO_REUSEADDR, which lets a SECOND socket bind a port another server is
   actively listening on — silently. Two test servers with different
   workdirs then split the traffic (the studio operator-queue "packet
   snapshot mixed across concurrent run" failure was literally that).
   Windows needs SO_EXCLUSIVEADDRUSE; POSIX keeps SO_REUSEADDR for fast
   restarts.

2. A dozen tests/gates picked ports via bind(0)->close->reuse (_free_port),
   a TOCTOU window in which any other xdist worker can claim the port.
   Servers must bind port 0 themselves and report the real port.

This guard locks both decisions.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

ROOT = Path(__file__).resolve().parents[1]


def test_game_api_server_binds_exclusively_on_windows():
    src = (ROOT / "clients" / "game_api" / "service.py").read_text(encoding="utf-8")
    assert "SO_EXCLUSIVEADDRUSE" in src, \
        "game API server must prevent Windows port theft"
    assert re.search(r"allow_reuse_address\s*=\s*\(os\.name != \"nt\"\)", src), \
        "SO_REUSEADDR only on POSIX"


def test_studio_server_binds_exclusively_on_windows():
    src = (ROOT / "studio" / "http_api.py").read_text(encoding="utf-8")
    assert "SO_EXCLUSIVEADDRUSE" in src, \
        "studio server must prevent Windows port theft"
    assert "def create_server" in src, \
        "tests need a bind-port-0 entry point (serve() only blocks forever)"


def test_no_bind_close_rebind_port_picking_anywhere():
    offenders = []
    for base in ("tests", "tools"):
        for p in (ROOT / base).rglob("*.py"):
            if p.name == Path(__file__).name:
                continue
            try:
                src = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if re.search(r"def\s+_?free_port", src):
                offenders.append(str(p.relative_to(ROOT)))
    assert offenders == [], (
        "bind->close->rebind port picking is a TOCTOU race under xdist; "
        f"bind port 0 in the server instead: {offenders}"
    )


def test_no_unconditional_reuse_address_anywhere():
    # `allow_reuse_address = True` is SO_REUSEADDR on Windows = silent port
    # theft. Use tools.net_bind_v1 (REUSE_ADDRESS + bind_socket_exclusively)
    # or the equivalent os.name-gated pattern.
    offenders = []
    for base in ("tests", "tools", "studio", "clients", "game"):
        root = ROOT / base
        if not root.exists():
            continue
        for p in root.rglob("*.py"):
            if p.name == Path(__file__).name:
                continue
            try:
                src = p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if re.search(r"allow_reuse_address\s*=\s*True\b", src):
                offenders.append(str(p.relative_to(ROOT)))
    assert offenders == [], (
        f"unconditional SO_REUSEADDR allows Windows port theft: {offenders}"
    )
