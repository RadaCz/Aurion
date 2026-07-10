"""v707 — Product Truth Rebase: guard against documentation epoch drift."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(p: str) -> str:
    return (ROOT / p).read_text(encoding="utf-8")


def test_current_product_truth_exists():
    txt = read("docs/product/PRODUCT_TRUTH.md")
    assert "VS1_TRAVIAN_CORE_FEEL" in txt
    assert "aurion_web/play.html" in txt
    assert "What not to work on now" in txt


def test_travian_core_feel_gate_exists():
    txt = read("docs/product/TRAVIAN_CORE_FEEL_GATE.md")
    assert "TRAVIAN_CORE_FEEL" in txt
    assert "Victory overlay" in txt
    assert "one primary cta" in txt.lower()


def test_golden_loop_contract_distinguishes_mvp():
    txt = read("docs/product/GOLDEN_LOOP_CONTRACT.md")
    assert "Golden Loop is a proof, not the whole product" in txt
    assert "MVP Core Baseline" in txt
    assert "Vertical Slice" in txt


def test_status_points_to_current_truth():
    txt = read("docs/STATUS.md")
    assert "product/PRODUCT_TRUTH.md" in txt
    assert "VS1_TRAVIAN_CORE_FEEL" in txt
    assert "v708" in txt


def test_old_mvp_is_marked_core_baseline_not_current_scope():
    txt = read("docs/MVP.md")
    assert "MVP CORE BASELINE" in txt
    assert "not the current player-product scope" in txt.lower()
    assert "single truth of MVP gameplay scope" not in txt


def test_game_ui_map_no_longer_claims_telegram_primary():
    txt = read("docs/GAME_UI_MAP.md")
    assert "Telegram Mini App (primary)" not in txt
    assert "aurion_web/play.html" in txt
