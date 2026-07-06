"""MVP schema governance for truth JSON files.

Enforces:
  - `schema_version` exists (int)
  - minimal top-level keys per file

No external deps; deep validation can be added later.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

TRUTH_SCHEMA_SPECS: Dict[str, Tuple[int, Tuple[str, ...]]] = {
    "world.json": (1, ("schema_version", "schema", "tick", "seed")),
    "players.json": (1, ("schema_version", "schema", "players")),
    "villages.json": (1, ("schema_version", "schema", "villages")),
    "heroes.json": (1, ("schema_version", "schema", "items")),
    "expeditions.json": (1, ("schema_version", "schema", "items")),
    "occupied_tiles.json": (1, ("schema_version", "schema")),
    "tiles.json": (1, ("schema_version", "schema")),
    "world_meta.json": (1, ("schema_version", "schema", "world_seed")),
    "audit.json": (1, ("schema_version", "schema")),
    "ruleset.json": (1, ("schema_version", "schema")),
    "economy_state.json": (1, ("schema_version", "schema", "tick", "tax_rates", "caps", "fees", "upkeep_rates", "alerts", "last_adjust_tick")),
    "economy_metrics.json": (1, ("schema_version", "schema", "tick", "supply", "market_volume", "wallet_supply", "shards_supply", "active_players")),
    "season_state.json": (1, ("schema_version", "schema", "season_id", "start_tick", "end_tick", "phase", "end_reason", "winners")),
    "season_ruleset.json": (1, ("schema_version", "schema", "length_ticks", "reward_params", "dominance_target", "allowed_end_window_ticks")),

    # Social / economy / PvE (created lazily)
    "alliances.json": (1, ("schema_version", "schema", "alliances", "member_of")),
    "market.json": (1, ("schema_version", "schema", "seq", "offers")),
    "hero_market.json": (1, ("schema_version", "schema", "seq", "offers")),
    "dungeons.json": (1, ("schema_version", "schema", "items")),
    "poi_state.json": (1, ("schema_version", "schema", "items")),
    # (economy/season entries defined above)

    # Research / tech progression (alpha)
    "research.json": (1, ("schema_version", "schema", "items")),

    # NOTE: JSONL truth files (commands/events/epoch/activity) are validated
    # by dedicated invariants/tools; they are not governed by this JSON schema registry.
}


class SchemaError(ValueError):
    pass


def validate_doc(file_name: str, doc: Any) -> None:
    """Validate a single truth doc against the MVP schema spec."""
    spec = TRUTH_SCHEMA_SPECS.get(file_name)
    if not spec:
        return  # unknown file => no-op (for now)
    expected_ver, required = spec
    if not isinstance(doc, dict):
        raise SchemaError(f"{file_name}: expected object")
    ver = doc.get("schema_version")
    if not isinstance(ver, int):
        raise SchemaError(f"{file_name}: schema_version missing or not int")
    if ver != expected_ver:
        raise SchemaError(f"{file_name}: schema_version {ver} != {expected_ver}")
    for k in required:
        if k not in doc:
            raise SchemaError(f"{file_name}: missing key {k}")


def ensure_schema_version(file_name: str, doc: Any) -> Any:
    """Best-effort upgrader: inject schema_version if missing (does not migrate)."""
    spec = TRUTH_SCHEMA_SPECS.get(file_name)
    if not spec or not isinstance(doc, dict):
        return doc
    expected_ver, _ = spec
    if "schema_version" not in doc:
        doc = dict(doc)
        doc["schema_version"] = expected_ver
    return doc
