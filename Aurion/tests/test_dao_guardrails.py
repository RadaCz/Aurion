from __future__ import annotations


def test_dao_guardrails_reject_tax_out_of_bounds() -> None:
    from game.mvp.dao_guardrails import validate_proposal_guarded

    p = {
        "type": "PATCH_RULESET",
        "proposal_id": "p1",
        "created_by": "u1",
        "votes": {"yes": [], "no": []},
        "payload": {"diff": {"taxes": {"market": 0.99}}},
    }

    try:
        validate_proposal_guarded(proposal=p, now_tick=100, last_accepted_by_type={})
    except ValueError as e:
        assert "tax_out_of_bounds" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_dao_guardrails_enforce_cooldown() -> None:
    from game.mvp.dao_guardrails import validate_proposal_guarded

    p = {
        "type": "START_NEW_EPOCH",
        "proposal_id": "p2",
        "created_by": "u1",
        "votes": {"yes": [], "no": []},
        "payload": {},
    }

    try:
        validate_proposal_guarded(proposal=p, now_tick=100, last_accepted_by_type={"START_NEW_EPOCH": 90})
    except ValueError as e:
        assert "dao_cooldown" in str(e)
    else:
        raise AssertionError("expected ValueError")
