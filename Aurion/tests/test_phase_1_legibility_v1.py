"""LOCK (Phase 1 legibility, 2026-07-30) — the escalating stakes
are on-screen. Player MUST see strike N + cost projection + prep
options, not just discover them the hard way.

Owner strengthen 2026-07-30: "Fáze 1 není hotová, dokud hráč ty
stakes NEVIDÍ přicházet. Doplň legibilitu — incoming-threat clock
na očích + jasný signál 'strike N, další rána bolí víc' + prep CTA
(patrol / stáhni vojáky / postav zeď)."

Server side (retaliation_forecast_v1):
  1. Fresh player (0 strikes) sees next_strike=1 forecast: 1 building,
     0% siphon, band=mercy.
  2. After 1 absorbed strike: next=2 forecast, 2 buildings, 5% siphon,
     band=escalating.
  3. After 2 absorbed strikes: next=3 forecast, 3 buildings, 12%
     siphon, band=beatdown.
  4. Forecast reads the same JSON config the damage module reads —
     the two can never disagree.

Client side (active_orders.js + i18n):
  5. threatForecastChipHtml function exists in active_orders.js.
  6. ao-threat-forecast testid rendered when a threat row has a
     forecast.
  7. i18n keys exist in en.js + cs.js for strikeN / band labels /
     impact text / prep hints.

Definition of done: pending on Phase 1 was "stakes exist". Owner
called: "stakes visible = pending until player sees them".
"""

from __future__ import annotations

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


# ── server-side forecast projection ────────────────────────────────

def _forecast(strikes_absorbed: int) -> dict:
    from game.mvp.retaliation_forecast_v1 import build_retaliation_forecast
    world = {"retaliation_damage": {"strike_count_by_player": {"p1": int(strikes_absorbed)}}}
    return build_retaliation_forecast(world=world, player_id="p1", repo_root=ROOT)


def test_fresh_player_sees_mercy_band_v1() -> None:
    fc = _forecast(0)
    assert fc is not None, "PHASE 1 LEGIBILITY FAIL: forecast returned None for fresh player"
    assert fc["next_strike_number"] == 1
    ns = fc["next_strike"]
    assert int(ns["buildings"]) == 1, f"first-strike buildings should be 1 (tutorial mercy), got {ns['buildings']}"
    assert int(ns["resource_siphon_pct"]) == 0
    assert "mercy" in ns["band_label_key"]


def test_absorbed_one_shows_escalating_band_v1() -> None:
    fc = _forecast(1)
    assert fc["next_strike_number"] == 2
    ns = fc["next_strike"]
    assert int(ns["buildings"]) == 2
    assert int(ns["resource_siphon_pct"]) == 5
    assert "escalating" in ns["band_label_key"]


def test_absorbed_two_shows_beatdown_band_v1() -> None:
    fc = _forecast(2)
    assert fc["next_strike_number"] == 3
    ns = fc["next_strike"]
    assert int(ns["buildings"]) == 3
    assert int(ns["resource_siphon_pct"]) == 12
    assert "beatdown" in ns["band_label_key"]


def test_prep_options_carry_actionable_hints_v1() -> None:
    """Owner: prep CTA (patrol / stáhni vojáky / postav zeď)."""
    fc = _forecast(0)
    kinds = {opt["kind"] for opt in fc["prep_options"]}
    assert kinds == {"patrol", "recall_troops", "wall"}, (
        f"prep_options must offer patrol + recall + wall; got {kinds}"
    )
    for opt in fc["prep_options"]:
        assert opt.get("hint_key", "").startswith("threat.forecast.prep."), (
            f"prep hint_key must be i18n-keyed under threat.forecast.prep.*: {opt}"
        )


def test_forecast_and_damage_read_same_config_v1() -> None:
    """The forecast module MUST project the SAME bands the damage
    module applies. If they drift, players see one number and get
    hit by another."""
    from game.mvp.retaliation_forecast_v1 import _load_config as f_load
    from game.mvp.retaliation_damage_v1 import _load_config as d_load
    assert f_load(ROOT) == d_load(ROOT), (
        "PHASE 1 LEGIBILITY DIVERGENCE: forecast + damage modules read different config."
    )


# ── status wire ────────────────────────────────────────────────────

def test_status_cli_emits_retaliation_forecast_v1() -> None:
    """status_cli must call the forecast builder + emit the field."""
    src = (ROOT / "game" / "mvp" / "status_cli.py").read_text(encoding="utf-8")
    assert '"retaliation_forecast"' in src, (
        "status_cli no longer emits status.retaliation_forecast — the "
        "forecast chip on the client has nothing to render."
    )
    assert "_build_retaliation_forecast_or_none" in src, (
        "status_cli lost the fail-soft wrapper for the forecast build."
    )


# ── client wire ────────────────────────────────────────────────────

def test_active_orders_renders_forecast_chip_v1() -> None:
    src = (ROOT / "aurion_web" / "js" / "active_orders.js").read_text(encoding="utf-8")
    assert "function threatForecastChipHtml" in src, (
        "active_orders.js dropped threatForecastChipHtml — the forecast "
        "chip is not renderable."
    )
    assert 'data-testid="ao-threat-forecast"' in src, (
        "forecast chip lost its ao-threat-forecast testid."
    )
    assert "retaliation_forecast" in src, (
        "active_orders.js no longer reads S.status.retaliation_forecast."
    )
    # No inline onclick in the new render (canonical-UI XSS guard).
    start = src.find("function threatForecastChipHtml")
    end = src.find("function activeOrdersRowHtml", start)
    region = src[start:end] if end > start else src[start:]
    assert 'onclick="' not in region and "onclick='" not in region, (
        "PHASE 1 LEGIBILITY HYGIENE FAIL: forecast chip has inline onclick."
    )


# ── i18n wire ──────────────────────────────────────────────────────

def _i18n_bundle(name: str) -> str:
    return (ROOT / "aurion_web" / "i18n" / name).read_text(encoding="utf-8")


REQUIRED_KEYS = (
    "threat.forecast.strikeN",
    "threat.forecast.band.mercy",
    "threat.forecast.band.escalating",
    "threat.forecast.band.beatdown",
    "threat.forecast.impact.buildings",
    "threat.forecast.impact.res",
    "threat.forecast.impact.none",
    "threat.forecast.prep.patrol",
    "threat.forecast.prep.recall",
    "threat.forecast.prep.wall",
)


def test_en_i18n_has_forecast_keys_v1() -> None:
    en = _i18n_bundle("en.js")
    missing = [k for k in REQUIRED_KEYS if f'"{k}"' not in en]
    assert not missing, f"en.js missing forecast keys: {missing}"


def test_cs_i18n_has_forecast_keys_v1() -> None:
    cs = _i18n_bundle("cs.js")
    missing = [k for k in REQUIRED_KEYS if f'"{k}"' not in cs]
    assert not missing, f"cs.js missing forecast keys: {missing}"
