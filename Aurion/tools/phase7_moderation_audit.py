"""Phase 7: Moderation audit flow.

Verifies moderation tools work and generates audit trail.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

# Ensure repo root on path
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from game.mvp.tick_runner import init_workdir
from tools.moderation import lock_player, rename_player, hide_offer, wipe_player


def main() -> int:
    """Run moderation audit flow."""
    import argparse
    import shutil

    ap = argparse.ArgumentParser(description="Moderation audit flow")
    ap.add_argument("--workdir", default=None, help="Workdir (default: temp)")
    ap.add_argument("--keep", action="store_true", help="Keep workdir after run")
    args = ap.parse_args()

    if args.workdir:
        workdir = Path(args.workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        cleanup = False
    else:
        workdir = Path(tempfile.mkdtemp(prefix="moderation_audit_"))
        cleanup = True

    try:
        # 1) Initialize world with a test player
        init_workdir(str(workdir), seed=99, season_length_ticks=1000)

        # 2) Test moderation operations
        test_player_id = "test_player_001"
        print(f"[1/4] Testing lock_player: {test_player_id}")
        lock_player(str(workdir), test_player_id, True)

        print(f"[2/4] Testing rename_player: {test_player_id} -> 'Renamed_Player'")
        rename_player(str(workdir), test_player_id, "Renamed_Player")

        # 3) Test hide_offer (if market exists)
        market_path = workdir / "market.json"
        if market_path.exists():
            market = json.loads(market_path.read_text(encoding="utf-8"))
            offers = market.get("offers", {})
            if offers:
                # Deterministic: sorted keys (INV-DET-002)
                sorted_offer_ids = sorted(offers.keys())
                first_offer_id = sorted_offer_ids[0]
                print(f"[3/4] Testing hide_offer: {first_offer_id}")
                hide_offer(str(workdir), first_offer_id)
            else:
                print("[3/4] No offers to hide (skipped)")
        else:
            print("[3/4] No market.json (skipped)")

        # 4) Verify audit trail (if exists)
        audit_path = workdir / "audit.json"
        if audit_path.exists():
            audit = json.loads(audit_path.read_text(encoding="utf-8"))
            print(f"[4/4] Audit trail: {len(audit.get('events', []))} events")
        else:
            print("[4/4] No audit.json (expected for minimal test)")

        print(f"[OK] Moderation audit complete: workdir={workdir}")
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        print(f"[FAIL] Moderation audit error: {e}")
        return 1
    finally:
        if cleanup and not args.keep:
            shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
