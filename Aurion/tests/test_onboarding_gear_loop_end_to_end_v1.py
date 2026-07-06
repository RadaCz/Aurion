from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

_GEAR_LOOP_TIMEOUT_SEC = 240


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _find_any_event(*, workdir: Path, event_type: str, reason: str) -> dict | None:
    p = workdir / "events.jsonl"
    if not p.exists() or not p.is_file():
        return None
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if not isinstance(obj, dict) or str(obj.get("type") or "") != event_type:
            continue
        payload = obj.get("payload")
        if not isinstance(payload, dict):
            continue
        if str(payload.get("reason") or "") != reason:
            continue
        return obj
    return None


@pytest.mark.slow_io
@pytest.mark.xdist_group(name="heavy_io")
def test_onboarding_gear_loop_end_to_end_v1(tmp_path: Path) -> None:
    wd = tmp_path / "demo"
    wd.mkdir(parents=True, exist_ok=True)

    # Deterministic onboarding: dungeon -> salvage -> (missing shards reject) -> craft.
    cmd = [
        sys.executable,
        "-m",
        "tools.demo_new_player_60s",
        "--workdir",
        str(wd),
        "--seed",
        "1",
        "--season_length_ticks",
        "80",
        "--include_gear_loop",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=_GEAR_LOOP_TIMEOUT_SEC)
    assert r.returncode == 0, r.stderr

    # 1) Player must see "why": missing shards rejection with human_hint.
    ev = _find_any_event(workdir=wd, event_type="COMMAND_REJECTED", reason="shard_recipe_missing_shards")
    assert ev is not None
    payload = ev.get("payload")
    assert isinstance(payload, dict)
    human_hint = str(payload.get("human_hint") or "")
    assert human_hint
    # Strict: reason must map to a user-facing message (not echoing the code).
    assert human_hint != "shard_recipe_missing_shards"

    # 2) Evidence: salvage + shard-recipe report exist.
    rep = wd / "reports"
    assert rep.exists() and rep.is_dir()
    salvage_reports = sorted(rep.glob("salvage_*.json"))
    recipe_reports = sorted(rep.glob("hero_shard_recipe_*.json"))
    assert len(salvage_reports) >= 1
    assert len(recipe_reports) >= 1

    # 3) Final minted item is HERO gear with rarity + rng_stats + audited source.
    inv = _load_json(wd / "inventory.json")
    items = inv.get("items") if isinstance(inv, dict) else None
    assert isinstance(items, list)
    minted = [it for it in items if isinstance(it, dict) and str(it.get("type") or "") == "equipment" and str((it.get("source") or {}).get("kind") or "") == "shard_recipe"]
    assert len(minted) >= 1
    m0 = minted[0]
    assert str(m0.get("rarity") or "")
    assert isinstance(m0.get("rng_stats"), dict) and len(m0.get("rng_stats")) >= 1
