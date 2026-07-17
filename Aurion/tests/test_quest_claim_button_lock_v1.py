"""P0-adjacent guard: claimQuest() must hold its button-lock until the refresh
that hides the button actually fires (Round 5 investigation, 2026-07-14).

Owner reported quest rewards "claimable multiple times". Server tick-runner is
idempotent on all sibling paths (verified in code + parallel-API test), but
`aurion_web/js/quests.js` still had a race in the CLIENT lock:

    async function claimQuest(id){
      if(S.busy) return; S.busy=true;
      try{
        await apiPostConfirm("/api/game/quests/claim", {quest_id: id});
        setTimeout(async()=>{ ... refresh(true) ... }, 2400);   // hides button 2.4s later
      } finally { S.busy=false; }                                  // releases IMMEDIATELY
    }

`finally` runs as soon as `apiPostConfirm` awaits (~200ms). But the `refresh`
that would remove the still-visible "Claim reward" button is scheduled 2400ms
out. During the 2.2s gap the button is still on screen, S.busy=false, and a
second click enqueues a second CLAIM_REWARD command. Server dedups so the
economic reward is minted only once — but N clicks fire N toast animations
("Reward claimed!"), which reads to a player as "I claimed N times". This is
the surface consistent with owner's report ("Odměny za questy jdou vyzvednout
VÍCEKRÁT"): visible multi-claim, real single mint.

The fix: keep S.busy=true across the setTimeout so the deferred refresh
releases the lock after the button is actually gone. This guard asserts the
lock structure, not the exact wire — it fails if a future edit reverts the
lock or drops the deferred release.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTS_JS = ROOT / "aurion_web" / "js" / "quests.js"


def _claim_body() -> str:
    """Extract the body of `async function claimQuest(id){...}` from quests.js."""
    src = QUESTS_JS.read_text(encoding="utf-8")
    m = re.search(
        r"async\s+function\s+claimQuest\s*\([^)]*\)\s*\{(.+?)\n\}",
        src,
        re.DOTALL,
    )
    assert m, f"claimQuest not found in {QUESTS_JS}"
    return m.group(1)


def test_claim_quest_still_has_busy_guard_v1() -> None:
    """Premise-guard: the fix depends on S.busy still being the outer lock."""
    body = _claim_body()
    # CONTRACT-4 (46fcd2d) replaced the silent `if(S.busy) return` with
    # busyGate() — same outer S.busy lock, plus a toast instead of a silent
    # drop. Either form satisfies this premise.
    assert re.search(r"if\s*\(\s*(S\.busy|busyGate\(\))\s*\)\s*return", body), (
        "claimQuest() no longer guards on S.busy/busyGate — premise stale"
    )
    assert "S.busy=true" in body.replace(" ", ""), (
        "claimQuest() no longer sets S.busy=true — premise stale"
    )


def test_claim_quest_holds_lock_until_deferred_refresh_v1() -> None:
    """The fix: `S.busy = false` MUST NOT run before the deferred refresh
    that hides the button. RUNTIME ORDERING matters here — setTimeout schedules
    a future callback; the outer `finally` runs IMMEDIATELY. So detecting the
    bug means: is there both (a) a `setTimeout(...,>=1000)` deferring work, AND
    (b) an outer function-level `finally { S.busy=false }` that runs BEFORE
    that timer fires? Position-of-tokens is misleading; we need to know whether
    the release is INSIDE or OUTSIDE the setTimeout callback.
    """
    body = _claim_body()

    # Find every `setTimeout(async()=>{...}, N)` block; return (start,end)
    # position ranges of each callback body (open-brace-end .. close-brace-start).
    def _timeout_callback_ranges(src: str) -> list[tuple[int, int]]:
        out = []
        for m in re.finditer(r"setTimeout\s*\(\s*(?:async\s*)?\(\s*\)\s*=>\s*\{", src):
            start = m.end()  # first char after the opening `{`
            depth = 1
            i = start
            while i < len(src) and depth > 0:
                if src[i] == "{":
                    depth += 1
                elif src[i] == "}":
                    depth -= 1
                i += 1
            if depth == 0:
                out.append((start, i - 1))  # exclude the closing `}`
        return out

    all_releases = list(re.finditer(r"S\.busy\s*=\s*false", body))
    assert all_releases, "claimQuest() no longer releases S.busy — regression?"

    timeout_ranges = _timeout_callback_ranges(body)

    def _in_any_timeout(pos: int) -> bool:
        for lo, hi in timeout_ranges:
            if lo <= pos < hi:
                return True
        return False

    releases_outside_timeout = sum(1 for m in all_releases if not _in_any_timeout(m.start()))

    # Any setTimeout that defers by >=1000ms (screens the button visibly).
    # We look for the delay integer just before a closing `)` at the end of a
    # setTimeout call — matches `..., 2400)` regardless of nested parens in the
    # arrow-function argument.
    has_deferred_timeout = bool(
        re.search(r"setTimeout\s*\(", body)
        and re.search(r",\s*(\d{4,})\s*\)", body)
    )

    # Bug shape: deferred timeout exists AND >=1 release is outside every
    # timeout callback (i.e., in the outer function scope — likely the finally).
    # Exception: an error-path release inside a `catch { ... return; }` is fine.
    if has_deferred_timeout and releases_outside_timeout > 0:
        # Confirm at least one outer release is NOT the error-path shape
        outer_positions = []
        for m in all_releases:
            pos = m.start()
            if not _in_any_timeout(pos):
                # Widen window — the buggy `finally { S.busy=false }` shape is far
                # from any `catch(e)` on the same line, but an error-path
                # `catch(e){ ...; S.busy=false; return; }` has both keywords
                # within ~200 chars.
                window = body[max(0, pos - 200) : pos + 80]
                is_error_return = "return" in window and ("catch" in window or "err" in window.lower())
                if not is_error_return:
                    outer_positions.append(pos)
        if outer_positions:
            raise AssertionError(
                "claimQuest() BUG: `S.busy = false` runs in the outer function "
                "scope (likely finally) — it fires IMMEDIATELY after "
                "apiPostConfirm resolves (~200ms). But a setTimeout defers the "
                "refresh that hides the 'Claim reward' button by 1.2-2.4s. "
                "During that gap the button stays clickable and rapid clicks "
                "queue extra API calls + 'Reward claimed' toasts. Server "
                "dedups so no economic double-mint, but player-visible noise "
                "matches owner's Round-5 report. Fix: move `S.busy = false` "
                "INTO the setTimeout callback's finally, after refresh.\n\n"
                "Current body:\n" + body[:800]
            )
