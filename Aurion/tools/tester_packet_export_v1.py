"""Aurion tester packet export v1.

Creates a deterministic ZIP for one closed-alpha tester. The packet is not a
truth-state artifact and it does not run the game. It only packages the current
human testing instructions and a valid alpha_feedback_v1 template so the first
external reports are structured enough to debug.

Determinism rules:
  - caller supplies tester_id and tick;
  - ZIP entries are sorted with fixed metadata;
  - JSON is canonical;
  - no wall-clock timestamps, randomness, network, or hidden state writes.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from aurion_core.canonical_json import canonical_dumps

ROOT = Path(__file__).resolve().parents[1]
_SCHEMA = "tester_packet_export_v1"
_FEEDBACK_SCHEMA = "alpha_feedback_v1"
_TESTER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
_FIXED_ZIP_DT = (1980, 1, 1, 0, 0, 0)

_SOURCE_DOCS: tuple[tuple[Path, str], ...] = (
    (ROOT / "FRIEND_TESTER_GUIDE.md", "docs/FRIEND_TESTER_GUIDE.md"),
    (ROOT / "docs" / "10_MIN_PLAYTEST.md", "docs/10_MIN_PLAYTEST.md"),
    (ROOT / "PRODUCT_LOCK.md", "docs/PRODUCT_LOCK.md"),
    (ROOT / "reports" / "alpha_feedback" / "README.md", "feedback/README.md"),
)


@dataclass(frozen=True)
class TesterPacketResult:
    ok: bool
    packet_path: Optional[str]
    error: Optional[str]
    digest: Optional[str]
    files: tuple[str, ...]


def _safe_tester_id(tester_id: str) -> Optional[str]:
    tid = tester_id.strip()
    if not _TESTER_ID_RE.fullmatch(tid):
        return None
    return tid


def build_feedback_template(tester_id: str) -> dict[str, object]:
    """Return a validator-compatible alpha_feedback_v1 template."""
    return {
        "schema": _FEEDBACK_SCHEMA,
        "tester": tester_id,
        "area": "game",
        "severity": "P2",
        "title": "Replace with one short problem summary",
        "steps": [
            "Open http://127.0.0.1:8080/play.html",
            "Start (guest) and play through the first-run setup",
            "Perform the action that exposed the problem",
        ],
        "expected": "Replace with what you expected the game to show or do",
        "actual": "Replace with what actually happened on screen",
        "evidence": "optional: screenshot path, report id, or support bundle filename",
    }


def _packet_readme(*, tester_id: str, tick: int) -> str:
    return "\n".join(
        [
            "# Aurion Closed Alpha Tester Packet",
            "",
            f"Tester: `{tester_id}`",
            f"Tick label: `{tick}`",
            "",
            "## What to do",
            "",
            "1. Read `docs/FRIEND_TESTER_GUIDE.md`.",
            "2. Follow `docs/10_MIN_PLAYTEST.md` for the first game pass.",
            "3. When something is confusing, copy `feedback/feedback_template.json` and fill it in.",
            "4. Attach a support bundle if the operator asks for forensic material.",
            "",
            "## Feedback rule",
            "",
            "Do not report only `it does not work`. Include area, severity, steps, expected result, and actual result.",
            "",
            "## Scope lock",
            "",
            "This packet is for game-only closed alpha testing. Token, NFT, DAO treasury, and real-money economy are out of scope.",
            "",
        ]
    )


def _stable_zip_write(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    zi = zipfile.ZipInfo(arcname)
    zi.date_time = _FIXED_ZIP_DT
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    zf.writestr(zi, data)


def _collect_entries(*, tester_id: str, tick: int) -> dict[str, bytes]:
    entries: dict[str, bytes] = {
        "README.md": _packet_readme(tester_id=tester_id, tick=tick).encode("utf-8"),
        "feedback/feedback_template.json": (canonical_dumps(build_feedback_template(tester_id)) + "\n").encode("utf-8"),
    }
    for src, arcname in _SOURCE_DOCS:
        if src.exists() and src.is_file():
            entries[arcname] = src.read_bytes()
    manifest_preview = {
        "schema": _SCHEMA,
        "tester_id": tester_id,
        "tick": tick,
        "files": sorted(entries),
    }
    entries["tester_packet_manifest.json"] = (canonical_dumps(manifest_preview) + "\n").encode("utf-8")
    return entries


def _digest_entries(entries: dict[str, bytes]) -> str:
    h = hashlib.sha256()
    for name in sorted(entries):
        h.update(name.encode("utf-8"))
        h.update(b"\0")
        h.update(entries[name])
        h.update(b"\0")
    return h.hexdigest()[:16]


def export_tester_packet(*, out_dir: Path, tester_id: str, tick: int) -> TesterPacketResult:
    tid = _safe_tester_id(tester_id)
    if tid is None:
        return TesterPacketResult(False, None, "invalid_tester_id", None, ())
    if tick < 0:
        return TesterPacketResult(False, None, "tick_must_be_non_negative", None, ())

    try:
        out_dir = out_dir.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    except (OSError, RuntimeError, ValueError):
        return TesterPacketResult(False, None, "cannot_create_out_dir", None, ())

    entries = _collect_entries(tester_id=tid, tick=tick)
    digest = _digest_entries(entries)
    packet_path = out_dir / f"aurion_tester_packet_{tid}_tick_{tick}_d{digest}.zip"

    try:
        with zipfile.ZipFile(packet_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name in sorted(entries):
                _stable_zip_write(zf, name, entries[name])
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile):
        return TesterPacketResult(False, None, "zip_write_failed", None, tuple(sorted(entries)))

    return TesterPacketResult(True, str(packet_path), None, digest, tuple(sorted(entries)))


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Export deterministic Aurion closed-alpha tester packet")
    p.add_argument("--out-dir", default=str(ROOT / "out"), help="Output directory for packet ZIP")
    p.add_argument("--tester-id", default="friend_001", help="Stable tester id: letters, numbers, dash, underscore")
    p.add_argument("--tick", default="0", help="Non-negative tick label for deterministic naming")
    return p.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    ns = _parse_args(argv)
    try:
        tick = int(str(ns.tick))
    except ValueError:
        tick = -1
    res = export_tester_packet(out_dir=Path(str(ns.out_dir)), tester_id=str(ns.tester_id), tick=tick)
    payload = {
        "schema": "tester_packet_export_result_v1",
        "ok": res.ok,
        "packet_path": res.packet_path,
        "error": res.error,
        "digest": res.digest,
        "files": list(res.files),
    }
    print(canonical_dumps(payload))
    return 0 if res.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
