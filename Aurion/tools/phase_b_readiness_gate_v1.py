"""Phase B readiness gate — human playtest packet/tools ready (does NOT claim human pass)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

_SCHEMA = "phase_b_readiness_gate_v1"
_PASS = "PHASE_B_READINESS_READY"
_FAIL = "PHASE_B_READINESS_BLOCKED"


def _step(name: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "ok": bool(ok), "detail": detail}


def run_gate(*, report_dir: Path) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    packet = ROOT / "reports" / "playtests" / "HUMAN_PLAYTEST_5P_V666.md"
    steps.append(_step("playtest_packet_exists", packet.is_file(), str(packet)))
    text = packet.read_text(encoding="utf-8") if packet.is_file() else ""
    steps.append(_step("playtest_packet_no_fake_pass",
                       "does not claim human pass" in text.lower() or "not claim human pass" in text.lower()
                       or "does not claim human pass until" in text.lower()
                       or "not yet executed" in text.lower(),
                       "packet must not claim HUMAN_PLAYTEST_PASS without answers"))
    for tool in (
        "tools/manual_playtest_packet_v1.py",
        "tools/human_playtest_triage_v1.py",
        "tools/human_playtest_backlog_v1.py",
    ):
        p = ROOT / tool
        steps.append(_step(f"tool_{p.stem}", p.is_file(), str(p)))
    try:
        from tools.manual_playtest_packet_v1 import write_packet
        doc = write_packet(report_dir=report_dir / "packet_smoke")
        steps.append(_step("manual_packet_generates",
                           doc.get("verdict") == "MANUAL_PLAYTEST_PACKET_READY",
                           str(doc.get("verdict"))))
    except (ImportError, OSError, ValueError, TypeError, KeyError, RuntimeError) as e:
        steps.append(_step("manual_packet_generates", False, str(e)))
    ok = all(s["ok"] for s in steps)
    out = {
        "schema": _SCHEMA,
        "ok": ok,
        "verdict": _PASS if ok else _FAIL,
        "steps": steps,
        "note": "Phase B tools ready; human playtest still requires real testers.",
    }
    rd = guard_repo_write(report_dir.resolve())
    rd.mkdir(parents=True, exist_ok=True)
    (rd / "phase_b_readiness_gate_v1.json").write_text(canonical_dumps(out) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "phase_b_readiness"))
    args = ap.parse_args(argv)
    doc = run_gate(report_dir=Path(args.report_dir))
    print(canonical_dumps({"schema": f"{_SCHEMA}_result", "ok": doc["ok"], "verdict": doc["verdict"]}))
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
