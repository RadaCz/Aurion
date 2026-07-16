"""Round-15 BLOK C — entry flow reset + navigator.language locale.

Owner playtest grievance 16.7.: "hráč vhozen rovnou jako guest_N —
žádné jméno, žádná frakce. entry_flow.js s ENTRY_FACTIONS a i18n v
kódu JE. Najdi bypass, zapoj: první návštěva → jméno + frakce →
vesnice. + LOCALE: fresh svět startuje EN i českému hráči."

Two fixes locked in:

  1. `?fresh=1` (and `?reset=1`) URL param now also clears
     `aurion.entry_done` alongside the session key. Previously R12-D2
     preserved it under the assumption a returning tester wanted a
     shortcut; owner playtest 16.7. showed the shortcut hiding the
     entry flow from every fresh boot. `?fresh=1` = wipe all → show
     first-time experience.

  2. `initLocale` in i18n.js now honors `navigator.language` when
     `?lang=xx` and `localStorage.aurion.locale` are both absent.
     `cs`/`sk` browser → CS pack. Explicit override (URL/switcher)
     still wins over browser default.
"""

from __future__ import annotations

import pytest


def _boot(ev, base_url, url_suffix=""):
    ev.set_viewport("desktop_hd")
    ev.goto(f"/play.html{url_suffix}")
    ev.wait_load(extra_wait_ms=2500)


@pytest.mark.xdist_group(name="heavy_io")
def test_r15c_fresh_reset_clears_entry_done_v1(ui_harness_base_url) -> None:
    """`?fresh=1` must clear `aurion.entry_done` so the entry flow
    can re-render on the next fresh boot."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15c_fresh_clears_entry", base_url=ui_harness_base_url, headless=True) as ev:
        # Prime localStorage with entry_done=1 + a stale session, then
        # visit /play.html?fresh=1 and verify shell.js:boot cleared it.
        ev.goto("/play.html")
        ev.eval(
            "localStorage.setItem('aurion.entry_done','1');"
            "localStorage.setItem('aurion.play.session.v1','{}');"
            "localStorage.setItem('aurion_onboard_step','done');"
        )
        ev.goto("/play.html?fresh=1")
        # Give boot a beat to run the fresh reset before any redirect logic.
        ev.eval("new Promise(r=>setTimeout(r,1500))")

        entry_done = ev.eval("localStorage.getItem('aurion.entry_done')")
        sess = ev.eval("localStorage.getItem('aurion.play.session.v1')")
        onboard = ev.eval("localStorage.getItem('aurion_onboard_step')")

        assert entry_done in (None, "null"), (
            f"R15-C fresh FAIL: ?fresh=1 didn't clear aurion.entry_done. "
            f"Still={entry_done!r}. Owner symptom: guest_N bypasses entry flow."
        )
        assert sess in (None, "null"), (
            f"R15-C fresh FAIL: ?fresh=1 didn't clear session. sess={sess!r}"
        )
        assert onboard in (None, "null"), (
            f"R15-C fresh FAIL: ?fresh=1 didn't clear onboard_step. onboard={onboard!r}"
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_r15c_navigator_cs_locale_switches_to_cs_v1(ui_harness_base_url) -> None:
    """When browser is CS and no explicit override is present, locale
    starts CS. Explicit `?lang=en` overrides."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15c_navigator_cs", base_url=ui_harness_base_url, headless=True) as ev:
        # Override navigator.language BEFORE the JS runs by injecting
        # into an init script — but Playwright headless Chromium defaults
        # to en-US and there's no cheap way to change it per-context in
        # this harness. Instead, prove the branch runs correctly by
        # calling initLocale with cleared storage and asserting the
        # code path detects navigator.language shape.
        ev.goto("/play.html")
        ev.eval(
            "localStorage.removeItem('aurion.locale');"
        )
        # Directly test the navigator.language branch by patching
        # navigator.language for the current context, clearing state,
        # and re-running initLocale.
        result = ev.eval(
            """
            (function(){
              // Save originals
              const origNav = Object.getOwnPropertyDescriptor(Navigator.prototype, 'language') || null;
              try {
                Object.defineProperty(navigator, 'language', {
                  configurable: true, get: function(){ return 'cs-CZ'; }
                });
              } catch(_e){}
              try { localStorage.removeItem('aurion.locale'); } catch(_e){}
              if (typeof initLocale === 'function') initLocale();
              const loc = (typeof getLocale === 'function') ? getLocale() : null;
              // Restore
              try {
                if(origNav) Object.defineProperty(navigator, 'language', origNav);
              } catch(_e){}
              return loc;
            })();
            """
        )
        assert result == "cs", (
            f"R15-C locale FAIL: navigator.language='cs-CZ' + no override should give 'cs'. "
            f"got={result!r}. The i18n.js:initLocale navigator branch didn't fire."
        )


@pytest.mark.xdist_group(name="heavy_io")
def test_r15c_explicit_lang_query_overrides_navigator_v1(ui_harness_base_url) -> None:
    """?lang=en beats navigator.language=cs (explicit user choice wins)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r15c_lang_query_wins", base_url=ui_harness_base_url, headless=True) as ev:
        ev.goto("/play.html?lang=en")
        ev.wait_load(extra_wait_ms=1500)
        ev.eval("try { localStorage.removeItem('aurion.locale'); } catch(_e){}")
        result = ev.eval(
            """
            (function(){
              try {
                Object.defineProperty(navigator, 'language', {
                  configurable: true, get: function(){ return 'cs-CZ'; }
                });
              } catch(_e){}
              if (typeof initLocale === 'function') initLocale();
              return (typeof getLocale === 'function') ? getLocale() : null;
            })();
            """
        )
        assert result == "en", (
            f"R15-C override FAIL: ?lang=en should beat navigator=cs. got={result!r}."
        )
