"""Reverse proxy prefix contract (Online Operating Baseline, BLOK C).

Static audit of the CANONICAL Caddyfile (deploy/linux/Caddyfile). The public
single-domain model requires:

  /game, /game/*    -> Game service   127.0.0.1:18098, prefix STRIPPED (handle_path)
  /studio, /studio/*-> Studio service 127.0.0.1:18080, prefix STRIPPED (handle_path)
  /api/*            -> Game service   127.0.0.1:18098, prefix KEPT     (handle)

The Game and Studio services serve their UI at their own root and do not know
the public /game or /studio prefixes, so the proxy must strip them. /api must
KEEP its prefix because the Game service routes on /api/...

No live proxy is required; this is a static config contract.
Verdict: REVERSE_PROXY_PREFIX_PASS / REVERSE_PROXY_PREFIX_FAIL.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write

GAME_PORT = 18098
STUDIO_PORT = 18080
CADDYFILE = ROOT / "deploy" / "linux" / "Caddyfile"


def _chk(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _block(text: str, matcher_regex: str) -> tuple[Optional[str], Optional[int]]:
    """Find a Caddy handle/handle_path block by matcher and return (directive, port)."""
    pat = re.compile(
        r"(handle_path|handle)\s+(?:" + matcher_regex + r")\s*\{(.*?)\}",
        re.DOTALL,
    )
    m = pat.search(text)
    if not m:
        return None, None
    directive = m.group(1)
    body = m.group(2)
    pm = re.search(r"reverse_proxy\s+127\.0\.0\.1:(\d+)", body)
    port = int(pm.group(1)) if pm else None
    return directive, port


def evaluate(caddy_text: str) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    g_dir, g_port = _block(caddy_text, r"/game\*")
    checks.append(_chk("game_strips_prefix", g_dir == "handle_path",
                       f"directive={g_dir}"))
    checks.append(_chk("game_targets_18098", g_port == GAME_PORT, f"port={g_port}"))

    s_dir, s_port = _block(caddy_text, r"/studio\*")
    checks.append(_chk("studio_strips_prefix", s_dir == "handle_path",
                       f"directive={s_dir}"))
    checks.append(_chk("studio_targets_18080", s_port == STUDIO_PORT, f"port={s_port}"))

    a_dir, a_port = _block(caddy_text, r"/api/\*")
    checks.append(_chk("api_keeps_prefix", a_dir == "handle",
                       f"directive={a_dir} (must be 'handle', not 'handle_path')"))
    checks.append(_chk("api_targets_18098", a_port == GAME_PORT, f"port={a_port}"))

    failed = [c["name"] for c in checks if not c["ok"]]
    return {
        "schema": "reverse_proxy_prefix_contract_v1",
        "ok": len(failed) == 0,
        "verdict": "REVERSE_PROXY_PREFIX_PASS" if not failed else "REVERSE_PROXY_PREFIX_FAIL",
        "caddyfile": CADDYFILE.relative_to(ROOT).as_posix(),
        "checks": checks,
        "failed_checks": failed,
    }


def run_contract(*, report_path: Optional[Path] = None) -> dict[str, Any]:
    doc = evaluate(CADDYFILE.read_text(encoding="utf-8"))
    if report_path is not None:
        safe = guard_repo_write(Path(report_path))
        safe.parent.mkdir(parents=True, exist_ok=True)
        safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")
    for c in doc["checks"]:
        print(f"  [{c['name']}] {'OK' if c['ok'] else 'FAIL'} {c['detail']}", flush=True)
    print(f"  {doc['verdict']}", flush=True)
    return doc


if __name__ == "__main__":
    out = run_contract(report_path=ROOT / "reports" / "reverse_proxy_prefix_contract.json")
    raise SystemExit(0 if out["ok"] else 1)
