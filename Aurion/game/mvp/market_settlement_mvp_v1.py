"""Market Settlement MVP v1 - E2E wrapper for market.py (D4).

Exports to game/out/market_snapshot.json with deterministic orderbook.
Fee sink is handled by market.py (fee_total, cross_region_fee_total).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps

from game.mvp.market import process_trade_jobs


def _market_path(workdir: str) -> Path:
    """Return path to market.json."""
    return Path(workdir) / "market.json"


def _read_json(path: Path, default: Any = None) -> Any:
    """Read JSON file with default."""
    if not path.exists():
        return default if default is not None else {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return default if default is not None else {}


def _get_tick(workdir: str) -> int:
    """Get current tick from world.json."""
    world_path = Path(workdir) / "world.json"
    if not world_path.exists():
        return 0
    try:
        world = json.loads(world_path.read_text(encoding="utf-8"))
        return int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError, KeyError):
        return 0


def settle_market_mvp(
    *,
    repo_root: Optional[Path] = None,
    workdir: Path,
    tick: Optional[int] = None,
) -> Dict[str, Any]:
    """Settle market trades and export to game/out/market_snapshot.json (MVP 1.0).
    
    Args:
        repo_root: Repository root (default: resolve from this file)
        workdir: Game workdir
        tick: Current tick (default: read from world.json)
    
    Returns:
        dict with keys: delivered, changed, export_path, export_hash, orderbook
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[2]
    
    if tick is None:
        tick = _get_tick(str(workdir))
    
    work_path = Path(workdir).resolve()
    
    try:
        # Process trade jobs (settle trades)
        settlement_result = process_trade_jobs(str(workdir), tick=tick)
        
        # Load market state for orderbook snapshot
        market_path = _market_path(str(workdir))
        market_doc = _read_json(market_path, {"schema": "market_v0", "offers": {}, "jobs": {}})
        
        # Extract orderbook (deterministic: sorted offers)
        offers = market_doc.get("offers", {})
        if not isinstance(offers, dict):
            offers = {}
        
        # Create deterministic orderbook (sorted by offer_id)
        orderbook = []
        for offer_id in sorted(offers.keys()):
            offer = offers.get(offer_id)
            if isinstance(offer, dict):
                orderbook.append({
                    "offer_id": str(offer_id),
                    "seller_id": str(offer.get("seller_id", "")),
                    "give": dict(offer.get("give", {})),
                    "get": dict(offer.get("get", {})),
                    "status": str(offer.get("status", "ACTIVE")),
                })
        
        # Load economy state for fee sink totals
        economy_state_path = work_path / "economy_state.json"
        economy_state = _read_json(economy_state_path, {})
        
        # Extract fee sink totals
        fee_sink_total = int(economy_state.get("market_fee_sink_total", 0) or 0)
        cross_region_fee_total = int(economy_state.get("market_cross_region_fee_total", 0) or 0)
        
        # Create export data
        export_data = {
            "schema": "market_settlement_mvp_v1",
            "tick": tick,
            "delivered": int(settlement_result.get("delivered", 0) or 0),
            "changed": bool(settlement_result.get("changed", False)),
            "orderbook": orderbook,
            "fee_sink_total": fee_sink_total,
            "cross_region_fee_total": cross_region_fee_total,
            "active_offers_count": len([o for o in orderbook if o.get("status") == "ACTIVE"]),
        }
        
        # Write to game/out/market_snapshot.json
        out_dir = repo_root / "game" / "out"
        out_dir.mkdir(parents=True, exist_ok=True)
        export_path = out_dir / "market_snapshot.json"
        
        export_json = canonical_dumps(export_data)
        export_path.write_text(export_json + "\n", encoding="utf-8")
        
        # Calculate hash
        export_hash = hashlib.sha256(export_json.encode("utf-8")).hexdigest()
        
        return {
            "delivered": settlement_result.get("delivered", 0),
            "changed": settlement_result.get("changed", False),
            "orderbook": orderbook,
            "fee_sink_total": fee_sink_total,
            "export_path": str(export_path),
            "export_hash": export_hash,
        }
        
    except (AssertionError, ValueError, TypeError, KeyError, OSError) as e:
        error_msg = f"Market settlement failed: {e}"
        # Write audit error
        audit_path = work_path / "ops" / "market_settlement_errors.jsonl"
        try:
            audit_path.parent.mkdir(parents=True, exist_ok=True)
            event = {
                "code": "MARKET_SETTLEMENT_FAIL",
                "error": error_msg,
                "tick": tick,
            }
            with open(audit_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(canonical_dumps(event) + "\n")
        except (OSError, UnicodeDecodeError, ValueError, TypeError) as e2:
            import sys
            sys.stderr.write(
                f"[AURION][market_settlement] ops_audit_write_failed: {type(e2).__name__}: {e2}\n"
            )
        raise
