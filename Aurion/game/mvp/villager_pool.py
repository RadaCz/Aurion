"""KROK 94: Villager pool backend truth - villagers are real, death hurts.

Villagers = units (militia, archer, scout) are villagers.
When units die, they become wounded.
Wounded regenerate to alive deterministically.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Dict[str, Any]:
    """Read JSON file."""
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def _write_json(path: Path, data: Any) -> None:
    """Write JSON file using canonical_dumps."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(data) + "\n", encoding="utf-8")


def get_villager_pool(workdir: str, village_id: str) -> Dict[str, Any]:
    """KROK 94: Get or create villager pool for village."""
    wd = Path(workdir)
    pool_file = wd / "villager_pools.json"
    
    if pool_file.exists():
        doc = _read_json(pool_file)
    else:
        doc = {"schema": "villager_pool_v1", "pools": {}}
    
    pools = doc.get("pools") or {}
    if village_id not in pools:
        # Initialize from troops
        villages_doc = _read_json(wd / "villages.json")
        villages = villages_doc.get("villages") or {}
        village = villages.get(village_id) or {}
        troops = village.get("troops") or {}
        
        total = sum(int(troops.get(u, 0) or 0) for u in ["militia", "archer", "scout"])
        
        pools[village_id] = {
            "total": total,
            "alive": total,
            "wounded": 0,
            "last_regen_tick": 0
        }
        doc["pools"] = pools
        _write_json(pool_file, doc)
    
    return pools.get(village_id, {"total": 0, "alive": 0, "wounded": 0, "last_regen_tick": 0})


def apply_unit_losses(workdir: str, village_id: str, losses: Dict[str, int], tick: int) -> None:
    """KROK 94: Apply unit losses - move from alive to wounded."""
    pool = get_villager_pool(workdir, village_id)
    total_lost = sum(int(losses.get(u, 0) or 0) for u in ["militia", "archer", "scout"])
    
    pool["alive"] = max(0, int(pool.get("alive", 0)) - total_lost)
    pool["wounded"] = int(pool.get("wounded", 0)) + total_lost
    pool["last_regen_tick"] = int(tick)
    
    wd = Path(workdir)
    pool_file = wd / "villager_pools.json"
    doc = _read_json(pool_file) if pool_file.exists() else {"schema": "villager_pool_v1", "pools": {}}
    doc["pools"][village_id] = pool
    _write_json(pool_file, doc)


def regen_villagers(workdir: str, village_id: str, tick: int, regen_rate: float = 1.0) -> None:
    """KROK 94: Regenerate wounded villagers (1/hour = 1 per 60 ticks at default rate)."""
    pool = get_villager_pool(workdir, village_id)
    last_tick = int(pool.get("last_regen_tick", 0))
    wounded = int(pool.get("wounded", 0))
    
    if wounded > 0 and tick > last_tick:
        ticks_since = tick - last_tick
        # Regen 1 per 60 ticks at default rate
        regen_per_60 = regen_rate
        regen_amount = int((ticks_since * regen_per_60) / 60.0)
        
        if regen_amount > 0:
            regen_amount = min(regen_amount, wounded)
            pool["wounded"] = max(0, wounded - regen_amount)
            pool["alive"] = int(pool.get("alive", 0)) + regen_amount
            pool["last_regen_tick"] = int(tick)
            
            wd = Path(workdir)
            pool_file = wd / "villager_pools.json"
            doc = _read_json(pool_file) if pool_file.exists() else {"schema": "villager_pool_v1", "pools": {}}
            doc["pools"][village_id] = pool
            _write_json(pool_file, doc)
