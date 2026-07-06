"""API smoke test (in-process) for Aurion Game API.

Starts the http.server based Game API in a background thread and performs:
- /api/health
- /api/game/health
- Telegram bootstrap auth check (missing initData -> 403)
- Telegram bootstrap happy path using a locally generated signed initData
- Applies one tick to materialize REGISTER, then validates player has village

Exit codes:
 0 = PASS
 2 = FAIL (assert)
 3 = FAIL (unexpected exception)

No external dependencies.
"""

from __future__ import annotations

import sys
from pathlib import Path

# ensure repo root on sys.path (Windows friendly when run as a script)
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
import json
import os
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict

from clients.game_api import service as api_service
from clients.game_api.telegram_auth import verify_init_data
from game.mvp.status_cli import read_status_summary
from game.mvp.tick_runner import init_workdir, run_tick


def _http_json(url: str, method: str = "GET", headers: Dict[str, str] | None = None, body: Dict[str, Any] | None = None) -> tuple[int, Dict[str, Any]]:
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return int(resp.status), (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8") if hasattr(e, "read") else ""
        try:
            obj = json.loads(raw) if raw else {}
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            obj = {"raw": raw}
        return int(e.code), obj


def _make_init_data(*, bot_token: str, user_id: int, username: str = "", first_name: str = "Test") -> str:
    """Build a valid Telegram WebApp initData query string for local smoke tests."""
    # Telegram expects user JSON in a query parameter.
    user_obj = {"id": int(user_id), "is_bot": False, "first_name": str(first_name)}
    if username:
        user_obj["username"] = str(username)
    user_json = json.dumps(user_obj, separators=(",", ":"), ensure_ascii=False, sort_keys=True)

    fields = {
        "auth_date": "1700000000",
        "query_id": "AAEAAEAAAEAAAE",  # dummy but stable
        "user": user_json,
    }

    # compute hash exactly as Telegram does
    import hmac
    import hashlib

    data_check_string = "\n".join(f"{k}={fields[k]}" for k in sorted(fields.keys()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    # Build querystring without percent-encoding for JSON because verify_init_data
    # parses it as raw query parameters; spaces are not used here.
    from urllib.parse import urlencode

    qs = dict(fields)
    qs["hash"] = sig
    return urlencode(qs)


@dataclass
class Result:
    ok: bool
    detail: str


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aurion.api_smoke")
    ap.add_argument("--workdir", default="game_work_api_smoke")
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args(argv)

    workdir = Path(args.workdir)
    if args.reset and workdir.exists():
        import shutil
        shutil.rmtree(workdir, ignore_errors=True)

    required = ["world.json", "players.json", "villages.json", "audit.json"]
    if (not workdir.exists()) or any(not (workdir / fn).exists() for fn in required):
        init_workdir(str(workdir), seed=123, season_length_ticks=200)

    # Ensure bot token present for telegram validation
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN") or "TEST_BOT_TOKEN_123:ABC"
    os.environ["TELEGRAM_BOT_TOKEN"] = bot_token

    httpd, port = api_service._start_test_server(workdir=str(workdir), web_root=str(Path("clients") / "telegram_mini_app" / "static"))
    base = f"http://127.0.0.1:{port}"

    try:
        # health
        s, obj = _http_json(base + "/api/health")
        if s != 200 or obj.get("status") != "ok":
            raise AssertionError(f"/api/health bad: {s} {obj}")

        s, obj = _http_json(base + "/api/game/health")
        if s != 200 or obj.get("status") != "ok":
            raise AssertionError(f"/api/game/health bad: {s} {obj}")
        if bool(obj.get("frozen")):
            raise AssertionError(f"/api/game/health frozen=true: {obj}")

        # telegram bootstrap requires initData
        s, obj = _http_json(base + "/api/telegram/bootstrap", method="POST")
        if s != 403:
            raise AssertionError(f"/api/telegram/bootstrap missing initData should 403, got {s} {obj}")

        # telegram bootstrap happy path
        init_data = _make_init_data(bot_token=bot_token, user_id=424242, username="localtester")
        # verify locally too
        _ = verify_init_data(init_data, bot_token=bot_token)

        s, obj = _http_json(base + "/api/telegram/bootstrap", method="POST", headers={"X-TG-InitData": init_data})
        if s != 200 or not obj.get("ok"):
            raise AssertionError(f"/api/telegram/bootstrap bad: {s} {obj}")

        pid = str(obj.get("player_id") or "")
        if not pid.startswith("tg_"):
            raise AssertionError(f"bootstrap returned bad player_id: {pid}")

        # apply one tick to materialize REGISTER
        run_tick(str(workdir), contract_path=str(Path("game") / "contracts" / "game_contract_v0.json"))

        st = read_status_summary(str(workdir), player_id=pid)
        if not (st and st.get("village_id")):
            raise AssertionError(f"player has no village after tick: {st}")

        print("OK", {"port": port, "player_id": pid, "village_id": st.get("village_id"), "tick": st.get("tick")})
        return 0

    except AssertionError as e:
        print("FAIL", "assert", str(e))
        return 2
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print("FAIL", "exception", str(e))
        return 3
    finally:
        try:
            httpd.shutdown()
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            print("[OPS_WARN] api_smoke_test shutdown failed", str(e))


if __name__ == "__main__":
    raise SystemExit(main())
