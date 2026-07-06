from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError):
        return None


def _sha256_text(s: str) -> str:
    h = hashlib.sha256()
    h.update(s.encode("utf-8"))
    return h.hexdigest()


def _load_law(repo_root: Path) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    violations: List[Dict[str, Any]] = []
    try:
        from game.gear.gear_law import load_game_law_registry, load_gear_law_contract

        _ = load_game_law_registry(repo_root=repo_root)
        law = load_gear_law_contract(repo_root=repo_root)
        if not isinstance(law, dict):
            violations.append({"code": "gear_law_not_dict"})
            return None, violations
        return law, violations
    except (AssertionError,) as e:
        violations.append({"code": "gear_law_load_failed", "reason": str(e)})
        return None, violations


def _allowed_rarity_tokens(law: Dict[str, Any]) -> List[str]:
    toks = law.get("hero_shard_token_order")
    if not isinstance(toks, list):
        return []
    out: List[str] = []
    for t in toks:
        if isinstance(t, str) and t:
            out.append(t)
    return out


def _is_nonneg_int(v: Any) -> bool:
    return isinstance(v, int) and v >= 0


def _validate_hero_shards(*, hero: Dict[str, Any], allowed_tokens: List[str]) -> List[Dict[str, Any]]:
    violations: List[Dict[str, Any]] = []
    hid = str(hero.get("hero_id") or "")

    rs = hero.get("rarity_shards")
    if rs is None:
        return violations
    if not isinstance(rs, dict):
        violations.append({"code": "rarity_shards_not_dict", "hero_id": hid})
        return violations

    for k, v in sorted(rs.items(), key=lambda kv: str(kv[0])):
        kk = str(k)
        if kk not in allowed_tokens:
            violations.append({"code": "rarity_shards_unknown_token", "hero_id": hid, "token": kk})
        if not _is_nonneg_int(v):
            violations.append({"code": "rarity_shards_bad_value", "hero_id": hid, "token": kk, "value": v})

    # Back-compat mirror must match for the allowed tokens.
    shards = hero.get("shards")
    if isinstance(shards, dict):
        for tok in allowed_tokens:
            a = int(rs.get(tok) or 0)
            b = int(shards.get(tok) or 0)
            if a != b:
                violations.append({"code": "rarity_shards_mirror_mismatch", "hero_id": hid, "token": tok, "rarity": a, "shards": b})

    return violations


def _validate_recipe_report(*, path: Path, law: Dict[str, Any]) -> List[Dict[str, Any]]:
    violations: List[Dict[str, Any]] = []
    obj = _read_json(path)
    if not isinstance(obj, dict):
        return [{"code": "recipe_report_unreadable", "file": path.name}]
    if str(obj.get("schema") or "") != "hero_shard_recipe_report_v1":
        return [{"code": "recipe_report_bad_schema", "file": path.name}]

    burned = obj.get("burned")
    minted = obj.get("minted")
    if not isinstance(burned, dict) or not isinstance(minted, dict):
        return [{"code": "recipe_report_missing_sections", "file": path.name}]

    need = 0
    sr = law.get("shard_recipe")
    if isinstance(sr, dict) and isinstance(sr.get("shards_required"), int):
        need = int(sr.get("shards_required"))
    if need <= 0:
        return [{"code": "recipe_report_contract_bad_need", "file": path.name}]

    bq = burned.get("qty")
    if not isinstance(bq, int) or int(bq) != need:
        violations.append({"code": "recipe_report_burn_qty_mismatch", "file": path.name, "qty": bq, "need": need})

    # Minted must include rng_stats + stable hash if present.
    rng_stats = minted.get("rng_stats")
    if not isinstance(rng_stats, dict):
        violations.append({"code": "recipe_report_missing_rng_stats", "file": path.name})

    # Filename contains item id.
    fn = path.stem
    if fn.startswith("hero_shard_recipe_"):
        exp = fn[len("hero_shard_recipe_") :]
        mid = str(minted.get("item_id") or "")
        if exp and mid and exp != mid:
            violations.append({"code": "recipe_report_item_id_filename_mismatch", "file": path.name, "filename": exp, "minted": mid})

    return violations


def export_game_hero_economy_invariants(*, repo_root: Path, work_root: Path) -> None:
    violations: List[Dict[str, Any]] = []
    checks_total = 0

    law, law_viol = _load_law(repo_root)
    violations.extend(law_viol)
    checks_total += 1

    allowed_tokens: List[str] = []
    if isinstance(law, dict):
        allowed_tokens = _allowed_rarity_tokens(law)
        if len(allowed_tokens) == 0:
            violations.append({"code": "hero_shard_token_order_empty"})
        checks_total += 1
    else:
        allowed_tokens = []

    # On a clean work_root (bootstrap), there may be no heroes yet.
    # That must NOT fail invariants (fail-closed applies to violations in existing data,
    # not to absence of gameplay state).
    heroes_p = work_root / "heroes.json"
    if not heroes_p.exists():
        checks_total += 1
    else:
        heroes = _read_json(heroes_p)
        if not isinstance(heroes, dict) or not isinstance(heroes.get("items"), list):
            violations.append({"code": "heroes_invalid"})
        else:
            for hero in heroes.get("items") or []:
                if not isinstance(hero, dict):
                    continue
                checks_total += 1
                violations.extend(_validate_hero_shards(hero=hero, allowed_tokens=allowed_tokens))

    # Validate recipe reports (structure + contract consistency).
    reports_dir = work_root / "reports"
    if reports_dir.exists() and reports_dir.is_dir() and isinstance(law, dict):
        for p in sorted(reports_dir.glob("hero_shard_recipe_*.json"), key=lambda x: x.name):
            checks_total += 1
            violations.extend(_validate_recipe_report(path=p, law=law))

    ok = len(violations) == 0
    rep = {
        "schema": "game_hero_economy_invariants_v1",
        "ok": bool(ok),
        "checks_total": int(checks_total),
        "violations_total": int(len(violations)),
        "violations": list(violations),
    }

    out_p = work_root / "reports" / "game_hero_economy_invariants.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(canonical_dumps(rep), encoding="utf-8")


def _parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Export hero economy invariants")
    ap.add_argument("--work-root", required=True)
    return ap.parse_args()


def main() -> int:
    args = _parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    work_root = Path(str(args.work_root))
    export_game_hero_economy_invariants(repo_root=repo_root, work_root=work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
