"""Aurion Single-Domain Routing Contract v1 (Online Baseline).

Online, a human sees ONE domain, not three ports. This audits the reverse-proxy
config so the single-domain structure is real:

  / -> Portal (static)   /game -> Game   /api -> Game   /studio -> Studio
  /reports -> proofs     /status -> portal   ops via /api/ops (auth in-service)

Port + prefix-strip truth is delegated to reverse_proxy_prefix_contract_v1 so
there is ONE source of truth (exact `reverse_proxy 127.0.0.1:<port>` matching,
not substring — '8098' is a substring of the canonical '18098'). This file adds
the surface-completeness checks (portal static, proofs, logs, domain placeholder).
Static config audit; no engine change.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.reverse_proxy_prefix_contract_v1 import GAME_PORT, STUDIO_PORT, evaluate as _prefix_eval

_CADDY = ROOT / "deploy" / "linux" / "Caddyfile"


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def run_contract(*, report_path: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    if not _CADDY.exists():
        checks.append(_chk("caddyfile_present", False, "deploy/linux/Caddyfile missing"))
        return _finish(checks, report_path)
    checks.append(_chk("caddyfile_present", True, "OK"))
    text = _CADDY.read_text(encoding="utf-8")
    low = text.lower()

    # Exact port + prefix-strip truth (game->18098 strip, studio->18080 strip, api->18098 keep).
    for c in _prefix_eval(text)["checks"]:
        checks.append(c)

    checks.append(_chk("portal_static_root",
                       "aurion_web" in text and "file_server" in low,
                       "portal served static from aurion_web"))
    checks.append(_chk("proofs_surface_present",
                       "/reports/" in text or "/proofs" in text,
                       "public proof/evidence route"))

    # Distinct backends via EXACT ports (separate services, joined by the proxy).
    distinct = bool(re.search(rf"127\.0\.0\.1:{GAME_PORT}\b", text)
                    and re.search(rf"127\.0\.0\.1:{STUDIO_PORT}\b", text))
    checks.append(_chk("game_and_studio_distinct_backends", distinct,
                       f"{GAME_PORT} (game) and {STUDIO_PORT} (studio) are separate exact ports"))

    log_external = "/var/log/aurion" in text or "/var/log" in text
    checks.append(_chk("logs_external", log_external,
                       "access log under /var/log" if log_external else "no external log"))

    checks.append(_chk("domain_placeholder_documented",
                       "your-domain" in low or "example.com" in low or "replace" in low,
                       "operator is told to set the real domain"))

    return _finish(checks, report_path)


def _finish(checks: list[dict[str, Any]], report_path: Path) -> dict[str, Any]:
    failed = [c["name"] for c in checks if not c["ok"]]
    doc: dict[str, Any] = {
        "schema": "single_domain_routing_contract_v1",
        "ok": len(failed) == 0,
        "checks": checks,
        "failed_checks": failed,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    return doc


if __name__ == "__main__":
    doc = run_contract(
        report_path=guard_repo_write(Path(ROOT / "reports" / "single_domain_routing.json").resolve())
    )
    print(f"[routing] ok={doc['ok']} failed={doc['failed_checks']}")
    sys.exit(0 if doc["ok"] else 1)
