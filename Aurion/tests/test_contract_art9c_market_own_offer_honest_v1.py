"""CONTRACT art. 9 D — the market modal must not offer a dead Accept.

Universal standard 1 (no dead CTA) + 4 (nothing lies, no raw codes).

Playtester CONTRACT AUDIT 2026-07-17 (iteration 3), CONTRACT-9b verdict:
the player's OWN offer rendered with an "Accept" button; clicking it died
with 400 cannot_accept_own_offer and the raw code leaked into the toast.

Root cause (write/read field mismatch, the round's recurring class): the
server's offer field is `creator_id`, the client's own-offer check read
`seller_id || player_id` — `mine` was never true, so the "yours" chip
never showed and the Accept button always rendered.

Pins:
  1. market.js own-offer detection includes creator_id;
  2. the reject codes the market accept path can emit have i18n copy in
     BOTH locales (no raw code reaches a toast).
"""

from __future__ import annotations

import re
from pathlib import Path

MARKET_JS = Path("aurion_web") / "js" / "market.js"
EN_JS = Path("aurion_web") / "i18n" / "en.js"
CS_JS = Path("aurion_web") / "i18n" / "cs.js"


def test_own_offer_detection_reads_creator_id_v1():
    src = MARKET_JS.read_text(encoding="utf-8")
    m = re.search(r"const\s+mine\s*=\s*String\(([^)]*)\)", src)
    assert m, "own-offer detection (const mine=...) not found in market.js"
    assert "creator_id" in m.group(1), (
        "CONTRACT art.9 FAIL: the own-offer check does not read creator_id "
        "(the field the server actually sends) — the player's own offer "
        "renders a dead Accept that 400s with cannot_accept_own_offer "
        "(iter-3, CONTRACT-9b verdict)."
    )


def test_market_reject_codes_have_i18n_copy_v1():
    en = EN_JS.read_text(encoding="utf-8")
    cs = CS_JS.read_text(encoding="utf-8")
    for code in ("cannot_accept_own_offer", "offer_expired",
                 "missing_village", "market_building_required"):
        key = f'"reject.{code}"'
        assert key in en, (
            f"CONTRACT std.4 FAIL: {key} missing in en.js — the raw code "
            f"leaks into the toast (iter-3 evidence)."
        )
        assert key in cs, f"CONTRACT std.6 FAIL: {key} missing in cs.js."
