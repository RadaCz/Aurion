"""Structural tests for the Phaser 3 game client (phaser_game.html).

Phase 5 additions test:
  • Production rates (+X/tick) in demoVillage()
  • floatText() floating damage helper
  • Dungeon key gate (_tryEnterDungeon)
  • Post-battle stat persistence (_showOutcome updates G.player)
  • Biome tile map (BIOME_BASE / BIOME_NAMES)
  • Event feed (G.addEvent / G.events)
  • Market key purchase increments G.player.keys
"""
import re
from pathlib import Path

GAME_HTML = Path("aurion_web/game/phaser_game.html")


def _src():
    return GAME_HTML.read_text(encoding="utf-8")


# ---- file exists and uses Phaser ----

def test_phaser_game_html_exists():
    assert GAME_HTML.exists(), "aurion_web/game/phaser_game.html must exist"


def test_phaser_game_loads_phaser_cdn():
    src = _src()
    assert "phaser@3" in src or "Phaser.Game" in src, "Must load Phaser 3 from CDN"


def test_phaser_game_config_present():
    src = _src()
    assert "new Phaser.Game" in src, "Phaser.Game constructor must be present"
    assert "Phaser.AUTO" in src, "type: Phaser.AUTO must be set"


# ---- all required scenes ----

def test_boot_scene_defined():
    assert "class BootScene" in _src()


def test_hud_scene_defined():
    assert "class HUDScene" in _src()


def test_world_map_scene_defined():
    assert "class WorldMapScene" in _src()


def test_village_scene_defined():
    assert "class VillageScene" in _src()


def test_battle_scene_defined():
    assert "class BattleScene" in _src()


def test_inventory_scene_defined():
    assert "class InventoryScene" in _src()


def test_market_scene_defined():
    assert "class MarketScene" in _src()


def test_all_scenes_registered():
    src = _src()
    for scene in ["BootScene", "HUDScene", "WorldMapScene", "VillageScene",
                  "BattleScene", "InventoryScene", "MarketScene"]:
        assert scene in src, f"{scene} must appear in scene array"


# ---- game API integration ----

def test_game_api_endpoint_referenced():
    src = _src()
    assert "/api/game/beta/start" in src, "Must call /api/game/beta/start"


def test_game_me_endpoint_referenced():
    src = _src()
    assert "/api/game/me" in src, "Must call /api/game/me"


def test_dungeon_enter_referenced():
    # v596: canonical dungeon flow is GET /api/game/dungeon_run + DUNGEON_RAID command.
    src = _src()
    assert "dungeon_run" in src or "DUNGEON_RAID" in src, "Must reference dungeon run endpoint/command"


def test_village_upgrade_referenced():
    # v596: canonical build endpoint is POST /api/game/quick/build (VILLAGE_BUILD_START).
    src = _src()
    assert "quick/build" in src, "Must reference quick build endpoint"


def test_market_buy_referenced():
    # v596: market reads real offers via list_offers; purchase is optimistic local state
    # (server market is resource-to-resource trading, not an NPC item shop).
    src = _src()
    assert "market/list_offers" in src, "Must reference market list_offers endpoint"


# ---- demo / offline fallback ----

def test_demo_player_data_fallback():
    assert "demoPlayer" in _src(), "Must have demo player data for offline mode"


def test_demo_map_data_fallback():
    assert "demoMap" in _src(), "Must have demo map data for offline mode"


def test_demo_village_data_fallback():
    assert "demoVillage" in _src(), "Must have demo village data for offline mode"


def test_demo_inventory_data_fallback():
    assert "demoInventory" in _src(), "Must have demo inventory data for offline mode"


def test_demo_market_data_fallback():
    assert "demoMarket" in _src(), "Must have demo market data for offline mode"


# ---- game mechanics ----

def test_battle_scene_has_auto_play():
    src = _src()
    assert "Auto-play" in src or "_nextRound" in src, "BattleScene must auto-play rounds"


def test_battle_scene_has_hp_bars():
    assert "drawHpBar" in _src(), "Must draw HP bars in battle"


def test_battle_scene_has_outcome():
    src = _src()
    assert "VICTORY" in src and "DEFEAT" in src, "BattleScene must handle VICTORY and DEFEAT"


def test_village_scene_has_upgrade():
    # v596: upgrades go through quick/build with the building id in the query string.
    src = _src()
    assert "Upgrade" in src and "quick/build" in src, "VillageScene must support building upgrades"


def test_inventory_scene_has_equip():
    src = _src()
    assert "Equip" in src or "equip" in src, "InventoryScene must allow equipping items"


def test_hud_scene_persistent():
    src = _src()
    assert "scene.launch" in src, "HUD must be launched (not started) to run persistently"


# ---- game index links to phaser game ----

def test_game_index_links_to_phaser_game():
    idx = Path("aurion_web/game/index.html").read_text(encoding="utf-8")
    assert "phaser_game.html" in idx, "game/index.html must link to phaser_game.html"


# ====================================================================
# Phase 5 — production rates, floating damage, key gate, event feed
# ====================================================================

def test_float_text_helper_defined():
    """floatText() must be a standalone helper that creates tweened damage numbers."""
    assert "function floatText" in _src(), "floatText helper must be defined"


def test_float_text_uses_tweens():
    src = _src()
    # floatText must attach a tween
    assert "tweens.add" in src and "floatText" in src, \
        "floatText must tween the text node"


def test_battle_floating_damage_on_hit():
    """BattleScene._nextRound must call floatText for hero attack and enemy attack events."""
    src = _src()
    assert src.count("floatText(this") >= 2, \
        "_nextRound must call floatText at least twice (hero hit + enemy hit)"


def test_battle_enemy_flash_on_hit():
    """Enemy rect must flash red (fillColor tween) when hit."""
    src = _src()
    assert "fillColor" in src and "ff2222" in src.lower(), \
        "Enemy must flash red (fillColor: 0xff2222) when hit"


def test_battle_lunge_animation():
    """Hero must lunge toward enemy each round (tween on heroRect)."""
    src = _src()
    assert "_heroRect" in src and "tweens.add" in src, \
        "Hero lunge animation must be present on _heroRect"


def test_battle_post_outcome_updates_player_hp():
    """_showOutcome must write lastRound.hero_hp back to G.player.hp."""
    src = _src()
    assert "G.player.hp" in src, "_showOutcome must persist HP to G.player.hp"


def test_battle_post_outcome_updates_player_xp():
    """_showOutcome must add xp_reward to G.player.xp on victory."""
    src = _src()
    assert "G.player.xp" in src, "_showOutcome must persist XP to G.player.xp"


def test_battle_post_outcome_updates_player_gold():
    """_showOutcome must add gold_reward to G.player.gold on victory."""
    src = _src()
    assert "G.player.gold" in src, "_showOutcome must persist gold to G.player.gold"


def test_village_demo_production_rates():
    """demoVillage must include per_tick production data for at least 3 buildings."""
    src = _src()
    matches = re.findall(r"per_tick:\s*\d+", src)
    assert len(matches) >= 3, \
        "demoVillage must include per_tick production for at least 3 buildings"


def test_village_production_label_in_render():
    """VillageScene must render '+X type/tick' production label."""
    src = _src()
    assert "/tick" in src, \
        "VillageScene._renderVillage must render a '/tick' production rate label"


def test_village_dungeon_key_gate_check():
    """VillageScene must check player keys before entering dungeon."""
    src = _src()
    assert "_tryEnterDungeon" in src, "_tryEnterDungeon method must exist in VillageScene"
    assert "Need Dungeon Key" in src, "Must show 'Need Dungeon Key' when keys == 0"


def test_village_dungeon_key_decrement():
    """Entering dungeon must decrement keys optimistically."""
    src = _src()
    # keys = Math.max(0, keys - 1)
    assert "keys - 1" in src or "keys -= 1" in src, \
        "Entering dungeon must decrement G.player.keys by 1"


def test_village_enter_dungeon_label_when_has_key():
    """Button must say 'Enter Dungeon (-1 Key)' when player has keys."""
    src = _src()
    assert "Enter Dungeon (-1 Key)" in src, \
        "Dungeon button label must show key cost when player has keys"


def test_biome_system_defined():
    """WorldMapScene must have a biome system with multiple biome types."""
    src = _src()
    assert "BIOME_BASE" in src or "biomeBase" in src, "Biome base color array must exist"
    assert "BIOME_NAMES" in src or "biomeNames" in src, "Biome names array must exist"


def test_map_has_threat_pulse():
    """WorldMapScene must animate threat rings via _pulseGs."""
    src = _src()
    assert "_pulseGs" in src, "_pulseGs array for animated threat rings must exist"
    assert "setAlpha" in src, "Threat rings must pulse via setAlpha in update()"


def test_event_feed_on_map():
    """WorldMapScene must render a recent-events feed."""
    src = _src()
    assert "_renderEventFeed" in src, "WorldMapScene must render an event feed"
    assert "G.events" in src, "Event feed must read from G.events"


def test_g_add_event_defined():
    """G.addEvent must push to G.events and trim the list."""
    src = _src()
    assert "addEvent" in src, "G.addEvent must be defined"
    assert "G.events" in src, "G.events array must be maintained"


def test_g_add_event_called_on_dungeon_enter():
    """G.addEvent must be called when entering the dungeon."""
    src = _src()
    assert re.search(r"G\.addEvent\(.*[Ee]ntered.*dungeon", src), \
        "G.addEvent must record dungeon-enter event"


def test_market_key_purchase_increments_keys():
    """Buying a dungeon key in the market must increment G.player.keys."""
    src = _src()
    assert "G.player.keys" in src and 'o.type === "key"' in src, \
        "Market._buy must increment G.player.keys when buying a dungeon key"


def test_hud_shows_keys():
    """HUDScene must display dungeon key count."""
    src = _src()
    assert "Keys:" in src or '"keys"' in src, "HUD must show dungeon key count"
