"""Round-15 KROK 0a — server-boot cache-bust proof.

Owner playtest recurring symptom (R11..R14, 3× reported): "green
tests, still broken for owner". Root cause: browser JS-engine memory
cache. Cache-Control: no-store handles the HTTP layer, but a live
tab that loaded play.html BEFORE a server restart keeps executing
the old JS from its in-memory module cache. The `?v=v708` cache-bust
token in play.html was static — never advanced across launcher
restarts, so even a hard-refresh (Ctrl+F5) sometimes returned the
same script URLs the tab already had parsed.

Fix (clients/game_api/service.py):
  * Module-level `_CACHE_BUST_TOKEN = f"b{int(time.time()*1000)}"`
    computed ONCE per server process (stable within one page load;
    changes on every server restart).
  * `_rewrite_cache_bust(html_bytes)` regex-swaps every `?v=<x>` in
    served HTML to `?v=<boot_token>`.
  * `_serve_static_if_configured` applies the rewrite to any
    `text/html` response before send.

This test proves the invariant:
  1. Two GET /play.html requests to the SAME server return the SAME
     boot token (stable within one process).
  2. Every `?v=` token in the response body matches the boot token
     (no static v708 leaks through).
  3. The boot token isn't literally "v708" (would defeat the fix).
"""

from __future__ import annotations

import re

import pytest


@pytest.mark.xdist_group(name="heavy_io")
def test_cache_bust_token_stable_within_process_and_replaces_static_v1(ui_harness_base_url) -> None:
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15_cache_bust", base_url=ui_harness_base_url, headless=True) as ev:
        # Fetch play.html twice via raw HTTP (not through the browser —
        # we want to inspect the bytes the server sent, not what
        # Playwright's HTMLParser re-serialized). http.client per
        # test_test_hygiene_guards ("standardize on http.client helpers").
        import http.client
        from urllib.parse import urlsplit
        u = urlsplit(ui_harness_base_url)
        def _fetch_play() -> str:
            conn = http.client.HTTPConnection(u.hostname, u.port, timeout=10)
            try:
                conn.request("GET", "/play.html")
                resp = conn.getresponse()
                return resp.read().decode("utf-8", errors="replace")
            finally:
                conn.close()
        body1 = _fetch_play()
        body2 = _fetch_play()

        # Extract all ?v= tokens from both bodies
        tokens1 = set(re.findall(r'\?v=([^"\'#& ]+)', body1))
        tokens2 = set(re.findall(r'\?v=([^"\'#& ]+)', body2))

        # STEP 1: at least one ?v= token must exist (play.html links assets)
        assert tokens1, f"R15 KROK 0a FAIL: no ?v= cache-bust tokens found in play.html body — the pattern is gone. body preview: {body1[:400]!r}"

        # STEP 2: every token in a single response is IDENTICAL
        # (all script/link tags share the same boot token)
        assert len(tokens1) == 1, (
            f"R15 KROK 0a FAIL: play.html has MULTIPLE distinct ?v= tokens: "
            f"{tokens1!r}. Rewrite should collapse them all to the boot token."
        )

        # STEP 3: same server process returns the SAME token on two hits
        # (stability within one process — a page reload gets consistent URLs)
        assert tokens1 == tokens2, (
            f"R15 KROK 0a FAIL: cache-bust token changed between two requests to the "
            f"same server. Expected stable-within-process, got {tokens1!r} then {tokens2!r}. "
            f"This would break page-refresh (browser re-fetches, wastes bandwidth)."
        )

        # STEP 4: token isn't literally the old static "v708" (would mean
        # the rewrite didn't fire).
        token = next(iter(tokens1))
        assert token != "v708", (
            f"R15 KROK 0a FAIL: token is still 'v708' — the rewrite didn't apply. "
            f"The server-boot _CACHE_BUST_TOKEN should have replaced it."
        )
        # Format sanity: boot token is `b<millis>`, e.g. b1721060000123
        assert re.fullmatch(r"b\d{10,}", token), (
            f"R15 KROK 0a FAIL: token format unexpected: {token!r} "
            f"(expected 'b<millis>' from `f\"b{{int(time.time()*1000)}}\"`)."
        )
