"""Guard: the disabled build/train CTA "not enough resource" reason must be i18n, not a Czech literal.

player_flow_actions_v1.disabled_reason returned a hardcoded Czech f-string "málo {k} ({have}/{need})",
assigned to the action's player-visible disabled_reason and rendered raw by the canonical UI — so the
EN locale leaked Czech ("málo clay") on a disabled build CTA (playtest finding #32). English is SSOT:
the reason must be a structured disabled_reason_key + params (client resolves per locale) with an
English fallback string, never a Czech literal.
"""

from game.mvp.player_flow_actions_v1 import disabled_reason, enrich_action_economy


def test_disabled_reason_string_is_english_not_czech():
    action = {"id": "build_warehouse", "enabled": True, "cost": {"clay": 100}}
    dr = disabled_reason(action, resources={"clay": 10})
    assert dr is not None
    assert "málo" not in dr.lower(), f"Czech literal leaked into EN-SSOT reason: {dr!r}"
    assert dr == "Not enough clay (10/100)"


def test_enrich_emits_structured_i18n_key_and_params():
    # enrich recomputes the real build cost, so assert the STRUCTURE, not a specific resource.
    action = {"id": "build_warehouse", "enabled": True, "cost": {"clay": 100}}
    out = enrich_action_economy(action, resources={})  # can afford nothing
    # The player-visible fallback string stays English SSOT (no Czech).
    dr = (out.get("disabled_reason") or "")
    assert "málo" not in dr.lower(), f"Czech literal leaked: {dr!r}"
    assert dr.startswith("Not enough "), f"expected English fallback, got {dr!r}"
    # Structured key + params so the client localizes (EN "Not enough" / CS "Málo").
    assert out.get("disabled_reason_key") == "flow.reason.insufficient_resource"
    params = out.get("disabled_reason_params") or {}
    assert set(params) == {"res", "have", "need"}, f"unexpected params: {params!r}"
    assert isinstance(params.get("res"), str) and params.get("res")
    assert int(params["have"]) < int(params["need"])
    assert out.get("enabled") is False
