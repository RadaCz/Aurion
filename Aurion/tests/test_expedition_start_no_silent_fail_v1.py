"""P1-11 guard: `doExpeditionStart()` must never fail silently (Round 5).

Owner reported (2026-07-14): "Expedici nejde spustit z expedičního okna — stejná
třída jako 46d4e94 z 12.7." That earlier commit fixed a sibling silent-return
in `openActiveExpeditionModal()`; this guard closes the two silent-failure
paths that remained in `doExpeditionStart()`:

  1. `expeditionId` falsy → server rejects empty ID with no toast; the button
     appears clicked but nothing happens (dead-end for the player).
  2. `r.ok === false` on the API response → no toast, no feedback; button
     "worked" from the player's POV but the expedition never started.

The fix adds explicit `toast(t("expedition.startErr", ...))` at both branches.
This test parses the source of `doExpeditionStart` and asserts both error toasts
exist textually — a future edit that reverts to the silent shape fails here
rather than in the next playtest.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP_JS = ROOT / "aurion_web" / "js" / "expedition.js"


def _start_body() -> str:
    src = EXP_JS.read_text(encoding="utf-8")
    m = re.search(
        r"async\s+function\s+doExpeditionStart\s*\([^)]*\)\s*\{(.+?)\n\}",
        src,
        re.DOTALL,
    )
    assert m, f"doExpeditionStart not found in {EXP_JS}"
    return m.group(1)


def test_empty_id_surfaces_toast_v1() -> None:
    """If `expeditionId` is empty/falsy, the function MUST toast an error
    before returning — silent return here is the bug shape owner reported."""
    body = _start_body()

    # Strip line comments so an explanatory comment header doesn't push the
    # actual guard past our search window.
    body_nocomments = re.sub(r"//[^\n]*", "", body)
    # Look at the part before the first `try{` — the guard must fire before
    # any network call.
    try_pos = body_nocomments.find("try{")
    head = body_nocomments[: try_pos if try_pos > 0 else 800]

    has_empty_check = bool(
        re.search(r"!expId|!expeditionId|!\s*String\s*\(\s*expeditionId", head)
    )
    has_toast = "toast(" in head
    has_return = "return" in head

    assert has_empty_check, (
        "doExpeditionStart no longer guards against empty expeditionId — "
        "server will reject the empty command silently. Restore the "
        "`if(!expId){ toast(...); return; }` early-exit."
    )
    assert has_toast and has_return, (
        "doExpeditionStart's empty-id guard no longer toasts before returning. "
        "This is exactly the silent-failure shape that made 'Start expedition' "
        "look broken (owner Round-5 report 2026-07-14). Add a toast() call to "
        "the empty-id early-exit."
    )


def test_not_ok_response_surfaces_toast_v1() -> None:
    """If the API response is `{ok:false}`, the function MUST toast an error.
    Silent fall-through past `if(r&&r.ok){...}` is the bug shape."""
    body = _start_body()

    # The success block starts with `if(r&&r.ok){` (or similar). After it must
    # come an `else` that toasts. Assert an `else` branch exists between the
    # success check and the outer `catch`.
    ok_block_start = re.search(r"if\s*\(\s*r\s*&&\s*r\.ok\s*\)\s*\{", body)
    assert ok_block_start, (
        "doExpeditionStart no longer checks r.ok — response contract changed?"
    )

    # Walk forward from ok_block_start to find the matching close brace, then
    # look for an else with a toast.
    start = ok_block_start.end()
    depth = 1
    i = start
    while i < len(body) and depth > 0:
        if body[i] == "{":
            depth += 1
        elif body[i] == "}":
            depth -= 1
        i += 1
    tail = body[i : i + 300]  # a bit after the closing brace

    has_else_toast = bool(re.search(r"\belse\s*\{[^{}]*?toast\s*\(", tail))
    assert has_else_toast, (
        "doExpeditionStart falls through silently when r.ok is false — no "
        "toast fires, no feedback to the player. This is the exact shape "
        "owner flagged in Round-5 (P1-11: 'Expedici nejde spustit z "
        "expedičního okna'). Add an `else { toast(t('expedition.startErr', "
        "{msg: reason})); }` after the success block."
    )


def test_i18n_key_used_exists_v1() -> None:
    """Every error path uses `expedition.startErr` — confirm the key exists
    in both EN + CS locales (i18n SSOT rule)."""
    en = (ROOT / "aurion_web" / "i18n" / "en.js").read_text(encoding="utf-8")
    cs = (ROOT / "aurion_web" / "i18n" / "cs.js").read_text(encoding="utf-8")
    assert '"expedition.startErr"' in en, "expedition.startErr missing from en.js"
    assert '"expedition.startErr"' in cs, "expedition.startErr missing from cs.js"
