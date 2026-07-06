import pytest


def test_item_registry_blocks_gear_keys_even_if_template_tradeable(monkeypatch):
    # Even if a registry template were misconfigured as tradeable, Gear Law must still forbid
    # trading gear keys through the fungible item market.
    from game.mvp import item_registry as m

    # Create a fake template that matches exactly and is marked tradeable.
    fake = m.ItemTemplate(
        kind="exact",
        id="wall_spikes_t1",
        prefix=None,
        type="equipment",
        tradeable=True,
        sources=tuple(),
        caps={},
        effects={},
    )

    monkeypatch.setattr(m, "resolve_template", lambda _item_id: fake)

    with pytest.raises(AssertionError) as ei:
        m.require_tradeable_item_id("wall_spikes_t1")

    assert "ITEM_REGISTRY_GEAR_TRADE_FORBIDDEN_SQUAD" in str(ei.value)


def test_item_registry_blocks_hero_gear_templates_even_if_template_tradeable(monkeypatch):
    # Hero gear templates must also be forbidden from the fungible item market.
    # This guards against accidental registry misconfiguration.
    from game.mvp import item_registry as m

    fake = m.ItemTemplate(
        kind="exact",
        id="helmet_common",
        prefix=None,
        type="equipment",
        tradeable=True,
        sources=tuple(),
        caps={},
        effects={},
    )

    monkeypatch.setattr(m, "resolve_template", lambda _item_id: fake)

    with pytest.raises(AssertionError) as ei:
        m.require_tradeable_item_id("helmet_common")

    assert "ITEM_REGISTRY_GEAR_TRADE_FORBIDDEN_HERO" in str(ei.value)
