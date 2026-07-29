"""LOCK (Phase C7, 2026-07-29): the founding path must never hang without
a user-facing failure. Playtester finding 2026-07-29: on a bloated
`serve_and_smoke` workdir, `POST /api/game/beta/start` took 30-120 s or
502'd, and `startFreshSession` awaited that fetch with no timeout — so the
UI showed `bootMsg = "Founding village…"` forever, no retry, no error.

Blast radius re-derived from the running preview 2026-07-29: fresh workdir
returns ~6.5 s (long, but resolves). The hang is specific to a bloated
workdir. Fix is required regardless of trigger — workdirs bloat in
production too (rate limiting, slow migrations, cold containers).

Pins (checked by reading aurion_web/js/api.js as text):
  1. `startFreshSession` uses `AbortController` on the beta/start fetch;
  2. There is a numeric setTimeout on that controller (finite deadline);
  3. The thrown error on timeout / server-error is i18n-keyed via
     `beta_start_*` (so `boot()`'s catch surfaces localized copy, not a
     raw `AbortError`);
  4. `shell.js` boot catch still shows the retry button — that already
     existed; this asserts nothing weakened it.
  5. English + Czech i18n both carry the timeout / retry copy.
"""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _api_js() -> str:
    return (ROOT / "aurion_web" / "js" / "api.js").read_text(encoding="utf-8")


def _shell_js() -> str:
    return (ROOT / "aurion_web" / "js" / "shell.js").read_text(encoding="utf-8")


def _start_fresh_session_body() -> str:
    src = _api_js()
    m = re.search(r"async\s+function\s+startFreshSession\s*\([^)]*\)\s*\{", src)
    assert m, "startFreshSession not found in api.js"
    # Match the balanced function body by brace-count.
    i = m.end() - 1
    depth = 0
    end = None
    for j in range(i, len(src)):
        c = src[j]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = j + 1
                break
    assert end is not None, "startFreshSession body did not close"
    return src[m.start():end]


def test_start_fresh_session_uses_abort_controller_v1() -> None:
    body = _start_fresh_session_body()
    assert "AbortController" in body, (
        "startFreshSession does not use AbortController — a stalled "
        "fetch will leave the boot spinner up forever (playtester finding "
        "2026-07-29 BLOCKS-LOOP)"
    )


def test_start_fresh_session_has_finite_timeout_v1() -> None:
    body = _start_fresh_session_body()
    # Look for `setTimeout(..., <number>)` where <number> is bounded.
    m = re.search(r"setTimeout\s*\(\s*[^,]+,\s*(\d+)\s*\)", body)
    assert m, (
        "startFreshSession lacks a setTimeout deadline on the beta/start "
        "fetch — hang recovery is impossible"
    )
    ms = int(m.group(1))
    # Fresh workdir measured ~6.5 s (2026-07-29). Deadline must comfortably
    # exceed that for legit slow starts, but stay under a minute so the
    # player isn't held hostage on a hang.
    assert 10_000 <= ms <= 60_000, (
        f"beta/start abort deadline {ms} ms is outside the sane 10-60 s "
        f"window; fresh workdir needs ~6.5 s, hang recovery within a minute"
    )


def test_start_fresh_session_surfaces_timeout_via_i18n_key_v1() -> None:
    # On abort / server error, the thrown message must be a stable slug
    # (`beta_start_timeout` or `beta_start_upstream`) so boot()'s catch
    # can map it to Czech copy via t("common.bootFailed", {msg}). Raw
    # "AbortError" leaking into player copy is the shape this guards.
    body = _start_fresh_session_body()
    assert "beta_start_timeout" in body, (
        "startFreshSession abort path must throw a `beta_start_timeout` "
        "sentinel so boot()'s catch can localize it"
    )


def test_boot_catch_shows_retry_button_v1() -> None:
    # Regression guard: shell.js boot's catch already renders a retry
    # button. This test asserts it stays that way after C7.
    src = _shell_js()
    m = re.search(r"async\s+function\s+boot\s*\(", src)
    assert m, "boot() not found in shell.js"
    tail = src[m.start():]
    assert "common.retry" in tail and "location.reload" in tail, (
        "boot()'s catch no longer renders a retry button — a hang or "
        "500 would strand the player with no recovery"
    )


def test_boot_failed_i18n_copy_present_in_both_locales_v1() -> None:
    for locale in ("en", "cs"):
        text = (ROOT / "aurion_web" / "i18n" / f"{locale}.js").read_text(encoding="utf-8")
        assert '"common.bootFailed"' in text, f"{locale}.js missing common.bootFailed"
        assert '"common.retry"' in text, f"{locale}.js missing common.retry"
        # C7 adds a specific timeout message so a player who sees the
        # retry screen knows WHY (not just "boot failed: AbortError").
        assert '"beta.start.timeout"' in text, (
            f"{locale}.js missing beta.start.timeout — the founding "
            f"timeout error would surface as a raw slug in the retry panel"
        )
