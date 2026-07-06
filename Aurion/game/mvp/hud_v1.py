from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, Optional

from aurion_core.canonical_json import canonical_dumps


def _read_json(path: Path) -> Any:
    import json

    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return {}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def build_hud_response_v1(*, workdir: str, player_id: str) -> Dict[str, Any]:
    """Deterministic HUD SSOT for UI.

    Notes:
      - No wall-clock.
      - Missing files => empty defaults.
    """
    wd = Path(workdir)
    world = _read_json(wd / 'world.json')
    tick = int(world.get('tick') or 0) if isinstance(world, dict) else 0
    season_status = str(world.get('season_status') or ('ENDED' if bool(world.get('frozen')) else 'ACTIVE'))

    players = _read_json(wd / 'players.json')
    pos = {'x': 0, 'y': 0}
    active_job: Optional[Dict[str, Any]] = None
    last_battle_id = ''
    last_replay_link = ''

    if isinstance(players, dict):
        pmap = players.get('players') if isinstance(players.get('players'), dict) else {}
        if isinstance(pmap, dict):
            pd = pmap.get(str(player_id))
            if isinstance(pd, dict):
                try:
                    pos = {'x': int(pd.get('x') or 0), 'y': int(pd.get('y') or 0)}
                except (ValueError, TypeError):
                    pos = {'x': 0, 'y': 0}
                aj = pd.get('active_job')
                if isinstance(aj, dict):
                    active_job = aj
                last_battle_id = str(pd.get('last_battle_id') or '')
                last_replay_link = str(pd.get('last_replay_link') or '')

    # Build queue length (player's current village if known)
    build_queue_len = 0
    villages = _read_json(wd / 'villages.json')
    if isinstance(villages, dict):
        vmap = villages.get('villages') if isinstance(villages.get('villages'), dict) else {}
        if isinstance(vmap, dict) and player_id:
            # pick first owned village deterministically (sorted by id)
            owned = [ (vid, v) for vid, v in vmap.items() if isinstance(v, dict) and str(v.get('owner_id') or '') == str(player_id) ]
            owned.sort(key=lambda it: str(it[0]))
            if owned:
                v = owned[0][1]
                q = v.get('build_queue') if isinstance(v.get('build_queue'), list) else []
                build_queue_len = int(len(q))

    # Proof hash: prefer ops/proof_bundle_manifest.json if exists
    proof_hash = ''
    mpath = wd / 'ops' / 'season_bundle_manifest.json'
    if mpath.is_file():
        proof_hash = _sha256_file(mpath)

    economy_pressure: Dict[str, Any] = {
        # 0..100
        'cap_pressure_pct': 0,
        # 0..100 (how much of current + drained food was drained by upkeep this tick)
        'upkeep_pressure_pct': 0,
        # per-resource losses caused by cap overflow (derived from production_applied reports)
        'overflow_losses': {},
        'overflow_losses_total': 0,
        # UI hints
        'warehouse_overflow_warning': False,
        'army_starving_badge': False,
    }

    # cap pressure: max(resource)/cap from first owned village
    if isinstance(villages, dict):
        vmap = villages.get('villages') if isinstance(villages.get('villages'), dict) else {}
        if isinstance(vmap, dict) and player_id:
            owned = [ (vid, v) for vid, v in vmap.items() if isinstance(v, dict) and str(v.get('owner_id') or '') == str(player_id) ]
            owned.sort(key=lambda it: str(it[0]))
            if owned:
                v = owned[0][1]
                res = v.get('resources') if isinstance(v.get('resources'), dict) else {}
                cap = int(v.get('warehouse_cap') or 0)
                if cap > 0 and isinstance(res, dict) and res:
                    mx = max(int(res.get(k, 0) or 0) for k in res.keys())
                    economy_pressure['cap_pressure_pct'] = int(min(100, max(0, round(100.0 * float(mx) / float(cap)))))

                # upkeep pressure + starving badge (read from village troops/resources)
                troops_u = v.get('troops') if isinstance(v.get('troops'), dict) else {}
                militia_u = int((troops_u or {}).get('militia', 0) or 0) if isinstance(troops_u, dict) else 0
                archer_u = int((troops_u or {}).get('archer', 0) or 0) if isinstance(troops_u, dict) else 0
                scout_u = int((troops_u or {}).get('scout', 0) or 0) if isinstance(troops_u, dict) else 0
                upkeep_need = int(militia_u) * 1 + int(archer_u) * 2 + int(scout_u) * 1
                cur_food = 0
                try:
                    cur_food = int((res or {}).get('food', 0) or 0)
                except (ValueError, TypeError):
                    cur_food = 0
                if cur_food < 0:
                    cur_food = 0
                economy_pressure['army_starving_badge'] = bool(upkeep_need > 0 and cur_food == 0)

                # Determine drained upkeep in this tick by reading the wallet ledger.
                drained = 0
                lp = wd / 'wallet_ledger.jsonl'
                if lp.is_file():
                    try:
                        lines = lp.read_text(encoding='utf-8').splitlines()
                    except (OSError, UnicodeDecodeError):
                        lines = []
                    # Deterministic scan from end; stop after 200 lines.
                    for ln in reversed(lines[-200:]):
                        import json

                        obj = None
                        try:
                            obj = json.loads(ln)
                        except (ValueError, TypeError):
                            obj = None
                        if obj is None:
                            continue
                        if not isinstance(obj, dict):
                            continue
                        if str(obj.get('reason') or '') != 'unit_upkeep':
                            continue
                        if int(obj.get('tick') or 0) != int(tick):
                            continue
                        frm = str(obj.get('from') or '')
                        if frm != str(owned[0][0]):
                            continue
                        amt = obj.get('amount') if isinstance(obj.get('amount'), dict) else {}
                        if isinstance(amt, dict):
                            try:
                                drained = int(amt.get('food', 0) or 0)
                            except (ValueError, TypeError):
                                drained = 0
                        break
                denom = int(cur_food) + int(drained)
                if denom <= 0:
                    economy_pressure['upkeep_pressure_pct'] = 0
                else:
                    economy_pressure['upkeep_pressure_pct'] = int(min(100, max(0, (int(drained) * 100) // int(denom))))

                # Overflow losses: derived from latest production_applied report for this village at this tick.
                # The report records after-resources BEFORE cap clamp.
                reports_dir = wd / 'reports'
                ov: Dict[str, int] = {}
                if reports_dir.exists() and reports_dir.is_dir() and cap > 0:
                    rp = reports_dir / f"production_applied_v1_tick_{int(tick)}_village_{str(owned[0][0])}.json"
                    if rp.is_file():
                        objp = _read_json(rp)
                        after = objp.get('after') if isinstance(objp, dict) else {}
                        if isinstance(after, dict):
                            # Cap for food is separate if present.
                            food_cap = int(v.get('food_cap') or 0)
                            if food_cap <= 0:
                                food_cap = int(cap)
                            for rk in sorted([str(k) for k in after.keys()]):
                                try:
                                    av = int(after.get(rk, 0) or 0)
                                except (ValueError, TypeError):
                                    av = 0
                                c = int(food_cap) if rk == 'food' else int(cap)
                                if c > 0 and av > c:
                                    ov[str(rk)] = int(av - c)
                economy_pressure['overflow_losses'] = dict(ov)
                economy_pressure['overflow_losses_total'] = int(sum(int(ov[k]) for k in sorted(ov.keys()))) if ov else 0
                economy_pressure['warehouse_overflow_warning'] = bool(economy_pressure['overflow_losses_total'] > 0)

    payload: Dict[str, Any] = {
        'schema': 'hud_v1',
        'ok': True,
        'tick': int(tick),
        'season_status': season_status,
        'player_id': str(player_id),
        'player_position': pos,
        'active_job': active_job,
        'build_queue_length': int(build_queue_len),
        'last_battle_id': last_battle_id,
        'last_replay_link': last_replay_link,
        'last_proof_hash': proof_hash,
        'economy_pressure': economy_pressure,
    }
    return payload


def write_hud_snapshot(*, workdir: str, player_id: str, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = build_hud_response_v1(workdir=workdir, player_id=player_id)
    out_path.write_text(canonical_dumps(doc) + '\n', encoding='utf-8')
    return out_path
