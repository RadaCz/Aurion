"""Open Beta load smoke (API-driven).

Runs against a running Open Beta stack (API + ticker).

Usage:
  python tools/open_beta_load_smoke.py --base http://127.0.0.1:8098 --players 20 --offers 10
  python tools/open_beta_load_smoke.py --base http://127.0.0.1:8098 --players 100 --offers 10 --minutes 5

This is not a benchmark. It's a sanity check for common Open Beta failure modes.

It is intentionally simple and file-based friendly:
- uses /beta/start (guest)
- uses market create/accept with client_tx_id for idempotent retries
- calls ops endpoints to surface stuck locks or journal issues
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any, Dict, List, Tuple
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def http_json(method: str, url: str, body: Dict[str, Any] | None = None, timeout_s: float = 15.0) -> Tuple[int, Dict[str, Any]]:
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    req = Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urlopen(req, timeout=timeout_s) as r:
            raw = r.read().decode("utf-8")
            try:
                obj = json.loads(raw) if raw.strip() else {}
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                obj = {"raw": raw}
            return int(r.status), obj if isinstance(obj, dict) else {"raw": obj}
    except HTTPError as e:
        raw = ""
        try:
            raw = e.read().decode("utf-8")
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            raw = ""
        try:
            obj = json.loads(raw) if raw.strip() else {"error": "http_error"}
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            obj = {"error": "http_error", "raw": raw}
        return int(getattr(e, "code", 0) or 0), obj if isinstance(obj, dict) else {"raw": obj}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print('[OPS_WARN] tools swallowed exception', str(e))
        return 0, {"error": "http_failed", "detail": str(e)}


def poll_me(base: str, player_id: str, *, timeout_s: float = 15.0) -> Dict[str, Any] | None:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        st, j = http_json("GET", f"{base}/api/game/me?player_id={player_id}")
        if st == 200 and isinstance(j, dict) and (j.get("village_id") or (j.get("village") or {}).get("id")):
            return j
        time.sleep(0.35)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8098")
    ap.add_argument("--players", type=int, default=20)
    ap.add_argument("--offers", type=int, default=10)
    ap.add_argument("--minutes", type=float, default=0.0, help="If >0, run accept/create loop for this many minutes")
    args = ap.parse_args()

    base = str(args.base).rstrip("/")
    n_players = max(1, min(200, int(args.players)))
    offers_per = max(0, min(50, int(args.offers)))

    players: List[str] = []

    # 1) start players
    for i in range(n_players):
        st, j = http_json("POST", f"{base}/api/game/beta/start", {"client": "smoke", "version": "v176", "desired_name": None})
        if st != 200 or not isinstance(j, dict) or not j.get("player_id"):
            print("FAIL beta/start", st, j)
            return 2
        pid = str(j["player_id"])
        players.append(pid)

    # 2) wait until villages exist
    for pid in players:
        me = poll_me(base, pid, timeout_s=20.0)
        if not me:
            print("FAIL /me not ready", pid)
            return 3

    def run_one_round(round_i: int) -> Tuple[int, int, List[str]]:
        """Return (created_count, accept_ok_count, offer_ids)."""
        offer_ids: List[str] = []
        for idx, pid in enumerate(players):
            for k in range(offers_per):
                give = {"wood": 5 + ((idx + k + round_i) % 3)}
                get = {"clay": 4 + ((idx + k + round_i) % 2)}
                st, j = http_json("POST", f"{base}/api/game/market/create", {"player_id": pid, "give": give, "get": get})
                if st != 200 or not isinstance(j, dict) or not j.get("offer_id"):
                    print("FAIL market/create", pid, st, j)
                    raise RuntimeError("create_failed")
                offer_ids.append(str(j["offer_id"]))

        ok_accept = 0
        for i, oid in enumerate(offer_ids):
            buyer = players[(i + 1) % len(players)]
            txid = f"smoke_tx_{round_i}_{oid}_{buyer}"
            st, j = http_json("POST", f"{base}/api/game/market/accept", {"player_id": buyer, "offer_id": oid, "client_tx_id": txid})
            if st == 200 and isinstance(j, dict) and j.get("ok"):
                ok_accept += 1
                continue
            if st == 400 and isinstance(j, dict) and j.get("error") in ("offer_locked", "offer_taken", "insufficient_resources"):
                continue
            print("FAIL market/accept", buyer, oid, st, j)
            raise RuntimeError("accept_failed")
        return len(offer_ids), ok_accept, offer_ids

    total_created = 0
    total_accept_ok = 0
    rounds = 0
    t_end = time.time() + (float(args.minutes) * 60.0) if float(args.minutes) > 0 else None
    try:
        while True:
            created_n, ok_n, _ = run_one_round(rounds)
            total_created += created_n
            total_accept_ok += ok_n
            rounds += 1
            if t_end is None:
                break
            if time.time() >= t_end:
                break
    except RuntimeError:
        return 5

    # 5) ops endpoints
    for path in ("/api/game/market/locks", "/api/game/trade_journal/health", "/api/game/activity/health"):
        st, j = http_json("GET", base + path)
        if st != 200:
            print("FAIL ops", path, st, j)
            return 6

    print("OK", {"players": len(players), "rounds": rounds, "offers_created": total_created, "accept_ok": total_accept_ok})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
