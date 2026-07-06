"""Market Guardian Layer.

- Role-based market access
- Anti-hoarding guard
- Price discovery telemetry
- Explicit sink definition
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from aurion_core.canonical_json import canonical_dumps


# Role-based market access
MARKET_ROLES = {
    "create_offer": ["player", "trader", "merchant", "admin"],
    "flip_offer": ["trader", "merchant", "admin"],  # Buy and immediately resell
    "bulk_trade": ["merchant", "admin"],  # Large volume trades
    "admin_market": ["admin"],  # Market administration
}


def check_market_role_access(player_id: str, action: str, *, workdir: Optional[str] = None) -> Dict[str, Any]:
    """Check if player has access to market action based on role.
    
    Roles are determined by:
    1. Research identity (signals intelligence unlocks trader role)
    2. Player metadata (explicit role assignment)
    3. Default: "player" role
    
    Returns:
        {"ok": bool, "role": str, "allowed": bool}
    """
    # Load player metadata
    role = "player"  # default
    
    if workdir:
        try:
            from game.mvp.research_identity import get_research_identity
            identity = get_research_identity(workdir, player_id)
            dao_impact = identity.get("identity_impact", {}).get("dao", {})
            if dao_impact.get("proposal_creation_unlock"):
                role = "trader"  # Signals intelligence unlocks trader
            
            # Check explicit role in players.json (SSOT)
            wd = Path(workdir)
            players_path = wd / "players.json"
            if players_path.exists():
                try:
                    players_doc = json.loads(players_path.read_text(encoding="utf-8"))
                    players = players_doc.get("players") if isinstance(players_doc, dict) else {}
                    player = players.get(player_id) if isinstance(players, dict) else {}
                    if isinstance(player, dict):
                        explicit_role = player.get("market_role")
                        if isinstance(explicit_role, str) and explicit_role:
                            role = str(explicit_role)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                    _write_market_error(workdir, "market_role_read_failed", str(e), type(e).__name__)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, ImportError) as e:
            _write_market_error(workdir, "market_role_access_failed", str(e), type(e).__name__)
    
    allowed_roles = MARKET_ROLES.get(action, [])
    allowed = role in allowed_roles or "admin" in allowed_roles
    
    return {
        "ok": True,
        "role": str(role),
        "allowed": bool(allowed),
        "action": str(action),
    }


def check_anti_hoarding(
    workdir: str,
    player_id: str,
    item_id: str,
    quantity: int,
) -> Dict[str, Any]:
    """Anti-hoarding guard: item_supply vs active_players.
    
    Soft cap alert (ne blok) - pokud hráč drží příliš mnoho itemů relativně k supply.
    
    Returns:
        {"ok": bool, "warning": Optional[str], "supply_ratio_bp": int}  # ratio in basis points (0-10000)
    """
    wd = Path(workdir)
    
    # Count active players (players with commands in last N ticks)
    active_players = _count_active_players(workdir)
    if active_players == 0:
        active_players = 1  # avoid division by zero
    
    # Count total supply of item (SSOT reading)
    total_supply = _count_item_supply(workdir, item_id)
    
    # Count player's holdings (SSOT reading)
    player_holdings = _count_player_item(workdir, player_id, item_id)
    new_holdings = int(player_holdings) + int(quantity)
    
    # Compute ratios in basis points (integer arithmetic)
    # supply_per_player in basis points: (total_supply * 10000) / active_players
    supply_per_player_bp = (int(total_supply) * 10000) // int(active_players) if total_supply > 0 else 0
    # player_ratio in basis points: (new_holdings * 10000) / total_supply
    player_ratio_bp = (int(new_holdings) * 10000) // int(total_supply) if total_supply > 0 else 0
    
    # Alert threshold: player holds > 5% (500 bp) of total supply AND > 3x average per player
    threshold_ratio_bp = 500  # 5% in basis points
    threshold_mult_bp = 30000  # 3x in basis points
    
    warning = None
    if player_ratio_bp > threshold_ratio_bp and (int(new_holdings) * 10000) > (supply_per_player_bp * 3):
        warning = f"Anti-hoarding alert: player holds {player_ratio_bp/100:.2f}% of {item_id} supply ({new_holdings} / {total_supply})"
        _write_hoarding_alert(workdir, player_id=player_id, item_id=item_id, quantity=new_holdings, ratio_bp=player_ratio_bp)
    
    return {
        "ok": True,
        "warning": warning,
        "supply_ratio_bp": int(player_ratio_bp),  # basis points (0-10000)
        "holdings": int(new_holdings),
        "total_supply": int(total_supply),
        "active_players": int(active_players),
    }


def _count_active_players(workdir: str, window_ticks: int = 1000) -> int:
    """Počítat aktivní hráče (s commandy v posledních N ticích)."""
    wd = Path(workdir)
    world_path = wd / "world.json"
    if not world_path.exists():
        return 0
    
    try:
        world = json.loads(world_path.read_text(encoding="utf-8"))
        current_tick = int(world.get("tick", 0) or 0)
        threshold_tick = max(0, int(current_tick) - int(window_ticks))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        _write_market_error(workdir, "count_active_players_tick_failed", str(e), type(e).__name__)
        return 0
    
    # Scan commands.jsonl for recent activity
    commands_path = wd / "commands.jsonl"
    if not commands_path.exists():
        return 0
    
    active_set = set()
    try:
        lines = commands_path.read_text(encoding="utf-8").splitlines()
        for line in reversed(lines[-5000:]):  # Check last 5000 lines
            if not line.strip():
                continue
            try:
                cmd = json.loads(line)
                cmd_tick = int(cmd.get("tick", 0) or 0)
                if cmd_tick >= threshold_tick:
                    pid = str(cmd.get("player_id", ""))
                    if pid:
                        active_set.add(pid)
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                _write_market_error(workdir, "count_active_players_cmd_parse_failed", str(e), type(e).__name__)
                raise AssertionError("MARKET_GUARDS_CMD_PARSE_CONTINUE_FORBIDDEN") from e
    except (OSError, ValueError, TypeError, UnicodeDecodeError) as e:
        _write_market_error(workdir, "count_active_players_read_failed", str(e), type(e).__name__)
        return 0
    
    return len(active_set)


def _count_item_supply(workdir: str, item_id: str) -> int:
    """Počítat celkovou supply itemu (všichni hráči + heroes) - SSOT reading."""
    wd = Path(workdir)
    total = 0
    
    # Count from items.json (SSOT format: players -> fungible)
    items_path = wd / "items.json"
    if items_path.exists():
        try:
            items_doc = json.loads(items_path.read_text(encoding="utf-8"))
            # SSOT format: {"players": {"player_id": {"fungible": {...}}}}
            players = items_doc.get("players") if isinstance(items_doc, dict) else {}
            if isinstance(players, dict):
                for player_data in players.values():
                    if isinstance(player_data, dict):
                        fungible = player_data.get("fungible", {})
                        if isinstance(fungible, dict):
                            qty = int(fungible.get(item_id, 0) or 0)
                            total += int(qty)
            # Legacy "items" format removed - SSOT only (players -> fungible)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            _write_market_error(workdir, "count_item_supply_failed", str(e), type(e).__name__)
            return 0
    
    # Count from heroes.json (SSOT format: {"schema": "heroes_v1", "items": [...]})
    heroes_path = wd / "heroes.json"
    if heroes_path.exists():
        try:
            heroes_doc = json.loads(heroes_path.read_text(encoding="utf-8"))
            # Validate schema
            if not isinstance(heroes_doc, dict):
                _write_market_error(workdir, "heroes_doc_invalid", "heroes.json must be a dict", "TypeError")
            elif heroes_doc.get("schema") != "heroes_v1":
                _write_market_error(workdir, "heroes_schema_invalid", f"heroes.json schema must be 'heroes_v1', got '{heroes_doc.get('schema')}'", "ValueError")
            else:
                # SSOT format: heroes_doc["items"] is a list of hero objects
                hero_items = heroes_doc.get("items") if isinstance(heroes_doc, dict) else []
                if isinstance(hero_items, list):
                    for hero in hero_items:
                        if isinstance(hero, dict):
                            inv = hero.get("inventory") if isinstance(hero.get("inventory"), dict) else {}
                            qty = int(inv.get(item_id, 0) or 0)
                            total += int(qty)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            _write_market_error(workdir, "count_item_supply_heroes_failed", str(e), type(e).__name__)
    
    return int(total)


def _count_player_item(workdir: str, player_id: str, item_id: str) -> int:
    """Počítat množství itemu u hráče - SSOT reading."""
    wd = Path(workdir)
    
    # From items.json (SSOT format)
    items_path = wd / "items.json"
    if items_path.exists():
        try:
            items_doc = json.loads(items_path.read_text(encoding="utf-8"))
            # SSOT format: {"players": {"player_id": {"fungible": {...}}}}
            players = items_doc.get("players") if isinstance(items_doc, dict) else {}
            if isinstance(players, dict):
                player_data = players.get(player_id)
                if isinstance(player_data, dict):
                    fungible = player_data.get("fungible", {})
                    if isinstance(fungible, dict):
                        return int(fungible.get(item_id, 0) or 0)
            # Legacy "items" format removed - SSOT only (players -> fungible)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
            _write_market_error(workdir, "count_player_item_failed", str(e), type(e).__name__)
            return 0
    
    return 0


def _write_market_error(workdir: str, error_code: str, detail: str, error_type: str) -> None:
    """Write market error to ops/market_errors.jsonl (deterministic error reporting)."""
    wd = Path(workdir)
    ops = wd / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "market_errors.jsonl"
    
    tick = 0
    world_path = wd / "world.json"
    if world_path.exists():
        try:
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
            # CRITICAL: Do NOT call _write_market_error here - would cause infinite recursion!
            # Just use default tick = 0
            tick = 0
    
    error_entry = {
        "schema": "market_error_v1",
        "tick": int(tick),
        "error_code": str(error_code),
        "detail": str(detail),
        "error_type": str(error_type),
    }
    
    try:
        with p.open("a", encoding="utf-8") as f:
            f.write(canonical_dumps(error_entry) + "\n")
        
        # Bounded tail
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError, TypeError, UnicodeDecodeError):
            return
        if len(lines) > 1000:
            tail = "\n".join(lines[-1000:]) + "\n"
            p.write_text(tail, encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        # CRITICAL: If we can't write error log, fail-closed (no recursion risk here)
        raise AssertionError("MARKET_ERROR_LOG_WRITE_FAILED") from e


def _write_hoarding_alert(workdir: str, *, player_id: str, item_id: str, quantity: int, ratio_bp: int) -> None:
    """Zapsat hoarding alert do ops/ - ratio in basis points."""
    ops = Path(workdir) / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    p = ops / "market_hoarding_alerts.jsonl"
    
    wd = Path(workdir)
    world_path = wd / "world.json"
    tick = 0
    try:
        if world_path.exists():
            world = json.loads(world_path.read_text(encoding="utf-8"))
            tick = int(world.get("tick", 0) or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
        _write_market_error(workdir, "hoarding_alert_tick_failed", str(e), type(e).__name__)
        return
    
    alert = {
        "schema": "market_hoarding_alert_v1",
        "tick": int(tick),
        "player_id": str(player_id),
        "item_id": str(item_id),
        "quantity": int(quantity),
        "ratio_bp": int(ratio_bp),  # basis points (0-10000)
    }
    
    try:
        with p.open("a", encoding="utf-8") as f:
            f.write(canonical_dumps(alert) + "\n")
        
        # Bounded tail
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except (OSError, ValueError, TypeError, UnicodeDecodeError):
            return
        if len(lines) > 1000:
            tail = "\n".join(lines[-1000:]) + "\n"
            p.write_text(tail, encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        _write_market_error(workdir, "hoarding_alert_write_failed", str(e), type(e).__name__)


def compute_price_discovery(workdir: str, item_id: Optional[str] = None) -> Dict[str, Any]:
    """Price discovery telemetry: median price, volatility index.
    
    Analyzuje item_market.json a journal pro price discovery.
    """
    wd = Path(workdir)
    market_path = wd / "item_market.json"
    
    if not market_path.exists():
        return {"median_prices": {}, "volatility_index": {}}
    
    try:
        market_doc = json.loads(market_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        return {"median_prices": {}, "volatility_index": {}}
    
    trades = market_doc.get("trades") if isinstance(market_doc, dict) else {}
    if not isinstance(trades, dict):
        trades = {}
    
    # Collect prices by item from recent trades
    prices_by_item: Dict[str, List[int]] = {}
    
    for trade_id, trade in trades.items():
        if not isinstance(trade, dict):
            continue
        # SSOT format: trade["items"] is a dict of {item_id: quantity}
        # Validate that trade has expected structure
        trade_items = trade.get("items") if isinstance(trade.get("items"), dict) else {}
        premium = int(trade.get("premium", 0) or 0)
        
        if premium > 0:
            for iid, qty in trade_items.items():
                if item_id and str(iid) != str(item_id):
                    continue
                if int(qty) > 0:
                    unit_price = int(premium) // int(qty)
                    if str(iid) not in prices_by_item:
                        prices_by_item[str(iid)] = []
                    prices_by_item[str(iid)].append(int(unit_price))
    
    # Compute median and volatility
    median_prices: Dict[str, int] = {}
    volatility_index: Dict[str, float] = {}
    
    for iid, prices in prices_by_item.items():
        if not prices:
            continue
        sorted_prices = sorted(prices)
        n = len(sorted_prices)
        if n > 0:
            median = sorted_prices[n // 2]
            median_prices[str(iid)] = int(median)
            
            # Volatility: coefficient of variation (std / mean) in basis points
            if n > 1:
                # Integer arithmetic: mean in milli, variance in milli^2
                mean_milli = sum(sorted_prices) * 1000 // n
                variance_milli2 = sum((p * 1000 - mean_milli) ** 2 for p in sorted_prices) // n
                # std_milli = sqrt(variance_milli2) approximated
                std_milli = int(variance_milli2 ** 0.5) if variance_milli2 > 0 else 0
                # volatility_bp = (std_milli * 10000) / mean_milli
                volatility_bp = (std_milli * 10000) // mean_milli if mean_milli > 0 else 0
                volatility_index[str(iid)] = int(volatility_bp)  # basis points
            else:
                volatility_index[str(iid)] = 0
    
    return {
        "median_prices": median_prices,  # integer prices
        "volatility_index": volatility_index,  # basis points (0-10000)
    }


def get_premium_sink_definition(workdir: str) -> Dict[str, Any]:
    """Explicitní sink definition: kde se premium definitivně spaluje.
    
    Returns:
        {
            "sink_accounts": [str],
            "sink_operations": [
                {"operation": str, "description": str, "fee_bp": int}
            ],
            "total_sunk": int
        }
    """
    wd = Path(workdir)
    
    # Load world config for sink accounts
    from game.mvp.world_config import load_world_config
    try:
        cfg = load_world_config(str(workdir))
        wallet_cfg = cfg.get("wallet") if isinstance(cfg, dict) else {}
        sink_accounts = wallet_cfg.get("sink_accounts") if isinstance(wallet_cfg, dict) else []
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, ImportError):
        sink_accounts = ["sink"]
    
    # Load wallet ledger to compute total sunk
    total_sunk = 0
    ledger_path = wd / "wallet_ledger.jsonl"
    if ledger_path.exists():
        try:
            lines = ledger_path.read_text(encoding="utf-8").splitlines()
            for line in reversed(lines[-10000:]):  # Check last 10k entries
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                    account = str(entry.get("account", ""))
                    if account in [str(a) for a in sink_accounts]:
                        amount = int(entry.get("amount", 0) or 0)
                        if amount > 0:
                            total_sunk += int(amount)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError) as e:
                    _write_market_error(workdir, "count_sink_operations_line_failed", str(e), type(e).__name__)
                    raise AssertionError("MARKET_GUARDS_SINK_SCAN_CONTINUE_FORBIDDEN") from e
        except (OSError, ValueError, TypeError, UnicodeDecodeError) as e:
            _write_market_error(workdir, "count_sink_operations_file_failed", str(e), type(e).__name__)
            # Continue with default value (total_sunk = 0)
    
    # Define sink operations
    sink_operations = [
        {
            "operation": "market_listing_fee",
            "description": "Fee paid when creating market offer",
            "fee_bp": 0,  # From world_config
        },
        {
            "operation": "market_accept_fee",
            "description": "Fee paid when accepting market offer",
            "fee_bp": 0,  # From world_config
        },
        {
            "operation": "item_market_premium_fee",
            "description": "Premium settlement fee in item market",
            "fee_bp": 0,  # From world_config.item_market.premium_fee_bp
        },
        {
            "operation": "wallet_sink_transfer",
            "description": "Direct transfer to sink account",
            "fee_bp": 0,
        },
    ]
    
    return {
        "sink_accounts": [str(a) for a in sink_accounts] if isinstance(sink_accounts, list) else ["sink"],
        "sink_operations": sink_operations,
        "total_sunk": int(total_sunk),
    }
