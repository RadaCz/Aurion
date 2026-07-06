"""KROK 40: Event taxonomy as Single Source of Truth.

All event type constants used across the engine, UI, and tests.
This ensures that event type strings are consistent and refactorable.
"""

# Alliance events
ALLIANCE_CREATED = "alliance_created"
ALLIANCE_JOINED = "alliance_join"
ALLIANCE_LEFT = "alliance_leave"
ALLIANCE_KICKED = "alliance_member_kicked"
ALLIANCE_RENAMED = "alliance_renamed"
ALLIANCE_LEADER_TRANSFERRED = "alliance_leader_transferred"
ALLIANCE_ROLE_CHANGED = "alliance_role_changed"
ALLIANCE_INVITED = "alliance_invited"
ALLIANCE_INVITE_REVOKED = "alliance_invite_revoked"
ALLIANCE_INVITE_EXPIRED = "alliance_invite_expired"

# Market events
MARKET_OFFER_CREATED = "market_offer_created"
MARKET_OFFER_ACCEPTED = "market_offer_taken"  # Back-compat with existing events
MARKET_OFFER_EXPIRED = "market_offer_expired"
TRADE_COMMITTED = "TRADE_ACCEPT_COMMIT"  # Back-compat
TRADE_ACCEPT_REQUEST = "TRADE_ACCEPT_REQUEST"  # Back-compat

# Battle/Combat events
BATTLE_STARTED = "BATTLE_STARTED"
BATTLE_RESOLVED = "BATTLE_RESOLVED"
BATTLE_EVENT = "battle_event"

# Report/Replay events
REPORT_VIEWED = "report_viewed"  # UI-only tracking
REPLAY_VIEWED = "replay_viewed"  # UI-only tracking

# Expedition events
EXPEDITION_STARTED = "EXPEDITION_STARTED"
EXPEDITION_ARRIVED = "EXPEDITION_ARRIVED"
EXPEDITION_RESOLVED = "EXPEDITION_RESOLVED"

# Quest events
QUEST_REWARD_GRANTED = "QUEST_REWARD_GRANTED"

# Command events
COMMAND_REJECTED = "COMMAND_REJECTED"
COMMAND_APPLIED = "COMMAND_APPLIED"

# Event type groups (for UI filtering)
ALLIANCE_EVENTS = {
    ALLIANCE_CREATED,
    ALLIANCE_JOINED,
    ALLIANCE_LEFT,
    ALLIANCE_KICKED,
    ALLIANCE_RENAMED,
    ALLIANCE_LEADER_TRANSFERRED,
    ALLIANCE_ROLE_CHANGED,
    ALLIANCE_INVITED,
    ALLIANCE_INVITE_REVOKED,
    ALLIANCE_INVITE_EXPIRED,
}

# Shared treasury governance
ALLIANCE_TREASURY_EVENTS = {
    "ALLIANCE_TREASURY_SPENT",
}

MARKET_EVENTS = {
    MARKET_OFFER_CREATED,
    MARKET_OFFER_ACCEPTED,
    MARKET_OFFER_EXPIRED,
    TRADE_COMMITTED,
    TRADE_ACCEPT_REQUEST,
}

BATTLE_EVENTS = {
    BATTLE_STARTED,
    BATTLE_RESOLVED,
    BATTLE_EVENT,
}

REPORT_EVENTS = {
    BATTLE_RESOLVED,
    BATTLE_EVENT,
    EXPEDITION_RESOLVED,
}
