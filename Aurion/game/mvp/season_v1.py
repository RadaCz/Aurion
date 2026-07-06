"""Season v1 export + hall of fame (offline-friendly, file-based).

This module does NOT rotate seasons (tick_runner does that).
It computes season standings and writes deterministic exports that can be used
for public beta operations (season end ritual).

Goals:
  - alliance-level victory condition (MVP)
  - seasonal score breakdown
  - hall_of_fame.json append-only (bounded)

No DB, no wall-clock, deterministic JSON output.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aurion_core.canonical_json import canonical_dumps
from game.mvp.ledger import append_entry as append_ledger_entry


@dataclass
class SeasonError(Exception):
    code: str
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}" if self.detail else self.code


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _sum_amount_dict(d: Any) -> int:
    if not isinstance(d, dict):
        return 0
    total = 0
    for _k, _v in sorted(d.items()):
        try:
            total += int(_v or 0)
        except (ValueError, TypeError):
            total += 0
    return int(total)


def _market_metrics_from_journals(workdir: str) -> Dict[str, Any]:
    """Compute market metrics without mutating TRUTH.

    IMPORTANT: This reads only append-only logs (trade_events.jsonl, ledger.jsonl,
    ops/item_market_journal.jsonl, wallet_ledger.jsonl) and is therefore safe for
    golden baseline state hashes.
    """
    wd = Path(workdir)

    # Resource market volume from TRADE_ACCEPT_REQUEST payload (has give/get).
    resource_market_volume = 0
    trader_volume: Dict[str, int] = {}
    trade_events = wd / "trade_events.jsonl"
    if trade_events.exists():
        for ln in trade_events.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                raise AssertionError("SEASON_V1_EVENT_PARSE_FAILED") from e
            if not isinstance(ev, dict):
                continue
            if str(ev.get("type") or "") != "TRADE_ACCEPT_REQUEST":
                continue
            v = _sum_amount_dict(ev.get("give")) + _sum_amount_dict(ev.get("get"))
            resource_market_volume += int(v)
            pid = str(ev.get("player_id") or ev.get("owner_id") or "")
            if pid:
                trader_volume[pid] = int(trader_volume.get(pid) or 0) + int(v)

    # Resource market fees/sinks from ledger.jsonl reasons.
    resource_market_fee_total = 0
    sink_by_actor: Dict[str, int] = {}
    ledger = wd / "ledger.jsonl"
    if ledger.exists():
        for ln in ledger.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                raise AssertionError("SEASON_V1_EVENT_PARSE_FAILED") from e
            if not isinstance(ev, dict):
                continue
            r = str(ev.get("reason") or "")
            if r in ("market_listing_fee", "market_accept_fee"):
                fee = int(_sum_amount_dict(ev.get("amount")))
                resource_market_fee_total += int(fee)
                actor = str(ev.get("from") or "")
                if actor:
                    sink_by_actor[actor] = int(sink_by_actor.get(actor) or 0) + int(fee)

    # Item market volume from ops journal.
    item_market_trade_count = 0
    item_market_item_volume = 0
    item_journal = wd / "ops" / "item_market_journal.jsonl"
    if item_journal.exists():
        for ln in item_journal.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                raise AssertionError("SEASON_V1_EVENT_PARSE_FAILED") from e
            if not isinstance(ev, dict):
                continue
            if str(ev.get("type") or "") != "ITEM_TRADE_COMMIT":
                continue
            item_market_trade_count += 1
            # Commit entries in this build do not carry give/want; estimate volume via offer snapshot when present.
            # Back-compat: keep volume as trade_count if detailed volume is unavailable.
            item_market_item_volume += 1

    # Premium settlement + premium fee totals from wallet ledger.
    premium_volume_total = 0
    premium_fee_total = 0
    premium_by_actor: Dict[str, int] = {}
    wledger = wd / "wallet_ledger.jsonl"
    if wledger.exists():
        for ln in wledger.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                raise AssertionError("SEASON_V1_EVENT_PARSE_FAILED") from e
            if not isinstance(ev, dict):
                continue
            reason = str(ev.get("reason") or "")
            amt = _sum_amount_dict(ev.get("amount"))
            if reason == "item_market_settlement":
                premium_volume_total += int(amt)
                actor = str(ev.get("from") or "")
                if actor:
                    premium_by_actor[actor] = int(premium_by_actor.get(actor) or 0) + int(amt)
            elif reason == "item_market_fee":
                premium_fee_total += int(amt)
                actor = str(ev.get("from") or "")
                if actor:
                    sink_by_actor[actor] = int(sink_by_actor.get(actor) or 0) + int(amt)

    market_sunk_total = int(resource_market_fee_total) + int(premium_fee_total)

    # Dungeon key metrics (mint/spend/trade) from OPS audit.
    keys_minted_total: Dict[str, int] = {}
    keys_spent_total: Dict[str, int] = {}
    keys_traded_total: Dict[str, int] = {}
    keys_audit = wd / "ops" / "keys_audit.jsonl"
    if keys_audit.exists():
        for ln in keys_audit.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            try:
                ev = json.loads(ln)
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                raise AssertionError("SEASON_V1_EVENT_PARSE_FAILED") from e
            if not isinstance(ev, dict):
                continue
            et = str(ev.get("type") or "")
            items = ev.get("items")
            if not isinstance(items, dict):
                continue
            tgt = None
            if et == "KEY_MINTED":
                tgt = keys_minted_total
            elif et == "KEY_SPENT":
                tgt = keys_spent_total
            elif et == "KEY_TRADED":
                tgt = keys_traded_total
            if tgt is None:
                continue
            for iid, qty in sorted(items.items(), key=lambda it: str(it[0])):
                if not str(iid).startswith("key/dungeon_t"):
                    continue
                try:
                    q = int(qty or 0)
                except (ValueError, TypeError):
                    q = 0
                if q <= 0:
                    continue
                tgt[str(iid)] = int(tgt.get(str(iid)) or 0) + int(q)

    # Key metrics by tier (derived from keys_*_total).
    def _key_tier(iid: str) -> str:
        s = str(iid or "")
        if not s.startswith("key/dungeon_t"):
            return ""
        t = s.split("key/dungeon_t", 1)[1]
        t = "".join([ch for ch in t if ch.isdigit()])
        return t

    def _acc_by_tier(src: Dict[str, int]) -> Dict[str, int]:
        out2: Dict[str, int] = {}
        for iid2, q2 in sorted(src.items(), key=lambda it: str(it[0])):
            tier = _key_tier(str(iid2))
            if not tier:
                continue
            out2[str(tier)] = int(out2.get(str(tier)) or 0) + int(q2)
        return out2

    keys_minted_by_tier = _acc_by_tier(keys_minted_total)
    keys_spent_by_tier = _acc_by_tier(keys_spent_total)
    keys_traded_by_tier = _acc_by_tier(keys_traded_total)

    # Premium balances snapshot (ledger-projected, read-only).
    premium_supply_total = 0
    premium_top_holders: List[Dict[str, Any]] = []
    try:
        from game.mvp.wallet import compute_wallet_balances
        from game.mvp.world_config import load_world_config
        cfg = load_world_config(str(wd))
        wallet_cfg = cfg.get("wallet") if isinstance(cfg, dict) else {}
        sink_accounts = wallet_cfg.get("sink_accounts") if isinstance(wallet_cfg, dict) else []
        sink_set = {str(a) for a in sink_accounts if isinstance(a, str)}
        if not sink_set:
            sink_set = {"sink"}

        bals = compute_wallet_balances(str(wd))
        cur = "premium"
        # Normalize and compute total supply excluding sink and excluding negative balances.
        by_actor: Dict[str, int] = {}
        for actor, curmap in bals.items():
            if not isinstance(curmap, dict):
                continue
            if str(actor) in sink_set:
                continue
            try:
                v = int(curmap.get(cur) or 0)
            except (ValueError, TypeError):
                v = 0
            if v != 0:
                by_actor[str(actor)] = int(v)
        # Supply is sum of positive balances only.
        for v in by_actor.values():
            if int(v) > 0:
                premium_supply_total += int(v)
        premium_top_holders = [
            {"actor": a, "balance": int(v)}
            for a, v in sorted(by_actor.items(), key=lambda kv: (-int(kv[1]), str(kv[0])))[:10]
        ]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError):
        premium_supply_total = 0
        premium_top_holders = []

    # Leaderboards (bounded, deterministic).
    def _norm_actor(a: str) -> str:
        a = str(a or "")
        if a.startswith("player:"):
            return a.split(":", 1)[1]
        return a

    top_traders = sorted(
        [(str(k), int(v)) for k, v in trader_volume.items()],
        key=lambda kv: (-int(kv[1]), str(kv[0])),
    )[:10]
    top_premium = sorted(
        [(str(_norm_actor(k)), int(v)) for k, v in premium_by_actor.items()],
        key=lambda kv: (-int(kv[1]), str(kv[0])),
    )[:10]
    top_sinks = sorted(
        [(str(_norm_actor(k)), int(v)) for k, v in sink_by_actor.items()],
        key=lambda kv: (-int(kv[1]), str(kv[0])),
    )[:10]

    return {
        "resource_market_volume": int(resource_market_volume),
        "resource_market_fee_total": int(resource_market_fee_total),
        "item_market_trade_count": int(item_market_trade_count),
        "item_market_item_volume": int(item_market_item_volume),
        "premium_volume_total": int(premium_volume_total),
        "premium_fee_total": int(premium_fee_total),
        "market_sunk_total": int(market_sunk_total),
        "keys_minted_total": dict(keys_minted_total),
        "keys_spent_total": dict(keys_spent_total),
        "keys_traded_total": dict(keys_traded_total),
        "keys_minted_by_tier": dict(keys_minted_by_tier),
        "keys_spent_by_tier": dict(keys_spent_by_tier),
        "keys_traded_by_tier": dict(keys_traded_by_tier),
        "premium_supply_total": int(premium_supply_total),
        "premium_top_holders": list(premium_top_holders),
        "top_traders": [{"actor": a, "volume": v} for a, v in top_traders],
        "top_premium_traders": [{"actor": a, "volume": v} for a, v in top_premium],
        "top_sinks": [{"actor": a, "amount": v} for a, v in top_sinks],
    }


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    # Cross-OS determinism: enforce LF newlines in text-mode writes.
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(canonical_dumps(obj) + "\n")
    tmp.replace(p)


def _load_world(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "world.json", {"schema": "world_v0", "tick": 0, "season": {"season_id": "S1"}})


def _load_players(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "players.json", {"schema": "players_v0", "players": {}})


def _load_villages(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "villages.json", {"schema": "villages_v0", "villages": {}})


def _load_player_stats(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "player_stats.json", {"schema": "player_stats_v0", "players": {}})


def _load_alliances(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "alliances.json", {"schema": "alliances_v0", "alliances": {}, "member_of": {}})


def _load_season_state(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "season_state.json", {"schema": "season_state_v1", "winners": []})


def _load_season_ruleset(workdir: str) -> Dict[str, Any]:
    return _read_json(Path(workdir) / "season_ruleset.json", {"schema": "season_ruleset_v1", "reward_params": []})


def _build_sum_for_player(villages_doc: Dict[str, Any], player_id: str) -> int:
    vmap = villages_doc.get("villages") if isinstance(villages_doc, dict) else {}
    if not isinstance(vmap, dict):
        return 0
    s = 0
    for _vid, v in vmap.items():
        if not isinstance(v, dict):
            continue
        if str(v.get("owner_id") or "") != str(player_id):
            continue
        b = v.get("buildings") or {}
        if isinstance(b, dict):
            for _k, lv in b.items():
                try:
                    s += int(lv)
                except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                    raise AssertionError("SEASON_V1_SCORE_PARSE_FAILED") from e
    return int(s)


def compute_scores(workdir: str) -> Dict[str, Any]:
    """Compute season score breakdown for players and alliances."""
    world = _load_world(workdir)
    players = _load_players(workdir)
    villages = _load_villages(workdir)
    stats = _load_player_stats(workdir)
    alliances = _load_alliances(workdir)

    season_id = str((world.get("season") or {}).get("season_id") or "S1")
    tick = int(world.get("tick") or 0)

    pmap = players.get("players") if isinstance(players, dict) else {}
    if not isinstance(pmap, dict):
        pmap = {}
    smap = stats.get("players") if isinstance(stats, dict) else {}
    if not isinstance(smap, dict):
        smap = {}

    # Player score: score_total = loot_total + wins_total + build_sum + score_bonus
    items: List[Dict[str, Any]] = []
    for pid, p in sorted(pmap.items()):
        if not isinstance(p, dict):
            continue
        st = smap.get(pid) if isinstance(smap.get(pid), dict) else {}
        loot_total = int(st.get("total_loot") or 0)
        wins_total = int(st.get("wins") or 0)
        build_sum = _build_sum_for_player(villages, pid)
        score_bonus = 0
        try:
            score_bonus = int(p.get("score_bonus") or 0)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            score_bonus = 0
        score_total = int(loot_total + wins_total + build_sum + score_bonus)
        items.append({
            "player_id": pid,
            "name": p.get("name"),
            "score_total": score_total,
            "loot_total": loot_total,
            "wins_total": wins_total,
            "build_sum": build_sum,
            "score_bonus": score_bonus,
        })

    # Alliance scores: sum of member score_total
    amap = alliances.get("alliances") if isinstance(alliances, dict) else {}
    if not isinstance(amap, dict):
        amap = {}

    aitems: List[Dict[str, Any]] = []
    p_by_id = {it["player_id"]: it for it in items}
    for tag, a in sorted(amap.items()):
        if not isinstance(a, dict):
            continue
        mem = a.get("members") if isinstance(a.get("members"), list) else []
        members = sorted([str(x) for x in mem if str(x)])
        total = 0
        for pid in members:
            total += int((p_by_id.get(pid) or {}).get("score_total") or 0)
        aitems.append({
            "tag": str(tag),
            "name": a.get("name"),
            "score_total": int(total),
            "members": members,
        })

    top_players = sorted(items, key=lambda x: (-int(x.get("score_total") or 0), str(x.get("player_id") or "")))[:10]
    top_alliances = sorted(aitems, key=lambda x: (-int(x.get("score_total") or 0), str(x.get("tag") or "")))[:10]

    return {
        "schema": "season_scores_v1",
        "season_id": season_id,
        "tick": tick,
        "top_players": top_players,
        "top_alliances": top_alliances,
        "players": items,
        "alliances": aitems,
    }


def determine_winner(scores: Dict[str, Any], *, mode: str, target_score: int) -> Dict[str, Any]:
    mode = str(mode or "alliance_score")
    target = int(target_score or 0)

    if mode == "dominance_points":
        # Winner will be computed later in write_season_end_export because it needs
        # world/season dominance metrics (SSOT) rather than computed scores.
        return {"mode": mode, "winner": None, "reached_target": False, "target_score": target}

    if mode == "conquest_tiles":
        # Winner will be computed later in write_season_end_export because it needs
        # conquest metrics (SSOT/reports) rather than computed scores.
        return {"mode": mode, "winner": None, "reached_target": False, "target_score": target}

    if mode in ("conquest_tiles_alliance", "season_points_alliance"):
        # Winner will be computed later in write_season_end_export because it needs
        # SSOT metrics derived from conquest/war progress.
        return {"mode": mode, "winner": None, "reached_target": False, "target_score": target}

    if mode == "player_score":
        top = (scores.get("top_players") or [])
        if isinstance(top, list) and top:
            w = top[0]
            ok = int(w.get("score_total") or 0) >= target if target > 0 else True
            return {"mode": mode, "winner": {"player_id": w.get("player_id"), "name": w.get("name"), "score_total": w.get("score_total")}, "reached_target": ok, "target_score": target}
        return {"mode": mode, "winner": None, "reached_target": False, "target_score": target}

    # default: alliance_score
    topa = (scores.get("top_alliances") or [])
    if isinstance(topa, list) and topa:
        w = topa[0]
        ok = int(w.get("score_total") or 0) >= target if target > 0 else True
        return {"mode": mode, "winner": {"tag": w.get("tag"), "name": w.get("name"), "score_total": w.get("score_total")}, "reached_target": ok, "target_score": target}
    return {"mode": mode, "winner": None, "reached_target": False, "target_score": target}


def write_season_end_export(workdir: str) -> Dict[str, Any]:
    """Write season end export + update hall_of_fame.json (bounded)."""
    wd = Path(workdir)
    world = _load_world(workdir)
    season_id = str((world.get("season") or {}).get("season_id") or "S1")
    tick = int(world.get("tick") or 0)

    # Load world config if present (optional)
    cfg = _read_json(wd / "world_config.json", {})
    season_cfg = cfg.get("season") if isinstance(cfg, dict) else {}
    victory = season_cfg.get("victory") if isinstance(season_cfg, dict) else {}
    mode = str((victory or {}).get("mode") or "alliance_score")
    target_score = int((victory or {}).get("target_score") or 0)
    hof_keep = int((season_cfg or {}).get("hall_of_fame_keep") or 50)
    if hof_keep <= 0:
        hof_keep = 50

    scores = compute_scores(workdir)
    winner = determine_winner(scores, mode=mode, target_score=target_score)
    rewards = season_cfg.get("rewards") if isinstance(season_cfg, dict) else None
    if not isinstance(rewards, list):
        rewards = []
    
    # Dominance metrics (kdo vyhrál a proč, top 1%)
    dominance_metrics = {}
    try:
        from game.mvp.season_dominance import compute_dominance_metrics
        dominance_metrics = compute_dominance_metrics(workdir)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("SEASON_V1_DOMINANCE_METRICS_FAILED") from e

    
    # Override victory winner when using dominance_points or conquest_tiles.
    def _as_nonneg_int(v: object) -> int:
        if isinstance(v, bool):
            return 0
        if isinstance(v, int):
            return int(v) if int(v) >= 0 else 0
        if isinstance(v, str):
            s = v.strip()
            if s.isdigit():
                return int(s)
        return 0

    mode_s = str(mode)

    if mode_s == "dominance_points":
        bb = dominance_metrics.get("dominance_breakdown") if isinstance(dominance_metrics, dict) else {}
        by_dp = bb.get("by_dominance_points") if isinstance(bb, dict) else []
        if isinstance(by_dp, list) and by_dp:
            top0 = by_dp[0] if isinstance(by_dp[0], dict) else None
            if isinstance(top0, dict):
                pts = _as_nonneg_int(top0.get("score"))
                ts = _as_nonneg_int(target_score)
                ok = pts >= ts if ts > 0 else True
                winner = {
                    "mode": "dominance_points",
                    "winner": {"player_id": str(top0.get("player_id") or ""), "points": int(pts)},
                    "reached_target": bool(ok),
                    "target_score": int(ts),
                }

    if mode_s == "conquest_tiles":
        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        byp = st.get("tiles_captured_by_player") if isinstance(st.get("tiles_captured_by_player"), dict) else {}
        byp_norm = {str(k): _as_nonneg_int(v) for k, v in byp.items()} if isinstance(byp, dict) else {}
        top = sorted(byp_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))
        if top:
            pid, cnt = top[0]
            ts = _as_nonneg_int(target_score)
            ok = int(cnt) >= ts if ts > 0 else True
            winner = {
                "mode": "conquest_tiles",
                "winner": {"player_id": str(pid), "captures": int(cnt)},
                "reached_target": bool(ok),
                "target_score": int(ts),
            }

    if mode_s == "conquest_tiles_alliance":
        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        bya = st.get("tiles_captured_by_alliance") if isinstance(st.get("tiles_captured_by_alliance"), dict) else {}
        bya_norm = {str(k): _as_nonneg_int(v) for k, v in bya.items()} if isinstance(bya, dict) else {}
        topa = sorted(bya_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))
        if topa:
            tag, cnt = topa[0]
            ts = _as_nonneg_int(target_score)
            ok = int(cnt) >= ts if ts > 0 else True
            winner = {
                "mode": "conquest_tiles_alliance",
                "winner": {"tag": str(tag), "captures": int(cnt)},
                "reached_target": bool(ok),
                "target_score": int(ts),
            }

    if mode_s == "season_points_alliance":
        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        sp = st.get("season_points_by_alliance") if isinstance(st.get("season_points_by_alliance"), dict) else {}
        sp_norm = {str(k): _as_nonneg_int(v) for k, v in sp.items()} if isinstance(sp, dict) else {}
        topa = sorted(sp_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))
        if topa:
            tag, pts = topa[0]
            ts = _as_nonneg_int(target_score)
            ok = int(pts) >= ts if ts > 0 else True
            winner = {
                "mode": "season_points_alliance",
                "winner": {"tag": str(tag), "points": int(pts)},
                "reached_target": bool(ok),
                "target_score": int(ts),
            }



    export = {
        "schema": "season_end_export_v1",
        "season_id": season_id,
        "end_tick": tick,
        "victory": winner,
        "rewards": rewards,
        "scores": {
            "top_alliances": scores.get("top_alliances"),
            "top_players": scores.get("top_players"),
        },
        "dominance": dominance_metrics,
        "proof": {
            "world_sha": None,
            "players_sha": None,
            "villages_sha": None,
        },
    }

    # Sprint I: optional season replay bundle (seed + commands)
    try:
        from game.mvp.why_feed_v1 import write_season_replay_bundle
        rb = write_season_replay_bundle(workdir, season_id=str(season_id), end_tick=int(tick))
        if rb:
            export["replay_bundle"] = {"schema": "season_replay_bundle_ref_v1", "path": str(rb)}
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("SEASON_REPLAY_BUNDLE_FAILED") from e


    # Sprint H: Economy balance sheet + inflation index (export-only; no TRUTH mutation).
    try:
        st0 = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        st0 = st0 if isinstance(st0, dict) else {}
        keys_minted = st0.get("keys_minted_total_by_tier") if isinstance(st0.get("keys_minted_total_by_tier"), dict) else {}
        keys_spent = st0.get("keys_spent_total_by_tier") if isinstance(st0.get("keys_spent_total_by_tier"), dict) else {}
        market_tax = int(st0.get("market_tax_collected_total") or 0)
        export["economy_balance_sheet_v1"] = {
            "schema": "economy_balance_sheet_v1",
            "keys_minted_total_by_tier": {k: int(keys_minted.get(k) or 0) for k in sorted(keys_minted.keys())} if isinstance(keys_minted, dict) else {},
            "keys_spent_total_by_tier": {k: int(keys_spent.get(k) or 0) for k in sorted(keys_spent.keys())} if isinstance(keys_spent, dict) else {},
            "market_tax_collected_total": int(market_tax),
        }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("SEASON_V1_ECONOMY_BALANCE_SHEET_FAILED") from e

    try:
        # inflation_index_v1: total_food per active player (integer-only)
        vdoc = _read_json(wd / "villages.json", {})
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        total_food = 0
        if isinstance(vmap, dict):
            for _vid, vv in sorted(vmap.items()):
                if not isinstance(vv, dict):
                    continue
                res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
                if isinstance(res, dict):
                    total_food += int(res.get("food") or 0)
        pdoc = _read_json(wd / "players.json", {})
        pmap = pdoc.get("players") if isinstance(pdoc, dict) else {}
        active_players = 0
        if isinstance(pmap, dict):
            for _pid, pp in sorted(pmap.items()):
                if not isinstance(pp, dict):
                    continue
                if str(pp.get("status") or "ACTIVE") == "ACTIVE":
                    active_players += 1
        denom_ap = int(active_players) if int(active_players) > 0 else 1
        export["inflation_index_v1"] = {
            "schema": "inflation_index_v1",
            "total_food": int(total_food),
            "active_players": int(active_players),
            "inflation_index": int(int(total_food) // denom_ap),
        }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("SEASON_V1_INFLATION_INDEX_FAILED") from e

    # Sprint H: Season rewards + reset policy (export-only).
    try:
        # Note: season_v1.py lives in repo; use repo-root relative load.
        rewards_cfg = _read_json(Path(__file__).resolve().parents[2] / "game" / "content" / "ux" / "season_rewards_v1.json", {})
        dom_titles = rewards_cfg.get("dominance_titles") if isinstance(rewards_cfg, dict) else {}
        dom_titles = dom_titles if isinstance(dom_titles, dict) else {}

        top10 = []
        try:
            dmap = dominance_metrics.get("points_by_player") if isinstance(dominance_metrics.get("points_by_player"), dict) else {}
            if isinstance(dmap, dict):
                items = [(str(pid), int(dmap.get(pid) or 0)) for pid in sorted(dmap.keys())]
                items = sorted(items, key=lambda t: (-int(t[1]), t[0]))
                top10 = [pid for (pid, _v) in items[:10]]
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
            top10 = []

        titles_by_player: Dict[str, str] = {}
        if len(top10) >= 1 and "rank_1" in dom_titles:
            titles_by_player[str(top10[0])] = str(dom_titles.get("rank_1") or "")
        if len(top10) >= 3 and "rank_2_3" in dom_titles:
            for pid in top10[1:3]:
                titles_by_player[str(pid)] = str(dom_titles.get("rank_2_3") or "")
        if len(top10) >= 4 and "rank_4_10" in dom_titles:
            for pid in top10[3:10]:
                titles_by_player[str(pid)] = str(dom_titles.get("rank_4_10") or "")

        export["rewards_v1"] = {
            "schema": "rewards_v1",
            "dominance_titles": {k: str(dom_titles.get(k) or "") for k in sorted(dom_titles.keys())},
            "titles_by_player": {k: str(titles_by_player.get(k) or "") for k in sorted(titles_by_player.keys())},
        }

        export["reset_policy_v1"] = {
            "schema": "reset_policy_v1",
            "resets": ["wars.json", "villages.json", "reports/", "replays/"],
            "preserves": ["players.json identities", "titles", "perks"],
        }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
        raise AssertionError("SEASON_V1_REWARDS_OR_RESET_POLICY_FAILED") from e


    # WORLD metrics (economy + conflict) from world.stats (tick-time aggregates).
    try:
        st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        trade_volume = int(st.get("trade_volume") or 0)
        item_trade_volume = int(st.get("item_trade_volume") or 0)
        sink_total = int(st.get("sink_total") or 0)
        premium_sink_total = int(st.get("premium_sink_total") or 0)
        wars = int(st.get("wars") or 0)
        losses_total = int(st.get("losses_total") or 0)
        raid_net = int(st.get("raid_net") or 0)
        treasury_inflow_total = int(st.get("treasury_inflow_total") or 0)
        treasury_outflow_total = int(st.get("treasury_outflow_total") or 0)
        tax_total = int(st.get("tax_total") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        trade_volume = item_trade_volume = sink_total = premium_sink_total = wars = losses_total = raid_net = 0
        treasury_inflow_total = treasury_outflow_total = tax_total = 0
    denom = int(trade_volume) if int(trade_volume) > 0 else 1
    sink_ratio_bp = int(int(sink_total) * 10000 // denom)
    # Inflation proxy: total resources present in the world at season end.
    # This is a proxy, not a claim of "minted" supply.
    total_resources = 0
    try:
        vmap2 = _read_json(wd / "villages.json", {}).get("villages")  # type: ignore[union-attr]
        if isinstance(vmap2, dict):
            for _vid, vv in sorted(vmap2.items()):
                if not isinstance(vv, dict):
                    continue
                res = vv.get("resources") if isinstance(vv.get("resources"), dict) else {}
                if not isinstance(res, dict):
                    continue
                total_resources += int(res.get("wood") or 0)
                total_resources += int(res.get("clay") or 0)
                total_resources += int(res.get("iron") or 0)
                total_resources += int(res.get("food") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        total_resources = 0
    per_tick = int(total_resources) * 1000 // (int(tick) + 1)  # scaled for readability

    # Unit composition top 10 (by power in militia_gear)
    unit_composition_top10 = []
    try:
        vmap3 = _read_json(wd / "villages.json", {}).get("villages")
        if isinstance(vmap3, dict):
            player_power: Dict[str, int] = {}
            for _vid, vv in sorted(vmap3.items()):
                if not isinstance(vv, dict):
                    continue
                owner_id = str(vv.get("owner_id", ""))
                if not owner_id:
                    continue
                militia_gear = vv.get("militia_gear") if isinstance(vv.get("militia_gear"), dict) else {}
                if not militia_gear:
                    continue
                # Load units_v1.json for power calculation
                repo_root = Path(__file__).resolve().parents[2]
                units_path = repo_root / "game" / "content" / "units" / "units_v1.json"
                if units_path.exists():
                    units_doc = json.loads(units_path.read_text(encoding="utf-8"))
                    if units_doc.get("schema") == "units_v1":
                        units_data = units_doc.get("units", {})
                        total_power = 0
                        for unitgear_id, count in sorted(militia_gear.items()):
                            if not isinstance(unitgear_id, str) or not isinstance(count, int) or count <= 0:
                                continue
                            for unit_id, unit_data in sorted(units_data.items()):
                                if isinstance(unit_data, dict) and str(unit_data.get("unitgear_id", "")) == unitgear_id:
                                    base_stats = unit_data.get("base_stats_milli", {})
                                    unit_power = int(base_stats.get("power", 0) or 0)
                                    total_power += unit_power * count
                                    break
                        player_power[owner_id] = int(player_power.get(owner_id, 0) or 0) + total_power
            # Sort by power descending, then by player_id (deterministic)
            unit_composition_top10 = [
                {"player_id": pid, "total_power": int(power)}
                for pid, power in sorted(player_power.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
            ]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        unit_composition_top10 = []
    
    # Unitgear crafted top 10 (from world.stats)
    unitgear_crafted_top10 = []
    try:
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        craft_stats: Dict[str, int] = {}
        for key, value in sorted(stats.items()):
            if isinstance(key, str) and key.startswith("craft_unitgear_") and key.endswith("_total"):
                unitgear_id = key.replace("craft_unitgear_", "").replace("_total", "").replace("_", "/")
                if unitgear_id.startswith("unitgear/"):
                    craft_stats[unitgear_id] = int(value or 0)
        # Sort by count descending, then by unitgear_id (deterministic)
        unitgear_crafted_top10 = [
            {"unitgear_id": ugid, "total_crafted": int(count)}
            for ugid, count in sorted(craft_stats.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
        ]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        unitgear_crafted_top10 = []
    
    # Unit losses top 10 (from world.stats.unit_losses_total)
    unit_losses_top10 = []
    try:
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        unit_losses_total = stats.get("unit_losses_total") if isinstance(stats.get("unit_losses_total"), dict) else {}
        if isinstance(unit_losses_total, dict):
            # Sort by losses descending, then by unit_id (deterministic)
            unit_losses_top10 = [
                {"unit_id": unit_id, "total_lost": int(losses)}
                for unit_id, losses in sorted(unit_losses_total.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
            ]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        unit_losses_top10 = []
    
    # Top traded items (from world.stats.top_traded_items_total)
    top_traded_items_top10 = []
    try:
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        top_total = stats.get("top_traded_items_total") if isinstance(stats.get("top_traded_items_total"), dict) else {}
        if isinstance(top_total, dict):
            top_traded_items_top10 = [
                {"item_key": str(item_key), "total_qty": int(qty)}
                for item_key, qty in sorted(top_total.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
            ]
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        top_traded_items_top10 = []


    export["metrics"] = {
        "schema": "season_metrics_v1",
        "trade_volume": int(trade_volume),
        "item_trade_volume": int(item_trade_volume),
        "sink_total": int(sink_total),
        "premium_sink_total": int(premium_sink_total),
        "sink_ratio_bp": int(sink_ratio_bp),
        "wars": int(wars),
        "losses_total": int(losses_total),
        "raid_net": int(raid_net),
        "tax_total": int(tax_total),
        "treasury_inflow_total": int(treasury_inflow_total),
        "treasury_outflow_total": int(treasury_outflow_total),
        "inflation_proxy_total_resources": int(total_resources),
        "inflation_proxy_per_tick_x1000": int(per_tick),
        "unit_composition_top10": unit_composition_top10,
        "unitgear_crafted_top10": unitgear_crafted_top10,
        "unit_losses_top10": unit_losses_top10,
        "top_traded_items_top10": top_traded_items_top10,
    }

    # Sprint G: global dominance points (optional; baseline-safe).
    try:
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        dp = stats.get("dominance_points_by_player") if isinstance(stats.get("dominance_points_by_player"), dict) else {}
        src = stats.get("dominance_sources_total") if isinstance(stats.get("dominance_sources_total"), dict) else {}
        if not isinstance(dp, dict):
            dp = {}
        if not isinstance(src, dict):
            src = {}
        # canonicalize
        dp_norm = {str(k): int(v or 0) for k, v in dp.items()}
        src_norm = {str(k): int(v or 0) for k, v in src.items()}
        top10 = [
            {"player_id": str(pid), "points": int(pts)}
            for pid, pts in sorted(dp_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
            if int(pts) > 0
        ]
        export["dominance"] = {
            "schema": "dominance_v1",
            "points_by_player": {k: int(v) for k, v in sorted(dp_norm.items())},
            "sources_total": {k: int(v) for k, v in sorted(src_norm.items())},
            "top10": top10,
        }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        export["dominance"] = {"schema": "dominance_v1", "points_by_player": {}, "sources_total": {}, "top10": []}

    # Conquest / capture_tile metrics (baseline-safe).
    try:
        stats = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        total_caps = int(stats.get("tiles_captured_total") or 0)
        by_player = stats.get("tiles_captured_by_player") if isinstance(stats.get("tiles_captured_by_player"), dict) else {}
        by_player_norm = {str(k): int(v or 0) for k, v in by_player.items()} if isinstance(by_player, dict) else {}

        # If SSOT not present, derive from reports/capture_*.json (bounded).
        if total_caps == 0 and not by_player_norm:
            rep_dir = wd / "reports"
            if rep_dir.exists():
                import json as _json
                caps = 0
                bp: Dict[str, int] = {}
                for p in sorted(rep_dir.glob("capture_*.json"))[:5000]:
                    try:
                        obj = _json.loads(p.read_text(encoding="utf-8"))
                    except (OSError, ValueError, TypeError, KeyError, _json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("CAPTURE_REPORT_MALFORMED") from e
                    if not isinstance(obj, dict):
                        raise AssertionError("CAPTURE_REPORT_NOT_OBJECT")
                    aid = str(obj.get("attacker_id") or "")
                    if not aid:
                        continue
                    caps += 1
                    bp[aid] = int(bp.get(aid) or 0) + 1
                total_caps = int(caps)
                by_player_norm = {str(k): int(v) for k, v in bp.items()}

        top10_caps = [
            {"player_id": str(pid), "captures": int(cnt)}
            for pid, cnt in sorted(by_player_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
            if int(cnt) > 0
        ]
        export["conquest"] = {
            "schema": "conquest_metrics_v1",
            "tiles_captured_total": int(total_caps),
            "tiles_captured_by_player": {k: int(v) for k, v in sorted(by_player_norm.items())},
            "top10_capturers": top10_caps,
        }
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        export["conquest"] = {"schema": "conquest_metrics_v1", "tiles_captured_total": 0, "tiles_captured_by_player": {}, "top10_capturers": []}


    # Village conquest (Travian moment): per-player (and optional per-alliance) counts.
    try:
        st2 = world.get("stats") if isinstance(world.get("stats"), dict) else {}
        total_vc = int(st2.get("villages_conquered_total") or 0)
        by_player_vc = st2.get("villages_conquered_by_player") if isinstance(st2.get("villages_conquered_by_player"), dict) else {}
        by_alliance_vc = st2.get("villages_conquered_by_alliance") if isinstance(st2.get("villages_conquered_by_alliance"), dict) else {}

        by_player_vc_norm: Dict[str, int] = {str(k): int(v or 0) for k, v in by_player_vc.items()} if isinstance(by_player_vc, dict) else {}
        by_alliance_vc_norm: Dict[str, int] = {str(k): int(v or 0) for k, v in by_alliance_vc.items()} if isinstance(by_alliance_vc, dict) else {}

        # If SSOT not present, derive from reports/village_conquest_*.json (bounded).
        if total_vc == 0 and not by_player_vc_norm:
            rep_dir2 = wd / "reports"
            if rep_dir2.exists():
                import json as _json
                vc = 0
                bp2: Dict[str, int] = {}
                for p in sorted(rep_dir2.glob("village_conquest_*.json"))[:5000]:
                    obj = _json.loads(p.read_text(encoding="utf-8"))
                    if not isinstance(obj, dict):
                        raise AssertionError("VILLAGE_CONQUEST_REPORT_NOT_OBJECT")
                    aid = str(obj.get("attacker_id") or "")
                    if not aid:
                        continue
                    vc += 1
                    bp2[aid] = int(bp2.get(aid) or 0) + 1
                total_vc = int(vc)
                by_player_vc_norm = {str(k): int(v) for k, v in bp2.items()}

        top10_vc = [
            {"player_id": str(pid), "villages": int(cnt)}
            for pid, cnt in sorted(by_player_vc_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
            if int(cnt) > 0
        ]

        export["village_conquest"] = {
            "schema": "village_conquest_metrics_v1",
            "villages_conquered_total": int(total_vc),
            "villages_conquered_by_player": {k: int(v) for k, v in sorted(by_player_vc_norm.items())},
            "villages_conquered_by_alliance": {k: int(v) for k, v in sorted(by_alliance_vc_norm.items())},
            "top10_conquerors": top10_vc,
        }
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        export["village_conquest"] = {
            "schema": "village_conquest_metrics_v1",
            "villages_conquered_total": 0,
            "villages_conquered_by_player": {},
            "villages_conquered_by_alliance": {},
            "top10_conquerors": [],
        }



    # Public leaderboards (offline export, deterministic).
    # Guarded by world.params.public_leaderboards_enabled (default 0) to keep golden baseline stable.
    try:
        params2 = world.get("params") if isinstance(world.get("params"), dict) else {}
        if int(params2.get("public_leaderboards_enabled") or 0) > 0:
            st = world.get("stats") if isinstance(world.get("stats"), dict) else {}
            bya = st.get("tiles_captured_by_alliance") if isinstance(st.get("tiles_captured_by_alliance"), dict) else {}
            sp = st.get("season_points_by_alliance") if isinstance(st.get("season_points_by_alliance"), dict) else {}
            bya_norm = {str(k): int(v or 0) for k, v in bya.items()} if isinstance(bya, dict) else {}
            sp_norm = {str(k): int(v or 0) for k, v in sp.items()} if isinstance(sp, dict) else {}

            # Alliance names (optional).
            anames: Dict[str, str] = {}
            adoc = _read_json(wd / "alliances.json", {"alliances": {}})
            alls = adoc.get("alliances") if isinstance(adoc, dict) else {}
            if isinstance(alls, dict):
                for tag, aobj in sorted(alls.items(), key=lambda it: str(it[0])):
                    if isinstance(aobj, dict):
                        anames[str(tag)] = str(aobj.get("name") or str(tag))

            top_alliances_by_captures = [
                {"tag": str(tag), "name": str(anames.get(str(tag)) or str(tag)), "captures": int(cnt)}
                for tag, cnt in sorted(bya_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
                if int(cnt) > 0
            ]
            top_alliances_by_season_points = [
                {"tag": str(tag), "name": str(anames.get(str(tag)) or str(tag)), "points": int(pts)}
                for tag, pts in sorted(sp_norm.items(), key=lambda x: (-int(x[1]), str(x[0])))[:10]
                if int(pts) > 0
            ]

            # Map pressure timeline from bounded capture reports (bucketed).
            bucket = int((params2.get("public_timeline_bucket_ticks") or 50))
            if bucket <= 0:
                bucket = 50

            rep_dir = wd / "reports"
            timeline: Dict[int, Dict[str, int]] = {}
            if rep_dir.exists():
                import json as _json
                for rp in sorted(rep_dir.glob("capture_*.json"))[:5000]:
                    obj = _json.loads(rp.read_text(encoding="utf-8"))
                    if not isinstance(obj, dict):
                        raise AssertionError("PUBLIC_TIMELINE_CAPTURE_REPORT_NOT_OBJECT")
                    t = int(obj.get("tick") or 0)
                    tag = str(obj.get("attacker_alliance_tag") or "")
                    b = (t // bucket) * bucket if bucket > 0 else 0
                    if b not in timeline:
                        timeline[b] = {}
                    if tag:
                        timeline[b][tag] = int(timeline[b].get(tag) or 0) + 1
                    else:
                        timeline[b]["_solo"] = int(timeline[b].get("_solo") or 0) + 1

                # Also include village conquest reports into the same pressure timeline.
                for rp in sorted(rep_dir.glob("village_conquest_*.json"))[:5000]:
                    obj = _json.loads(rp.read_text(encoding="utf-8"))
                    if not isinstance(obj, dict):
                        raise AssertionError("PUBLIC_TIMELINE_VILLAGE_CONQUEST_REPORT_NOT_OBJECT")
                    t = int(obj.get("tick") or 0)
                    tag = str(obj.get("attacker_alliance_tag") or "")
                    b = (t // bucket) * bucket if bucket > 0 else 0
                    if b not in timeline:
                        timeline[b] = {}
                    k = (str(tag) if tag else "_solo")
                    timeline[b][k] = int(timeline[b].get(k) or 0) + 3


            timeline_rows = []
            for b in sorted(timeline.keys()):
                by = timeline[b]
                timeline_rows.append({
                    "bucket_start_tick": int(b),
                    "captures_total": int(sum(int(v or 0) for _k, v in sorted(by.items()))),
                    "captures_by_alliance": {k: int(v) for k, v in sorted(by.items())},
                })

            # Optional war timelines (offline export, deterministic).
            if int(params2.get("war_timelines_enabled") or 0) > 0:
                war_timeline: Dict[str, Dict[int, Dict[str, int]]] = {}
                if rep_dir.exists():
                    import json as _json2
                    for rp2 in sorted(rep_dir.glob("capture_*.json"))[:5000]:
                        obj2 = _json2.loads(rp2.read_text(encoding="utf-8"))
                        if not isinstance(obj2, dict):
                            raise AssertionError("WAR_TIMELINE_CAPTURE_REPORT_NOT_OBJECT")
                        wid2 = str(obj2.get("war_id") or "")
                        t2 = int(obj2.get("tick") or 0)
                        pts2 = int(obj2.get("season_points_awarded") or 0)
                        if not wid2:
                            continue
                        b2 = (t2 // bucket) * bucket if bucket > 0 else 0
                        if wid2 not in war_timeline:
                            war_timeline[wid2] = {}
                        if b2 not in war_timeline[wid2]:
                            war_timeline[wid2][b2] = {"tile_captures": 0, "village_conquests": 0, "season_points": 0}
                        war_timeline[wid2][b2]["tile_captures"] = int(war_timeline[wid2][b2].get("tile_captures") or 0) + 1
                        war_timeline[wid2][b2]["season_points"] = int(war_timeline[wid2][b2].get("season_points") or 0) + int(pts2)
                    for rp2 in sorted(rep_dir.glob("village_conquest_*.json"))[:5000]:
                        obj2 = _json2.loads(rp2.read_text(encoding="utf-8"))
                        if not isinstance(obj2, dict):
                            raise AssertionError("WAR_TIMELINE_VILLAGE_CONQUEST_REPORT_NOT_OBJECT")
                        wid2 = str(obj2.get("war_id") or "")
                        t2 = int(obj2.get("tick") or 0)
                        pts2 = int(obj2.get("season_points_awarded") or 0)
                        if not wid2:
                            continue
                        b2 = (t2 // bucket) * bucket if bucket > 0 else 0
                        if wid2 not in war_timeline:
                            war_timeline[wid2] = {}
                        if b2 not in war_timeline[wid2]:
                            war_timeline[wid2][b2] = {"tile_captures": 0, "village_conquests": 0, "season_points": 0}
                        war_timeline[wid2][b2]["village_conquests"] = int(war_timeline[wid2][b2].get("village_conquests") or 0) + 1
                        war_timeline[wid2][b2]["season_points"] = int(war_timeline[wid2][b2].get("season_points") or 0) + int(pts2)
                war_timeline_rows = []
                for wid2 in sorted(war_timeline.keys()):
                    buckets2 = war_timeline[wid2]
                    rows2 = []
                    for b2 in sorted(buckets2.keys()):
                        rows2.append({"bucket_start_tick": int(b2), **{k: int(v) for k, v in sorted(buckets2[b2].items())}})
                    war_timeline_rows.append({"war_id": str(wid2), "timeline": rows2})
                if war_timeline_rows:
                    export["war_timelines"] = {"schema": "war_timelines_public_v1", "season_id": str(season_id), "wars": war_timeline_rows}
                    rep_dir.mkdir(parents=True, exist_ok=True)
                    _write_json_atomic(rep_dir / "war_timelines_public.json", export["war_timelines"])
            if top_alliances_by_captures or top_alliances_by_season_points or timeline_rows:
                export["public_leaderboards"] = {
                    "schema": "public_leaderboards_v1",
                    "season_id": str(season_id),
                    "top_alliances_by_conquest_tiles": top_alliances_by_captures,
                    "top_alliances_by_season_points": top_alliances_by_season_points,
                    "map_pressure_timeline": timeline_rows,
                }

                # Write a separate public file for easy CDN hosting.
                pub_path = rep_dir / "leaderboard_public.json"
                rep_dir.mkdir(parents=True, exist_ok=True)
                _write_json_atomic(pub_path, export["public_leaderboards"])
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("PUBLIC_LEADERBOARDS_FAILED") from e



    # World events (optional, deterministic). Guarded by world.params.world_events_enabled.
    try:
        params_ev = world.get("params") if isinstance(world.get("params"), dict) else {}
        if int(params_ev.get("world_events_enabled") or 0) == 1:
            from hashlib import sha256
            from game.mvp.world_events_v1 import effective_catalog, get_active_event, get_event_calendar
            end_tick_val = int((export.get("metrics") or {}).get("end_tick") or 0)
            ev = get_active_event(world, tick=end_tick_val)
            cal = get_event_calendar(world)
            cal_summary = None
            if isinstance(cal, dict) and int(params_ev.get("world_events_calendar_enabled") or 0) == 1:
                ids = cal.get("event_ids")
                ids_str = ",".join([str(x) for x in ids]) if isinstance(ids, list) else ""
                ids_hash = sha256(ids_str.encode("utf-8")).hexdigest()
                preview: list[dict] = []
                if isinstance(ids, list):
                    fb = int(cal.get("first_bucket") or 0)
                    cyc = int(cal.get("cycle_ticks") or 0)
                    for i in range(min(10, len(ids))):
                        b = int(fb) + int(i)
                        eid = ids[i]
                        if isinstance(eid, str) and eid:
                            preview.append({"bucket": int(b), "event_id": str(eid), "start_tick": int(b) * int(cyc), "end_tick": int(b) * int(cyc) + int(cyc) - 1})
                cal_summary = {
                    "schema": str(cal.get("schema")),
                    "season_id": str(cal.get("season_id")),
                    "cycle_ticks": int(cal.get("cycle_ticks") or 0),
                    "window_start_tick": int(cal.get("window_start_tick") or 0),
                    "window_end_tick": int(cal.get("window_end_tick") or 0),
                    "first_bucket": int(cal.get("first_bucket") or 0),
                    "event_ids_sha256": str(ids_hash),
                    "allowed_ids": cal.get("allowed_ids") if isinstance(cal.get("allowed_ids"), list) else None,
                    "preview": preview,
                }
            export["world_events"] = {
                "schema": "world_events_v1",
                "season_id": str(season_id),
                "cycle_ticks": int(params_ev.get("world_events_cycle_ticks") or 0),
                "allowed_ids": params_ev.get("world_events_allowed_ids") if isinstance(params_ev.get("world_events_allowed_ids"), list) else None,
                "window_start_offset_ticks": int(params_ev.get("world_events_window_start_offset_ticks") or 0),
                "window_end_offset_ticks": int(params_ev.get("world_events_window_end_offset_ticks") or 0),
                "calendar_enabled": int(params_ev.get("world_events_calendar_enabled") or 0),
                "calendar": cal_summary,
                "active_event": ev,
                "catalog": effective_catalog(world),
            }
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("WORLD_EVENTS_EXPORT_FAILED") from e

    # Market metrics derived from append-only journals (baseline-safe).
    try:
        mm = _market_metrics_from_journals(workdir)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        mm = {}
    if isinstance(mm, dict):
        export["metrics"]["resource_market_volume"] = int(mm.get("resource_market_volume") or 0)
        export["metrics"]["resource_market_fee_total"] = int(mm.get("resource_market_fee_total") or 0)
        export["metrics"]["item_market_trade_count"] = int(mm.get("item_market_trade_count") or 0)
        export["metrics"]["item_market_item_volume"] = int(mm.get("item_market_item_volume") or 0)
        export["metrics"]["premium_volume_total"] = int(mm.get("premium_volume_total") or 0)
        export["metrics"]["premium_fee_total"] = int(mm.get("premium_fee_total") or 0)
        export["metrics"]["market_sunk_total"] = int(mm.get("market_sunk_total") or 0)

        # Bounded, deterministic market leaderboards (audit).
        export["market_leaderboards"] = {
            "schema": "season_market_leaderboards_v1",
            "top_traders": mm.get("top_traders") if isinstance(mm.get("top_traders"), list) else [],
            "top_premium_traders": mm.get("top_premium_traders") if isinstance(mm.get("top_premium_traders"), list) else [],
            "top_sinks": mm.get("top_sinks") if isinstance(mm.get("top_sinks"), list) else [],
        }

    # WORLD v1: region control (map as political object).
    # This is offline-only and deterministic; if inputs are missing, report is empty.
    try:
        from game.mvp.region_control_v1 import compute_region_control, write_region_control_report
        rc = compute_region_control(workdir)
        export["region_control"] = rc
        write_region_control_report(workdir)
    except (OSError, ValueError, TypeError, KeyError, UnicodeDecodeError, AssertionError):
        export["region_control"] = {"schema": "region_control_v1", "schema_version": 1, "region_size": 10, "regions": {}, "dominance": {}, "overall_winner": {"tag": "_solo", "regions": 0}}

    # Time-weighted region dominance (optional OPS artifact).
    # tick_runner may append ops/region_dominance_ticks.jsonl when enabled in world_config.
    dom_path = wd / "ops" / "region_dominance_ticks.jsonl"
    if dom_path.exists():
        lines = dom_path.read_text(encoding="utf-8").splitlines()
        accum: Dict[str, int] = {}
        ticks_seen = 0
        import json as _json

        for line in lines:
            if not line.strip():
                continue
            try:
                obj = _json.loads(line)
            except (OSError, ValueError, TypeError, KeyError, _json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                raise AssertionError("REGION_DOMINANCE_JSONL_MALFORMED") from e
            if not isinstance(obj, dict):
                raise AssertionError("REGION_DOMINANCE_JSONL_NOT_OBJECT")
            if str(obj.get("season_id") or "") != str(season_id):
                continue
            d = obj.get("dominance") if isinstance(obj.get("dominance"), dict) else {}
            if not isinstance(d, dict):
                raise AssertionError("REGION_DOMINANCE_ENTRY_INVALID")
            ticks_seen += 1
            for k, v in sorted(d.items()):
                accum[str(k)] = int(accum.get(str(k), 0) or 0) + int(v or 0)

        export["region_dominance_time"] = {
            "schema": "region_dominance_time_v1",
            "ticks": int(ticks_seen),
            "score": {k: int(v) for k, v in sorted(accum.items())},
        }

    out_dir = wd / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"season_end_{season_id}_v1.json"
    _write_json_atomic(out_path, export)

    # P2E payout proof artifact (ops-only; gated by world.params.p2e_payout_enabled).
    try:
        from game.mvp.p2e_payout_v1 import write_p2e_payout_snapshot_v1
        _ = write_p2e_payout_snapshot_v1(workdir=workdir, export=export, tick=int(tick), write_json=_write_json_atomic)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        raise AssertionError("P2E_PAYOUT_SNAPSHOT_FAILED") from e

    # Hall of fame append
    hof_path = wd / "hall_of_fame.json"
    hof = _read_json(hof_path, {"schema": "hall_of_fame_v1", "items": []})
    items = hof.get("items") if isinstance(hof, dict) else []
    if not isinstance(items, list):
        items = []
    entry = {
        "season_id": season_id,
        "end_tick": tick,
        "victory": winner,
        "top_alliances": scores.get("top_alliances"),
        "top_players": scores.get("top_players"),
        "metrics": export.get("metrics"),
        "export_path": str(out_path.name),
    }
    items.append(entry)
    # keep last N
    if len(items) > hof_keep:
        items = items[-hof_keep:]
    hof = {"schema": "hall_of_fame_v1", "items": items}
    _write_json_atomic(hof_path, hof)

    return {"ok": True, "season_id": season_id, "export": out_path.name, "winner": winner}


def apply_season_rewards(workdir: str) -> Dict[str, Any]:
    """Write season rewards to internal ledger (idempotent by tx_id).

    Supported reward_params entries (season_ruleset.json):
      - {"id": str, "target": "winner", "amount": {resource:int,...}}
      - {"id": str, "target": "alliance_winner_split", "amount": {resource:int,...}}

    Determinism:
      - No wall-clock.
      - Sorted iteration over players/resources.
      - Integer-only splitting (no floats).

    Returns:
      {"ok": True, "applied": int, "rewards": {pid:{...}}, "already_claimed": {pid:bool}}
    """
    state = _load_season_state(workdir)
    rules = _load_season_ruleset(workdir)
    season_id = str(state.get("season_id") or "S1")
    end_tick = 0
    try:
        end_tick = int(state.get("end_tick") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        end_tick = 0

    winners = state.get("winners") if isinstance(state.get("winners"), list) else []

    # reward_params can be list (preferred) or dict (back-compat)
    rp_raw = rules.get("reward_params")
    reward_params: List[Dict[str, Any]] = []
    if isinstance(rp_raw, list):
        for it in rp_raw:
            if isinstance(it, dict):
                reward_params.append(it)
    elif isinstance(rp_raw, dict):
        # deterministic order by key
        for k in sorted([str(x) for x in rp_raw.keys()]):
            v = rp_raw.get(k)
            if isinstance(v, dict):
                c = dict(v)
                c.setdefault("id", k)
                reward_params.append(c)

    if not winners:
        return {"ok": True, "applied": 0, "reason": "no_winner", "rewards": {}, "already_claimed": {}}

    # Winner alliance tag (if provided by season end ritual)
    win_tag = ""
    for w in winners:
        if not isinstance(w, dict):
            continue
        t = str(w.get("tag") or w.get("alliance_tag") or "").strip()
        if t:
            win_tag = t
            break

    applied = 0
    rewards: Dict[str, Dict[str, int]] = {}
    already_claimed: Dict[str, bool] = {}

    for rp in reward_params:
        target = str(rp.get("target") or "")
        rp_id = str(rp.get("id") or "reward")
        amount = rp.get("amount") if isinstance(rp.get("amount"), dict) else {}
        if not isinstance(amount, dict) or not amount:
            continue

        # normalize amount ints deterministically
        amt_norm: Dict[str, int] = {}
        for rk in sorted([str(k) for k in amount.keys()]):
            try:
                v = int(amount.get(rk, 0) or 0)
            except (OSError, ValueError, TypeError, KeyError):
                v = 0
            if v != 0:
                amt_norm[str(rk)] = int(v)
        if not amt_norm:
            continue

        if target == "winner":
            for w in winners:
                if not isinstance(w, dict):
                    continue
                pid = str(w.get("player_id") or "").strip()
                if not pid:
                    continue
                tx_id = f"season_reward|{season_id}|{pid}|{rp_id}"
                res = append_ledger_entry(workdir, {
                    "tx_id": tx_id,
                    "tick": int(end_tick),
                    "reason": "season_reward",
                    "amount": dict(amt_norm),
                    "from": "mint",
                    "to": pid,
                    "category": "reward",
                    "proof_hash": None,
                })
                # accounting
                rewards.setdefault(pid, {})
                for rt in sorted(amt_norm.keys()):
                    rewards[pid][rt] = int(rewards[pid].get(rt, 0) or 0) + int(amt_norm.get(rt, 0) or 0)
                already_claimed[pid] = bool(res.get("deduped"))
                if res.get("ok") and not res.get("deduped"):
                    applied += 1

        elif target == "alliance_winner_split":
            if not win_tag:
                continue
            try:
                from game.mvp.alliance_objectives import split_alliance_reward
                split = split_alliance_reward(workdir, win_tag, dict(amt_norm))
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
                split = {}
            if not isinstance(split, dict) or not split:
                continue
            for pid, a_amt in sorted(split.items(), key=lambda it: str(it[0])):
                if not isinstance(a_amt, dict):
                    continue
                # normalize per-player amounts
                p_amt: Dict[str, int] = {}
                for rt in sorted([str(k) for k in a_amt.keys()]):
                    try:
                        p_amt[rt] = int(a_amt.get(rt, 0) or 0)
                    except (OSError, ValueError, TypeError, KeyError):
                        p_amt[rt] = 0
                tx_id = f"season_alliance_reward|{season_id}|{win_tag}|{pid}|{rp_id}"
                res = append_ledger_entry(workdir, {
                    "tx_id": tx_id,
                    "tick": int(end_tick),
                    "reason": "season_alliance_reward",
                    "amount": dict(p_amt),
                    "from": "mint",
                    "to": str(pid),
                    "category": "reward",
                    "proof_hash": None,
                })
                rewards.setdefault(str(pid), {})
                for rt in sorted(p_amt.keys()):
                    rewards[str(pid)][rt] = int(rewards[str(pid)].get(rt, 0) or 0) + int(p_amt.get(rt, 0) or 0)
                already_claimed[str(pid)] = bool(res.get("deduped"))
                if res.get("ok") and not res.get("deduped"):
                    applied += 1

    # Product rewards (endgame dopamine):
    #  - Top10 badge
    #  - Top3 blueprint token
    #  - Everyone participation shard
    # Written to ledger (idempotent by tx_id) AND to items.json inventory.
    try:
        from game.mvp.items import add_items

        scores_doc = compute_scores(workdir)
        top_list = []
        if isinstance(scores_doc, dict):
            plist = scores_doc.get("players")
            if isinstance(plist, list):
                for it in plist:
                    if not isinstance(it, dict):
                        continue
                    pid = str(it.get("player_id") or "")
                    if not pid:
                        continue
                    try:
                        sc = int(it.get("score_total") or 0)
                    except (ValueError, TypeError):
                        sc = 0
                    top_list.append((pid, int(sc)))
        top_list = sorted(top_list, key=lambda it: (-int(it[1]), str(it[0])))
        top10 = [pid for pid, _sc in top_list[:10]]
        top3 = [pid for pid, _sc in top_list[:3]]

        # All players from players.json
        players_doc = _load_players(workdir)
        pmap = players_doc.get("players") if isinstance(players_doc.get("players"), dict) else {}
        all_pids = sorted([str(k) for k in pmap.keys()])

        badge_id = f"badge/season_top10/{season_id}"
        bp_token_id = f"token/season_top3_blueprint/{season_id}"
        part_id = f"shard/season_participation/{season_id}"

        def _mint_item(pid: str, item_id: str, qty: int) -> None:
            if qty <= 0:
                return
            tx_id = f"season_reward_item|{season_id}|{pid}|{item_id}"
            res = append_ledger_entry(workdir, {
                "tx_id": tx_id,
                "tick": int(end_tick),
                "reason": "season_reward_item",
                "amount": {str(item_id): int(qty)},
                "from": "mint",
                "to": str(pid),
                "category": "reward_item",
                "proof_hash": None,
            })
            if bool(res.get("ok")) and (not bool(res.get("deduped"))):
                # Inventory write is guarded by registry.
                add_items(workdir=workdir, player_id=str(pid), items={str(item_id): int(qty)})

        for pid in top10:
            _mint_item(str(pid), badge_id, 1)

        for pid in top3:
            _mint_item(str(pid), bp_token_id, 1)

        for pid in all_pids:
            _mint_item(str(pid), part_id, 1)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError, ImportError) as e:
        # Rewards must never corrupt the season end flow.
        # Forbidden pattern guard: do not swallow exceptions silently.
        return {
            "ok": False,
            "applied": int(applied),
            "rewards": rewards,
            "already_claimed": already_claimed,
            "error": {
                "code": "season_rewards_failed",
                "type": e.__class__.__name__,
            },
        }

    return {"ok": True, "applied": int(applied), "rewards": rewards, "already_claimed": already_claimed}
