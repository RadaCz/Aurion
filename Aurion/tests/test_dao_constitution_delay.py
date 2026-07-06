from __future__ import annotations


def test_dao_constitution_blocks_unknown_type_when_enabled() -> None:
    from game.mvp.dao_guardrails import DaoGuardrailsConfig, validate_proposal_guarded

    # Use a base-schema-allowed type but disallow it via constitution.
    p = {
        "type": "START_NEW_EPOCH",
        "proposal_id": "pX",
        "created_by": "u1",
        "votes": {"yes": [], "no": []},
        "payload": {},
        "enact_tick": 999,
        "enact_season_id": 2,
    }
    cfg = DaoGuardrailsConfig(enforce_constitution=True, allowed_types=("PATCH_RULESET",))
    try:
        validate_proposal_guarded(proposal=p, now_tick=0, last_accepted_by_type={}, config=cfg)
    except ValueError as e:
        assert "dao_type_not_allowed" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_dao_delay_window_enforced_when_enabled() -> None:
    from game.mvp.dao_guardrails import DaoGuardrailsConfig, validate_proposal_guarded

    p = {
        "type": "PATCH_RULESET",
        "proposal_id": "pD",
        "created_by": "u1",
        "votes": {"yes": [], "no": []},
        "payload": {"diff": {"taxes": {"market": 0.1}}},
        "enact_tick": 105,
        "enact_season_id": 2,
    }
    cfg = DaoGuardrailsConfig(enforce_delay_window=True, enact_delay_ticks=20)
    try:
        validate_proposal_guarded(proposal=p, now_tick=100, last_accepted_by_type={}, config=cfg)
    except ValueError as e:
        assert "dao_enact_delay" in str(e)
    else:
        raise AssertionError("expected ValueError")
