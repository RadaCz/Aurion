from pathlib import Path

from tests.play_client_src import play_client_js

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"

PLAY = play_client_js()


def _read(rel: str) -> str:
    return (WEB / rel).read_text(encoding="utf-8")


def test_build_queue_dock_wired():
    # UI-diet slice C: the build queue is folded into the consolidated Active Orders panel — the
    # dedicated dock element is gone and build_queue_dock.js self-suppresses into Active Orders.
    assert 'id="buildQueueDock"' not in PLAY
    assert "Subsumed by the consolidated Active Orders panel" in _read("js/build_queue_dock.js")
    assert "renderBuildQueueDock" in _read("js/app.js")


def test_center_field_split():
    # v711 decision update (owner brief): market + rally_point were PHANTOM
    # buildings — never in the canonical catalog, no live render path, nothing
    # required them. test_no_phantom_buildings_v1 now locks the inverse: every
    # UI building id must exist in the catalog. The center/field split itself
    # is still asserted here.
    village = _read("js/village.js")
    assert "village-field-cards" in village
    assert "village-center-cards" in village
    assert "renderCenterBuildingCards" in village
    store = _read("js/store.js")
    assert '"market"' not in store.split("const RES")[0], "phantom building must not return"
    assert '"rally_point"' not in store, "phantom building must not return"


def test_army_archer_gated():
    army = _read("js/army.js")
    assert "archerUnlocked" in army
    assert "renderArmyLocked" in army


def test_dock_nav_gate():
    assert "applyDockNavGate" in _read("js/coach.js")
    assert "shouldShowMarketDock" in _read("js/coach.js")


def test_construction_overlay():
    assert "village-construction-site" in _read("js/village.js")
