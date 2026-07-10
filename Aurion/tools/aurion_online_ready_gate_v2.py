"""Aurion Online Ready Gate v2 — single-domain truth (Online Operating Baseline).

v1 proved Game + Studio on their OWN ports (direct smoke_v1). v2 proves the real
online truth: ONE base URL through the reverse proxy (smoke_v2). Two modes:

  --local-dryrun : start Game + Studio + the local reverse proxy (serving the real
                   aurion_web portal), in PUBLIC MODE with an ops key, then run
                   smoke_v2 against the single proxy port. No VPS required.
  --base URL     : run smoke_v2 against an already-running proxy / staging / prod
                   (pass --ops-key to also prove ops auth).

Aggregates: single-domain routing (exact ports), reverse-proxy prefix strip,
public-mode hardening, runtime path separation, public-UI localhost purge, the
single-domain smoke, and deploy artifacts.

Verdict: AURION_ONLINE_READY_V2 / AURION_ONLINE_NOT_READY_V2. The smoke step uses
smoke_v2 ONLY — this gate cannot pass on direct-service smoke.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
from http.server import HTTPServer, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aurion_core.canonical_json import canonical_dumps
from aurion_core.path_policy import guard_repo_write
from tools.net_bind_v1 import REUSE_ADDRESS, bind_socket_exclusively

_DEPLOY_ARTIFACTS = {
    "caddyfile": ROOT / "deploy" / "linux" / "Caddyfile",
    "env_template": ROOT / "deploy" / ".env.production",
    "systemd_game": ROOT / "deploy" / "linux" / "systemd" / "aurion-game.service",
    "systemd_studio": ROOT / "deploy" / "linux" / "systemd" / "aurion-studio.service",
    "public_deploy_readme": ROOT / "deploy" / "linux" / "README_PUBLIC_DEPLOY.md",
    "compose_prod": ROOT / "docker-compose.prod.yml",
}

_TEST_OPS_KEY = "aurion_ops_dryrun_key_0123456789abcdef"


def _step(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def _self_signed_cert(out_dir: Path) -> Optional[tuple[str, str]]:
    """Generate a throwaway self-signed cert via openssl. None if unavailable."""
    import shutil
    import subprocess
    openssl = shutil.which("openssl")
    if not openssl:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    cert, key = out_dir / "dryrun_cert.pem", out_dir / "dryrun_key.pem"
    try:
        subprocess.run(
            [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(key), "-out", str(cert), "-days", "1",
             "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1"],
            check=True, capture_output=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return (str(cert), str(key)) if cert.is_file() and key.is_file() else None


class _Reuse(HTTPServer):
    allow_reuse_address = REUSE_ADDRESS

    def server_bind(self):
        bind_socket_exclusively(self.socket)
        HTTPServer.server_bind(self)


def local_dryrun_smoke(*, workdir: Path, report_path: Path, https: bool = False) -> dict[str, Any]:
    """Boot Game + Studio + proxy (public mode), run smoke_v2 through ONE port.

    With https=True the proxy is wrapped in TLS (self-signed) and smoke_v2 runs
    over https:// with an unverified client context — the exact HTTPS code path
    the public run uses, minus the public host and a CA-signed cert.
    """
    from game.mvp.tick_runner import init_workdir
    from tests._helpers.game_api_server import start_game_api_server
    from tools.aurion_online_smoke_v2 import run_smoke
    from tools.local_reverse_proxy_v1 import ProxyHTTPServer, _make_handler, wrap_tls
    import studio.http_api as smod

    gwd = workdir / "game_work"
    swd = workdir / "studio_work"
    for d in (gwd, swd):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    init_workdir(str(gwd), seed=1, season_length_ticks=1000)

    saved = {k: os.environ.get(k) for k in ("AURION_PUBLIC_MODE", "AURION_OPS_API_KEY")}
    os.environ["AURION_PUBLIC_MODE"] = "1"
    os.environ["AURION_OPS_API_KEY"] = _TEST_OPS_KEY

    studio_httpd = _Reuse(("127.0.0.1", 0), smod.Handler)
    studio_httpd.workdir = str(swd)  # type: ignore[attr-defined]
    studio_httpd.ui_root = os.path.join(os.path.dirname(smod.__file__), "ui")  # type: ignore[attr-defined]
    sport = int(studio_httpd.server_address[1])
    sth = threading.Thread(target=studio_httpd.serve_forever, daemon=True)
    sth.start()
    game_ui = str(ROOT / "clients" / "game_api" / "web_ui")
    try:
        with start_game_api_server(workdir=str(gwd), web_root=game_ui) as (gsrv, gport):
            try:  # deepen the game accept backlog for browser asset bursts
                gsrv.socket.listen(256)
            except OSError:
                pass
            handler = _make_handler(("127.0.0.1", gport), ("127.0.0.1", sport), ROOT / "aurion_web")
            proxy = ProxyHTTPServer(("127.0.0.1", 0), handler)
            pport = int(proxy.server_address[1])
            scheme, insecure = "http", False
            if https:
                pair = _self_signed_cert(workdir / "tls")
                if pair is None:
                    raise RuntimeError("https dry run requested but openssl is unavailable for cert generation")
                wrap_tls(proxy, pair[0], pair[1])
                scheme, insecure = "https", True
            pth = threading.Thread(target=proxy.serve_forever, daemon=True)
            pth.start()
            try:
                return run_smoke(base=f"{scheme}://127.0.0.1:{pport}",
                                 ops_key=_TEST_OPS_KEY, report_path=report_path, insecure=insecure)
            finally:
                proxy.shutdown()
                proxy.server_close()
    finally:
        studio_httpd.shutdown()
        studio_httpd.server_close()
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def run_gate(*, mode: str, workdir: Path, report_path: Path,
             base: Optional[str] = None, ops_key: Optional[str] = None,
             https: bool = False, insecure: bool = False) -> dict[str, Any]:
    workdir.mkdir(parents=True, exist_ok=True)
    steps: list[dict[str, Any]] = []

    # --- static config contracts (no servers) ---
    try:
        from tools.single_domain_routing_contract_v1 import run_contract as routing
        r = routing(report_path=workdir / "routing.json")
        steps.append(_step("single_domain_routing", bool(r.get("ok")), str(r.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("single_domain_routing", False, str(e)))

    try:
        from tools.public_ui_localhost_scan_v1 import run_scan
        s = run_scan(report_path=workdir / "public_ui_scan.json")
        steps.append(_step("public_ui_no_localhost", bool(s.get("ok")), str(s.get("offenders") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError) as e:
        steps.append(_step("public_ui_no_localhost", False, str(e)))

    # --- dynamic contracts (boot a Game server) ---
    try:
        from tools.public_mode_hardening_contract_v1 import run_contract as pubmode
        p = pubmode(workdir=workdir / "pubmode", report_path=workdir / "pubmode.json")
        steps.append(_step("public_mode_hardening", bool(p.get("ok")), str(p.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("public_mode_hardening", False, str(e)))

    try:
        from tools.runtime_path_separation_contract_v1 import run_contract as rps
        rp = rps(workdir=workdir / "rps", report_path=workdir / "rps.json")
        steps.append(_step("runtime_path_separation", bool(rp.get("ok")), str(rp.get("failed_checks") or "ok")))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("runtime_path_separation", False, str(e)))

    # --- single-domain online truth (smoke_v2 ONLY) ---
    smoke_report = ROOT / "reports" / "aurion_online_smoke_v2.json"
    try:
        if mode == "local-dryrun":
            smoke = local_dryrun_smoke(workdir=workdir / "dryrun", report_path=smoke_report, https=https)
        else:
            from tools.aurion_online_smoke_v2 import run_smoke
            smoke = run_smoke(base=str(base), ops_key=ops_key, report_path=smoke_report, insecure=insecure)
        steps.append(_step("online_truth_smoke_v2", bool(smoke.get("ok")),
                           f"{smoke.get('verdict')} failed={smoke.get('failed_checks')}"))
    except (ImportError, OSError, KeyError, TypeError, ValueError, RuntimeError) as e:
        steps.append(_step("online_truth_smoke_v2", False, str(e)))

    for slug, path in _DEPLOY_ARTIFACTS.items():
        steps.append(_step(f"deploy_artifact_{slug}", path.exists(),
                           "present" if path.exists() else "MISSING"))

    all_ok = all(s["ok"] for s in steps)
    failed = [s["name"] for s in steps if not s["ok"]]
    doc: dict[str, Any] = {
        "schema": "aurion_online_ready_gate_v2",
        "ok": all_ok,
        "verdict": "AURION_ONLINE_READY_V2" if all_ok else "AURION_ONLINE_NOT_READY_V2",
        "mode": mode,
        "base": base if mode != "local-dryrun" else "local-dryrun-proxy",
        "passed": sum(1 for s in steps if s["ok"]),
        "total": len(steps),
        "failed_steps": failed,
        "steps": steps,
    }
    safe = guard_repo_write(Path(report_path))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(canonical_dumps(doc) + "\n", encoding="utf-8")

    print(f"\n{'='*56}", flush=True)
    print(f"  {doc['verdict']}  ({doc['passed']}/{doc['total']})", flush=True)
    if failed:
        print(f"  Failed: {failed}", flush=True)
    print(f"{'='*56}", flush=True)
    return doc


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--local-dryrun", action="store_true",
                   help="boot Game + Studio + proxy locally and smoke the single domain")
    p.add_argument("--base", default=None, help="single public base URL (e.g. https://staging.aurion.io)")
    p.add_argument("--ops-key", default=None)
    p.add_argument("--https", action="store_true",
                   help="local-dryrun over real TLS (self-signed); proves the https:// path")
    p.add_argument("--insecure", action="store_true",
                   help="--base over https with an untrusted/self-signed cert (skip verify)")
    p.add_argument("--workdir", default=str(ROOT.parent / "_aurion_work_root" / "online_ready_v2"))
    p.add_argument("--report", default=str(ROOT / "reports" / "aurion_online_ready_v2.json"))
    a = p.parse_args()
    if not a.local_dryrun and not a.base:
        p.error("pass --local-dryrun or --base URL")
    out = run_gate(
        mode="local-dryrun" if a.local_dryrun else "base",
        base=a.base, ops_key=a.ops_key, https=a.https, insecure=a.insecure,
        workdir=guard_repo_write(Path(a.workdir).resolve()),
        report_path=guard_repo_write(Path(a.report).resolve()),
    )
    sys.exit(0 if out["ok"] else 1)
