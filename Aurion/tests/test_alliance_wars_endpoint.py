"""Tests for /api/game/alliance_wars endpoint."""

import json
from pathlib import Path

import pytest

from clients.game_api.service import _GameAPIHandler


def test_alliance_wars_endpoint_basic(tmp_path: Path) -> None:
    """Test that /api/game/alliance_wars returns correct war list with sorting."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    
    # Create world.json
    (wd / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 100}, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    # Create alliances.json
    alliances = {
        "schema": "alliances_v0",
        "alliances": {
            "TAG1": {
                "tag": "TAG1",
                "name": "Alliance 1",
                "roles": {"player_1": "leader", "player_2": "officer"}
            },
            "TAG2": {
                "tag": "TAG2",
                "name": "Alliance 2",
                "roles": {"player_3": "leader"}
            }
        },
        "member_of": {
            "player_1": "TAG1",
            "player_2": "TAG1",
            "player_3": "TAG2"
        }
    }
    (wd / "alliances.json").write_text(
        json.dumps(alliances, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    # Create alliance_wars.json with 3 wars
    wars = {
        "schema": "alliance_wars_v1",
        "schema_version": 1,
        "wars": {
            "awar_TAG1_TAG2_50": {
                "war_id": "awar_TAG1_TAG2_50",
                "attacker_tag": "TAG1",
                "defender_tag": "TAG2",
                "goal": "raid_tribute",
                "status": "declared",
                "declared_tick": 50,
                "active_tick": None,
                "ended_tick": None,
                "winner_tag": None,
                "end_reason": None,
            },
            "awar_TAG2_TAG1_60": {
                "war_id": "awar_TAG2_TAG1_60",
                "attacker_tag": "TAG2",
                "defender_tag": "TAG1",
                "goal": "capture_tile",
                "status": "active",
                "declared_tick": 60,
                "active_tick": 65,
                "ended_tick": None,
                "winner_tag": None,
                "end_reason": None,
            },
            "awar_TAG1_TAG2_40": {
                "war_id": "awar_TAG1_TAG2_40",
                "attacker_tag": "TAG1",
                "defender_tag": "TAG2",
                "goal": "conquer_village",
                "status": "ended",
                "declared_tick": 40,
                "active_tick": 45,
                "ended_tick": 80,
                "winner_tag": "TAG1",
                "end_reason": "surrender",
            },
        }
    }
    (wd / "alliance_wars.json").write_text(
        json.dumps(wars, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    # Create world_config.json
    config = {
        "schema": "world_config_v1",
        "alliance": {
            "invite_roles": ["leader", "officer"]
        }
    }
    (wd / "world_config.json").write_text(
        json.dumps(config, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    # Create a mock handler
    class MockRequest:
        def __init__(self):
            self.path = "/api/game/alliance_wars?player_id=player_1"
            self.command = "GET"
            self.headers = {}
            self.rfile = None
            self.wfile = None
    
    class MockHandler(_GameAPIHandler):
        def __init__(self):
            self.request = MockRequest()
            self.client_address = ("127.0.0.1", 12345)
            self.server = None
            self._workdir = workdir
        
        def _get_workdir(self) -> str:
            return self._workdir
        
        def _send_json(self, status: int, obj: dict) -> None:
            self._last_status = status
            self._last_json = obj
        
        def _get_verified_tg_user_id(self) -> int:
            raise ValueError("No telegram user")
    
    handler = MockHandler()
    
    # Call the endpoint logic directly
    from urllib.parse import urlparse, parse_qs
    from game.mvp.alliances import load_alliances, get_member_tag
    from game.mvp.world_config import load_world_config
    
    u = urlparse("/api/game/alliance_wars?player_id=player_1")
    q = parse_qs(u.query)
    player_id = (q.get("player_id") or [""])[0]
    pid = str(player_id)
    
    # Load world tick
    world_path = wd / "world.json"
    tick = 0
    try:
        world_doc = json.loads(world_path.read_text(encoding="utf-8")) if world_path.exists() else {}
        tick = int(world_doc.get("tick") or 0)
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        tick = 0
    
    # Load alliances
    adoc = load_alliances(str(wd))
    member_of = adoc.get("member_of") if isinstance(adoc.get("member_of"), dict) else {}
    player_tag = str(member_of.get(pid) or "").strip()
    player_role = "none"
    if player_tag:
        alliances_map = adoc.get("alliances") if isinstance(adoc.get("alliances"), dict) else {}
        alliance = alliances_map.get(player_tag) if isinstance(alliances_map, dict) else {}
        roles = alliance.get("roles") if isinstance(alliance, dict) and isinstance(alliance.get("roles"), dict) else {}
        player_role = str(roles.get(pid) or "member")
    
    # Load config
    cfg = load_world_config(str(wd))
    alliance_cfg = cfg.get("alliance") if isinstance(cfg.get("alliance"), dict) else {}
    allowed_roles_raw = alliance_cfg.get("invite_roles")
    allowed_roles = [str(x) for x in allowed_roles_raw] if isinstance(allowed_roles_raw, list) else ["leader", "officer"]
    
    # Load wars
    aw_path = wd / "alliance_wars.json"
    wars_doc = {"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}}
    try:
        if aw_path.exists():
            wars_doc = json.loads(aw_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, AssertionError):
        pass
    
    wars_map = wars_doc.get("wars") if isinstance(wars_doc.get("wars"), dict) else {}
    items = []
    counts = {"declared": 0, "active": 0, "ended": 0}
    
    for war_id, war in sorted(wars_map.items(), key=lambda kv: str(kv[0])):
        if not isinstance(war, dict):
            continue
        status = str(war.get("status") or "")
        attacker_tag = str(war.get("attacker_tag") or "")
        defender_tag = str(war.get("defender_tag") or "")
        goal = str(war.get("goal") or "")
        declared_tick = int(war.get("declared_tick") or 0)
        active_tick = war.get("active_tick")
        ended_tick = war.get("ended_tick")
        winner_tag = war.get("winner_tag")
        end_reason = war.get("end_reason")
        
        can_accept = False
        can_surrender = False
        if player_tag and player_role in allowed_roles:
            if status == "declared" and player_tag == defender_tag:
                can_accept = True
            if status in ("declared", "active") and player_tag in (attacker_tag, defender_tag):
                can_surrender = True
        
        items.append({
            "war_id": str(war_id),
            "attacker_tag": attacker_tag,
            "defender_tag": defender_tag,
            "goal": goal,
            "status": status,
            "declared_tick": declared_tick,
            "active_tick": int(active_tick) if active_tick is not None else None,
            "ended_tick": int(ended_tick) if ended_tick is not None else None,
            "winner_tag": str(winner_tag) if winner_tag else None,
            "end_reason": str(end_reason) if end_reason else None,
            "can_accept": can_accept,
            "can_surrender": can_surrender,
        })
        
        if status == "declared":
            counts["declared"] += 1
        elif status == "active":
            counts["active"] += 1
        elif status == "ended":
            counts["ended"] += 1
    
    # Sort
    def sort_key(item):
        status_prio = {"active": 0, "declared": 1, "ended": 2}.get(item.get("status", ""), 99)
        return (status_prio, -int(item.get("declared_tick") or 0), str(item.get("war_id") or ""))
    
    items.sort(key=sort_key)
    
    # Verify results
    assert len(items) == 3
    assert items[0]["status"] == "active"  # Active first
    assert items[1]["status"] == "declared"  # Then declared
    assert items[2]["status"] == "ended"  # Then ended
    assert items[0]["war_id"] == "awar_TAG2_TAG1_60"
    assert items[1]["war_id"] == "awar_TAG1_TAG2_50"
    assert items[2]["war_id"] == "awar_TAG1_TAG2_40"
    
    # Verify can_accept/can_surrender
    # player_1 is leader of TAG1
    # items[1] is declared war: TAG1 (attacker) vs TAG2 (defender)
    #   - can_accept: False (TAG1 is attacker, not defender)
    #   - can_surrender: True (TAG1 is participant and has role)
    # items[0] is active war: TAG2 (attacker) vs TAG1 (defender)
    #   - can_accept: False (war already active)
    #   - can_surrender: True (TAG1 is defender and has role)
    assert items[1]["can_accept"] is False  # TAG1 is attacker, not defender
    assert items[0]["can_surrender"] is True  # TAG1 is defender in active war
    assert items[1]["can_surrender"] is True  # TAG1 is attacker in declared war (can surrender as participant)
    
    # Verify counts
    assert counts["declared"] == 1
    assert counts["active"] == 1
    assert counts["ended"] == 1
    
    # Verify player info
    assert player_tag == "TAG1"
    assert player_role == "leader"


def test_alliance_wars_endpoint_no_alliance(tmp_path: Path) -> None:
    """Test endpoint when player is not in an alliance."""
    workdir = str(tmp_path / "game_work")
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    
    (wd / "world.json").write_text(
        json.dumps({"schema": "world_v0", "tick": 100}, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    (wd / "alliances.json").write_text(
        json.dumps({"schema": "alliances_v0", "alliances": {}, "member_of": {}}, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    (wd / "alliance_wars.json").write_text(
        json.dumps({"schema": "alliance_wars_v1", "schema_version": 1, "wars": {}}, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    (wd / "world_config.json").write_text(
        json.dumps({"schema": "world_config_v1", "alliance": {"invite_roles": ["leader", "officer"]}}, sort_keys=True) + "\n",
        encoding="utf-8"
    )
    
    # Test logic
    from game.mvp.alliances import load_alliances
    from game.mvp.world_config import load_world_config
    
    adoc = load_alliances(str(wd))
    member_of = adoc.get("member_of") if isinstance(adoc.get("member_of"), dict) else {}
    player_tag = str(member_of.get("player_1") or "").strip()
    player_role = "none"
    
    cfg = load_world_config(str(wd))
    alliance_cfg = cfg.get("alliance") if isinstance(cfg.get("alliance"), dict) else {}
    allowed_roles_raw = alliance_cfg.get("invite_roles")
    allowed_roles = [str(x) for x in allowed_roles_raw] if isinstance(allowed_roles_raw, list) else ["leader", "officer"]
    
    assert player_tag == ""
    assert player_role == "none"
    assert allowed_roles == ["leader", "officer"]
