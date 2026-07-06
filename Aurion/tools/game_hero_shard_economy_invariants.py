"""Hero shard economy invariants proof.

Scope: deterministic, offline work_root proof.

This tool validates that the hero shard loop (salvage -> mint shards, recipe -> burn shards -> mint item)
obeys contract-driven yields and that totals are conserved under the assumption that the only shard
mint source is salvage and the only burn sink is shard recipe.
"""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Optional

from aurion_core.canonical_json import canonical_dumps


SCHEMA: Final[str] = "game_hero_shard_economy_invariants_v1"


@dataclass(frozen=True)
class _Totals:
    minted_by_token: dict[str, int]
    burned_by_token: dict[str, int]
    salvaged_items_count: int
    crafted_items_count: int


def _as_int(v: Any) -> int:
    if isinstance(v, bool):
        raise ValueError("BOOL_NOT_INT")
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip() != "":
        return int(v)
    return int(v or 0)


def _load_json(p: Path) -> dict[str, Any]:
    return json.loads(p.read_text(encoding="utf-8"))


def _read_contract(work_root: Path) -> dict[str, Any]:
    # Contract lives in repo under game/contracts; work_root has no repo files.
    # We resolve via this file's location (repo root) at runtime.
    repo_root = Path(__file__).resolve().parents[1]
    p = repo_root / "game" / "contracts" / "game_gear_law_contract_v1.json"
    doc = _load_json(p)
    if str(doc.get("schema") or "") != "game_gear_law_contract_v1":
        raise ValueError("GEAR_LAW_CONTRACT_SCHEMA_MISMATCH")
    return doc


def _iter_reports_dir(work_root: Path) -> list[Path]:
    rep_dir = work_root / "reports"
    if not rep_dir.exists():
        return []
    return sorted([p for p in rep_dir.glob("*.json") if p.is_file()], key=lambda p: p.name)


def _compute_totals(work_root: Path, *, contract: dict[str, Any]) -> tuple[_Totals, list[dict[str, Any]]]:
    violations: list[dict[str, Any]] = []

    hero_rules = contract.get("hero_gear_rules", {})
    salvage_token_by_rarity = hero_rules.get("salvage_yield_map")
    salvage_amount_by_rarity = hero_rules.get("salvage_yield_amount_by_rarity") or {}
    if not isinstance(salvage_token_by_rarity, dict) or not salvage_token_by_rarity:
        raise ValueError("GEAR_LAW_CONTRACT_MISSING_SALVAGE_YIELD_MAP")

    shard_recipe = contract.get("shard_recipe")
    if not isinstance(shard_recipe, dict):
        raise ValueError("GEAR_LAW_CONTRACT_MISSING_SHARD_RECIPE")
    shards_required = shard_recipe.get("shards_required_by_token")
    if not isinstance(shards_required, dict) or not shards_required:
        raise ValueError("GEAR_LAW_CONTRACT_MISSING_SHARDS_REQUIRED_BY_TOKEN")

    minted_by_token: dict[str, int] = {}
    burned_by_token: dict[str, int] = {}
    salvaged_items_count = 0
    crafted_items_count = 0

    for p in _iter_reports_dir(work_root):
        doc = _load_json(p)
        schema = str(doc.get("schema") or "")

        if schema == "salvage_report_v1" and p.name.startswith("salvage_"):
            salvaged_items_count += 1
            rarity = str(doc.get("rarity") or doc.get("item_rarity") or "")
            if not rarity:
                rarity = str(((doc.get("source_item") or {}) if isinstance(doc.get("source_item"), dict) else {}).get("rarity") or "")
            token = str(doc.get("rarity_token") or "")

            # v307+ uses "rarity_shards" as a dict of {token: qty}
            rarity_shards = doc.get("rarity_shards")
            if isinstance(rarity_shards, dict):
                qty = _as_int(rarity_shards.get(token))
            else:
                qty = _as_int(rarity_shards)

            expected_token = str(salvage_token_by_rarity.get(rarity) or "")
            expected_qty = _as_int(salvage_amount_by_rarity.get(rarity) or 1)

            if not expected_token:
                violations.append(
                    {
                        "code": "salvage_rarity_not_in_contract",
                        "report": p.name,
                        "rarity": rarity,
                        "token": token,
                    }
                )
            elif token != expected_token:
                violations.append(
                    {
                        "code": "salvage_token_mismatch",
                        "report": p.name,
                        "rarity": rarity,
                        "expected": expected_token,
                        "got": token,
                    }
                )
            elif qty != expected_qty:
                violations.append(
                    {
                        "code": "salvage_yield_mismatch",
                        "report": p.name,
                        "rarity": rarity,
                        "token": token,
                        "expected": expected_qty,
                        "got": qty,
                    }
                )
            minted_by_token[token] = minted_by_token.get(token, 0) + qty

        if schema == "hero_shard_recipe_report_v1" and p.name.startswith("hero_shard_recipe_"):
            crafted_items_count += 1
            burned = doc.get("burned")
            if not isinstance(burned, dict):
                violations.append({"code": "recipe_missing_burned", "report": p.name})
                continue
            token = str(burned.get("token") or "")
            qty = _as_int(burned.get("qty"))
            expected_qty = _as_int(shards_required.get(token))
            if expected_qty <= 0:
                violations.append(
                    {
                        "code": "recipe_token_not_in_contract",
                        "report": p.name,
                        "token": token,
                        "qty": qty,
                    }
                )
            elif qty != expected_qty:
                violations.append(
                    {
                        "code": "recipe_burn_mismatch",
                        "report": p.name,
                        "token": token,
                        "expected": expected_qty,
                        "got": qty,
                    }
                )
            burned_by_token[token] = burned_by_token.get(token, 0) + qty

    # Basic conservation (only if tokens appear).
    for token, burned_total in sorted(burned_by_token.items(), key=lambda kv: kv[0]):
        minted_total = minted_by_token.get(token, 0)
        if burned_total > minted_total:
            violations.append(
                {
                    "code": "burn_exceeds_mint",
                    "token": token,
                    "minted": minted_total,
                    "burned": burned_total,
                }
            )

    return (
        _Totals(
            minted_by_token=dict(sorted(minted_by_token.items(), key=lambda kv: kv[0])),
            burned_by_token=dict(sorted(burned_by_token.items(), key=lambda kv: kv[0])),
            salvaged_items_count=salvaged_items_count,
            crafted_items_count=crafted_items_count,
        ),
        violations,
    )


def _check_hero_states(work_root: Path) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    heroes_path = work_root / "heroes.json"
    if not heroes_path.exists():
        return [{"code": "missing_heroes_json"}]
    heroes_doc = _load_json(heroes_path)
    items = heroes_doc.get("items")
    if not isinstance(items, list):
        return [{"code": "heroes_json_items_not_list"}]
    for h in items:
        if not isinstance(h, dict):
            continue
        hid = str(h.get("hero_id") or "")
        rs = h.get("rarity_shards")
        if rs is None:
            continue
        if not isinstance(rs, dict):
            violations.append({"code": "hero_rarity_shards_not_dict", "hero_id": hid})
            continue
        for token, v in sorted(rs.items(), key=lambda kv: str(kv[0])):
            try:
                n = _as_int(v)
            # Avoid catching the base Exception type in ops/tools scope.
            # We only expect conversion errors when parsing shard quantities.
            except (ValueError, TypeError) as e:
                violations.append(
                    {
                        "code": "hero_rarity_shards_non_int",
                        "hero_id": hid,
                        "token": str(token),
                        "detail": str(e),
                    }
                )
                continue
            if n < 0:
                violations.append(
                    {
                        "code": "negative_hero_shards",
                        "hero_id": hid,
                        "token": str(token),
                        "value": n,
                    }
                )
    return violations


def export_game_hero_shard_economy_invariants(*, repo_root: Optional[Path] = None, work_root: Path) -> Path:
    _ = repo_root
    work_root = Path(work_root)
    contract = _read_contract(work_root)

    # Ship/scoreboard runs on a clean work_root that may not contain a full
    # game scenario state (e.g., no heroes.json). To keep this proof
    # meaningful and deterministic in ship mode, we generate a tiny isolated
    # scenario under the work_root and compute invariants against that.
    analysis_root = work_root
    if not (analysis_root / "heroes.json").exists():
        scenario_root = work_root / "_scenario_hero_shard_economy"
        # deterministic reset
        if scenario_root.exists():
            shutil.rmtree(scenario_root)
        scenario_root.mkdir(parents=True, exist_ok=True)

        # Local imports to avoid polluting module import graph.
        from game.mvp.tick_runner import init_workdir, run_tick
        from game.client_writer import write_command

        init_workdir(str(scenario_root), seed=1, season_length_ticks=30)
        (scenario_root / "contract.json").write_text("{}", encoding="utf-8")

        write_command(str(scenario_root), "tg_1", "FOUND_VILLAGE", {}, client_request_id="seed_v")
        write_command(str(scenario_root), "tg_1", "HERO_CREATE", {"class": "warrior"}, client_request_id="h0")
        run_tick(str(scenario_root), contract_path=str(scenario_root / "contract.json"))

        heroes_doc = json.loads((scenario_root / "heroes.json").read_text(encoding="utf-8"))
        hero = next(x for x in (heroes_doc.get("items") or []) if x.get("owner_id") == "tg_1")
        hero_id = str(hero.get("hero_id") or "")
        if not hero_id:
            raise RuntimeError("hero_shard_economy_scenario_missing_hero_id")

        # Seed hero inventory with multiple common items so we get enough
        # shards to craft once (contract default is typically 10 shards).
        inv = hero.setdefault("inventory", [])
        for i in range(6):
            inv.append(
                {
                    "item_id": f"eq_s{i}",
                    "type": "equipment",
                    "key": "helmet_common",
                    "rarity": "common",
                    "qty": 1,
                }
            )
        (scenario_root / "heroes.json").write_text(json.dumps(heroes_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

        # Salvage all items in one tick so we have shards.
        for i in range(6):
            write_command(
                str(scenario_root),
                "tg_1",
                "SALVAGE_ITEM",
                {"hero_id": hero_id, "item_id": f"eq_s{i}"},
                client_request_id=f"s{i}",
            )
        run_tick(str(scenario_root), contract_path=str(scenario_root / "contract.json"))

        # Craft once from shards.
        write_command(
            str(scenario_root),
            "tg_1",
            "CRAFT_HERO_GEAR_FROM_SHARDS",
            {"hero_id": hero_id, "rarity": "common"},
            client_request_id="r0",
        )
        run_tick(str(scenario_root), contract_path=str(scenario_root / "contract.json"))

        analysis_root = scenario_root

    totals, viol = _compute_totals(analysis_root, contract=contract)
    viol.extend(_check_hero_states(analysis_root))

    out_doc: dict[str, Any] = {
        "schema": SCHEMA,
        "ok": len(viol) == 0,
        "violations": viol,
        "computed_totals": {
            "minted_shards_by_token": totals.minted_by_token,
            "burned_shards_by_token": totals.burned_by_token,
            "salvaged_items_count": totals.salvaged_items_count,
            "crafted_items_count": totals.crafted_items_count,
        },
    }

    out_path = work_root / "reports" / "game_hero_shard_economy_invariants.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(canonical_dumps(out_doc) + "\n", encoding="utf-8")
    return out_path


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-root", required=True)
    args = ap.parse_args(argv)
    export_game_hero_shard_economy_invariants(work_root=Path(args.work_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
