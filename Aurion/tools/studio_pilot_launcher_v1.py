"""Safe public Studio pilot launcher (STUDIO_FIRST_WORKING_AUTOMATION).

Boots ONLY the Studio HTTP API with authentication ON, on a PERSISTENT
workdir that survives restarts (orders are never wiped on boot). Credentials
come from the environment or an explicit bootstrap prompt — never demo/demo,
never hardcoded, never printed. Reset is a separate, guarded subcommand.

Behind tools/local_reverse_proxy_v1.py the same-origin single-domain model
holds (/studio -> this server), so this launcher does not weaken the local
AURION_PLAY game path — it starts Studio only.

Usage:
  set AURION_PILOT_CUSTOMER=novum
  set AURION_PILOT_CUSTOMER_PW=<strong>
  set AURION_PILOT_ADMIN=operator
  set AURION_PILOT_ADMIN_PW=<strong>
  python -m tools.studio_pilot_launcher_v1 serve   [--port 8080] [--workdir <dir>]
  python -m tools.studio_pilot_launcher_v1 reset --confirm   (guarded)

The serve output prints only: customer URL, operator URL, auth state, the
workdir (owner console only) and stop instructions. No credentials, no
secrets.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_WORKDIR = Path(os.path.expanduser("~")) / ".aurion_studio_pilot"


def _resolve_workdir(arg: str | None) -> Path:
    wd = Path(arg).expanduser().resolve() if arg else DEFAULT_WORKDIR.resolve()
    _guard_workdir(wd)
    return wd


def _guard_workdir(wd: Path) -> None:
    """Refuse dangerous workdirs: repo/code trees and filesystem roots."""
    wd = wd.resolve()
    if wd == wd.anchor or wd.parent == wd:
        raise SystemExit("refusing to use a filesystem root as the pilot workdir")
    try:
        wd.relative_to(ROOT)
        raise SystemExit("refusing a workdir inside the source tree; choose a persistent dir outside the repo")
    except ValueError:
        pass  # good: outside the repo


def _bootstrap_users(wd: Path) -> bool:
    """Create the customer + admin from env vars if they do not exist yet.
    Never creates weak/default accounts. Returns whether auth is enabled."""
    from studio.auth import auth_users_path, create_user, _load_users

    cust = os.environ.get("AURION_PILOT_CUSTOMER", "").strip()
    cust_pw = os.environ.get("AURION_PILOT_CUSTOMER_PW", "")
    admin = os.environ.get("AURION_PILOT_ADMIN", "").strip()
    admin_pw = os.environ.get("AURION_PILOT_ADMIN_PW", "")

    weak = {"demo", "admin", "test", "password", "1234", ""}
    if os.path.isfile(auth_users_path(str(wd))):
        return True  # already bootstrapped; keep existing users
    if not (cust and cust_pw and admin and admin_pw):
        raise SystemExit(
            "auth bootstrap requires AURION_PILOT_CUSTOMER(_PW) and AURION_PILOT_ADMIN(_PW)")
    if cust_pw in weak or admin_pw in weak or cust in weak or admin in weak:
        raise SystemExit("refusing weak/default pilot credentials")
    create_user(str(wd), admin, admin_pw, roles=["admin", "user"])
    create_user(str(wd), cust, cust_pw, roles=["user"])
    _ = _load_users
    return True


def serve(args: argparse.Namespace) -> int:
    from studio.http_api import serve as http_serve
    from studio.integrations.webhook_secret_v1 import load_secret

    wd = _resolve_workdir(args.workdir)
    wd.mkdir(parents=True, exist_ok=True)
    auth_on = _bootstrap_users(wd)
    port = int(args.port)

    # Load the automation connector secret from the protected file (never
    # printed) so Aurion signs with the same key n8n verifies with. The
    # webhook URL still comes from the environment.
    if not os.environ.get("AURION_STUDIO_WEBHOOK_SECRET"):
        _sec = load_secret()
        if _sec:
            os.environ["AURION_STUDIO_WEBHOOK_SECRET"] = _sec

    print("Aurion Studio pilot — customer :  http://127.0.0.1:%d/ui/customer.html" % port)
    print("Aurion Studio pilot — operator :  http://127.0.0.1:%d/ui/operator.html" % port)
    print("Behind the reverse proxy, use the public /studio/ui/... URLs.")
    print("Authentication : %s" % ("ON" if auth_on else "OFF"))
    print("Pilot workdir  : %s   (owner console only; keep private)" % wd)
    print("Automation connector : %s" %
          ("configured" if os.environ.get("AURION_STUDIO_WEBHOOK_URL") else "NOT configured (deliveries stay queued)"))
    print("Stop           : Ctrl+C")
    try:
        http_serve(str(wd), host="127.0.0.1", port=port)
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


def reset(args: argparse.Namespace) -> int:
    import shutil

    wd = _resolve_workdir(args.workdir)
    if not args.confirm:
        raise SystemExit("reset requires --confirm (this deletes all pilot orders)")
    if wd.exists():
        shutil.rmtree(wd)
        print("pilot workdir reset: %s" % wd)
    else:
        print("nothing to reset: %s" % wd)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="studio_pilot_launcher_v1")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", default="8080")
    s.add_argument("--workdir", default=None)
    s.set_defaults(func=serve)
    r = sub.add_parser("reset")
    r.add_argument("--workdir", default=None)
    r.add_argument("--confirm", action="store_true")
    r.set_defaults(func=reset)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
