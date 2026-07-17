from __future__ import annotations

import json
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

from aurion_core.canonical_json import canonical_dumps

from game.mvp.activity import append_event
from game.mvp.world_config import load_world_config


def _load_npc_camps_content() -> Dict[str, Any]:
    """Load optional NPC camp variants from repo content.

    This is repo-defined content (not workdir), used to diversify NPC camps while
    staying deterministic.
    """
    try:
        p = Path(__file__).resolve().parents[1] / "content" / "npc" / "npc_camps_v1.json"
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return {}


def _npc_variant_for(workdir: str, tier: int, to_village_id: str) -> Dict[str, Any]:
    """Pick a deterministic variant for a given NPC camp.

    Selection uses a stable hash of the target village id, so it is deterministic
    across machines and runs.
    """
    doc = _load_npc_camps_content()
    tiers = doc.get("tiers") if isinstance(doc, dict) else None
    tdoc = (tiers or {}).get(str(int(tier))) if isinstance(tiers, dict) else None
    variants = (tdoc or {}).get("variants") if isinstance(tdoc, dict) else None
    if not isinstance(variants, list) or not variants:
        return {}
    h = hashlib.sha256(str(to_village_id).encode("utf-8")).hexdigest()
    idx = int(h[:8], 16) % len(variants)
    v = variants[idx]
    return v if isinstance(v, dict) else {}


@dataclass
class NPCError(Exception):
    code: str
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.code}: {self.detail}" if self.detail else self.code


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return default


def _write_json_atomic(p: Path, obj: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    try:
        tmp.write_text(canonical_dumps(obj), encoding="utf-8")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def npc_tier_from_owner(owner_id: str) -> int:
    s = str(owner_id or "")
    try:
        n = int(re.sub(r"\D+", "", s) or "1")
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        n = 1
    if n <= 1:
        return 1
    if n == 2:
        return 2
    return 3


def npc_cooldown_ticks(workdir: str, tier: int, *, win: bool, to_village_id: str = "") -> int:
    """NPC cooldown in ticks.

    If content variants exist, cooldown is taken from the selected variant for
    this NPC camp (deterministic by to_village_id).
    Otherwise falls back to world_config or hard defaults.
    """
    var = _npc_variant_for(workdir, tier, to_village_id) if to_village_id else {}
    if isinstance(var, dict):
        key = "cooldown_win" if win else "cooldown_loss"
        try:
            v = int(var.get(key) or 0)
            if v > 0:
                return v
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("NPC_LOOP_LOAD_FAILED") from e
    cfg = load_world_config(workdir)
    tiers = (((cfg.get("npc") or {}) if isinstance(cfg, dict) else {}).get("tiers") or {})
    tcfg = tiers.get(str(int(tier))) if isinstance(tiers, dict) else None
    if isinstance(tcfg, dict):
        key = "cooldown_win" if win else "cooldown_loss"
        try:
            v = int(tcfg.get(key) or 0)
            if v > 0:
                return v
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("NPC_LOOP_LOAD_FAILED") from e
    # fallback
    if win:
        return 120 + int(tier) * 60
    return 60 + int(tier) * 30


def npc_expected_difficulty(workdir: str, tier: int, to_village_id: str = "") -> str:
    var = _npc_variant_for(workdir, tier, to_village_id) if to_village_id else {}
    if isinstance(var, dict) and isinstance(var.get("difficulty"), str):
        return str(var.get("difficulty"))
    cfg = load_world_config(workdir)
    tiers = (((cfg.get("npc") or {}) if isinstance(cfg, dict) else {}).get("tiers") or {})
    tcfg = tiers.get(str(int(tier))) if isinstance(tiers, dict) else None
    if isinstance(tcfg, dict) and isinstance(tcfg.get("difficulty"), str):
        return str(tcfg.get("difficulty"))
    return {1: "Easy", 2: "Normal", 3: "Hard"}.get(int(tier), "Normal")


def load_npc_state(workdir: str) -> Dict[str, Any]:
    wd = Path(workdir)
    return _read_json(wd / "npc_state.json", {"schema": "npc_state_v0", "camps": {}, "applied_rewards": {}})


def save_npc_state(workdir: str, st: Dict[str, Any]) -> None:
    wd = Path(workdir)
    _write_json_atomic(wd / "npc_state.json", st)


def apply_npc_reward_if_needed(workdir: str, rep: Dict[str, Any],
                               villages_doc: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Apply NPC camp cooldown/refill/score exactly once per battle report.

    Idempotent by report "rid" key stored in npc_state.json/applied_rewards.

    villages_doc: when the caller (tick_runner at BATTLE_RESOLVE) holds the
    villages document IN MEMORY, pass it here — the camp refill then mutates
    that doc (the caller persists it at end of tick) instead of writing
    villages.json directly, which the tick's own persist would overwrite.
    Without it (report-route back-stop path) the file is read+written as
    before.
    """
    try:
        if not isinstance(rep, dict) or rep.get("schema") != "battle_report_v1":
            return rep
        to_vid = str(rep.get("to") or "").strip()
        if not to_vid:
            return rep

        wd = Path(workdir)
        vdoc = villages_doc if isinstance(villages_doc, dict) else _read_json(wd / "villages.json", {"villages": {}})
        vmap = vdoc.get("villages") if isinstance(vdoc, dict) else {}
        vdst = vmap.get(to_vid) if isinstance(vmap, dict) else None
        if not isinstance(vdst, dict):
            return rep
        owner = str(vdst.get("owner_id") or "")
        if not owner.startswith("npc_"):
            return rep

        tier = npc_tier_from_owner(owner)
        tick = int(rep.get("tick") or rep.get("resolve_tick") or 0)
        rid = str(rep.get("event_id") or (to_vid + ":" + str(tick)))

        st = load_npc_state(workdir)
        applied = (st.get("applied_rewards") or {}) if isinstance(st, dict) else {}
        if not isinstance(applied, dict):
            applied = {}
            st["applied_rewards"] = applied

        if rid in applied:
            camps = (st.get("camps") or {}) if isinstance(st, dict) else {}
            cst = camps.get(to_vid) if isinstance(camps, dict) else None
            cd = int((cst or {}).get("cooldown_until_tick") or 0) if isinstance(cst, dict) else 0
            rep["npc"] = {"tier": int(tier), "cooldown_until_tick": int(cd), "ready": bool(cd <= tick), "difficulty": npc_expected_difficulty(workdir, tier, to_vid)}
            try:
                from game.mvp.first_blood_reward_v1 import apply_first_blood_reward_if_needed
                rep = apply_first_blood_reward_if_needed(workdir, rep)
            except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
                _ = e
            try:
                from game.mvp.raid_win_hero_xp_v1 import apply_raid_win_hero_xp_if_needed
                rep = apply_raid_win_hero_xp_if_needed(workdir, rep)
            except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
                _ = e
            return rep

        winner = str(rep.get("winner") or "")
        win = winner == "ATTACKER"
        cd_until = int(tick) + int(npc_cooldown_ticks(workdir, tier, win=win, to_village_id=to_vid))

        # Refill NPC camp resources/troops deterministically
        var = _npc_variant_for(workdir, tier, to_vid)
        cfg = load_world_config(workdir)
        tiers_cfg = (((cfg.get("npc") or {}) if isinstance(cfg, dict) else {}).get("tiers") or {})
        tcfg = tiers_cfg.get(str(int(tier))) if isinstance(tiers_cfg, dict) else {}
        rr = (var.get("refill_resources") if isinstance(var, dict) else None)
        rt = (var.get("refill_troops") if isinstance(var, dict) else None)
        if not isinstance(rr, dict):
            rr = (tcfg.get("refill_resources") if isinstance(tcfg, dict) else None)
        if not isinstance(rt, dict):
            rt = (tcfg.get("refill_troops") if isinstance(tcfg, dict) else None)
        if not isinstance(rr, dict):
            rr = {"wood": 350, "clay": 350, "iron": 220, "food": 220}
        if not isinstance(rt, dict):
            rt = {"militia": 15, "archer": 6}
        vdst["resources"] = {k: int(rr.get(k) or 0) for k in ("wood","clay","iron","food")}
        vdst["troops"] = {k: int(rt.get(k) or 0) for k in ("militia","archer")}
        if isinstance(vmap, dict):
            vmap[to_vid] = vdst
            vdoc["villages"] = vmap
        if villages_doc is None:
            _write_json_atomic(wd / "villages.json", vdoc if isinstance(vdoc, dict) else {"villages": vmap})

        camps = st.get("camps") if isinstance(st.get("camps"), dict) else {}
        camps[to_vid] = {"tier": int(tier), "cooldown_until_tick": int(cd_until), "last_tick": int(tick), "last_was_win": bool(win)}
        st["camps"] = camps

        # Update player stats for leaderboard
        try:
            pid = str(rep.get("attacker_id") or "").strip()
            if pid:
                stats_p = wd / "player_stats.json"
                stats = _read_json(stats_p, {"schema": "player_stats_v0", "players": {}})
                pm = stats.get("players") if isinstance(stats, dict) else None
                if not isinstance(pm, dict):
                    pm = {}
                    stats["players"] = pm
                rec = pm.get(pid) if isinstance(pm.get(pid), dict) else {}
                loot = rep.get("loot") if isinstance(rep.get("loot"), dict) else {}
                loot_sum = 0
                for k in ("wood", "clay", "iron", "food"):
                    try:
                        loot_sum += int(loot.get(k) or 0)
                    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("NPC_LOOP_TICK_APPLY_FAILED") from e
                rec["total_loot"] = int(rec.get("total_loot") or 0) + int(loot_sum)
                if win:
                    rec["wins"] = int(rec.get("wins") or 0) + 1
                    if int(tier) == 1:
                        rec["npc_tier1_wins"] = int(rec.get("npc_tier1_wins") or 0) + 1
                    # KROK 78: Track weekly raid win
                    try:
                        from game.mvp.weekly_stats import increment_raid_win
                        increment_raid_win(str(wd), pid, int(tick))
                    except (OSError, ValueError, TypeError, KeyError, ImportError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
                        raise AssertionError("NPC_LOOP_REWARD_APPLY_FAILED") from e
                rec["last_tick"] = int(tick)
                pm[pid] = rec
                _write_json_atomic(stats_p, stats)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("NPC_LOOP_LOAD_FAILED") from e

        # activity: reward applied (only on first application)
        try:
            pid = str(rep.get("attacker_id") or "").strip()
            if pid:
                append_event(workdir, event_type="npc_reward_applied", tick=int(tick), player_id=pid, payload={"to_village_id": to_vid, "tier": int(tier), "win": bool(win)})
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError) as e:
            raise AssertionError("NPC_LOOP_LOAD_FAILED") from e

        applied[rid] = {"tick": int(tick), "to": to_vid}
        st["applied_rewards"] = applied
        save_npc_state(workdir, st)

        try:
            from game.mvp.first_blood_reward_v1 import apply_first_blood_reward_if_needed
            rep = apply_first_blood_reward_if_needed(workdir, rep)
        except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
            _ = e
        try:
            from game.mvp.raid_win_hero_xp_v1 import apply_raid_win_hero_xp_if_needed
            rep = apply_raid_win_hero_xp_if_needed(workdir, rep)
        except (ImportError, OSError, ValueError, TypeError, KeyError) as e:
            _ = e

        var = _npc_variant_for(workdir, tier, to_vid)
        rep["npc"] = {
            "tier": int(tier),
            "variant": str((var or {}).get("id") or "") if isinstance(var, dict) else "",
            "cooldown_until_tick": int(cd_until),
            "ready": False,
            "difficulty": npc_expected_difficulty(workdir, tier, to_vid),
        }
        return rep
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        return rep
