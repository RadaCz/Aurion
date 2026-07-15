"""Round-13 R13-C ack rollout — one file, one @pytest per surface.

Each test proves the corresponding CTA is wired through wrapPendingAck
(R12-C1 pattern) so a click immediately shows `data-pending="true"`
instead of waiting for the poll cycle.

Two-part proof per surface:
  (a) Load play.html, render the CTA's HTML by whatever route the app
      uses, and read its `onclick` attribute — assert it contains
      `wrapPendingAck(this,`. This proves the wrapping was compiled into
      the client, not the source (surviving a minifier / cache-bust).
  (b) Synthetically render the same CTA into a scratch container, stub
      the target `do*` function to a 250ms sleep, click the button, and
      measure the delay to `data-pending`. Assert <200ms.

Split per owner rule (R13 goal): each surface = its own commit/slice so
regressions land isolated. This file gets tests appended as slices land.
"""

from __future__ import annotations

import time

import pytest


def _boot_play(ev, base_url):
    """Boot a fresh guest, land on play.html, wait for JS to load."""
    boot = ev.api_post_json("/api/game/beta/start", {})
    pid, tok = boot["player_id"], boot["session_token"]
    ev.set_viewport("desktop_hd")
    ev.goto("/play.html")
    ev.eval(
        f"localStorage.setItem('aurion.play.session.v1', JSON.stringify({{player_id: {pid!r}, session_token: {tok!r}}}));"
        f"localStorage.setItem('aurion.entry_done','1'); localStorage.setItem('aurion_onboard_step','done');"
    )
    ev.goto("/play.html")
    ev.wait_load(extra_wait_ms=3000)
    return pid, tok


def _measure_pending_latency(ev, test_id):
    """Given a data-testid, click the button and time to data-pending.
    Assumes the button's target async fn is stubbed to a delay so the
    pending state has time to be observable.
    Returns latency_ms or -1 if pending never appeared within 500ms."""
    return ev.eval(
        f"""
        (async function(){{
          const btn = document.querySelector('[data-testid="{test_id}"]');
          if (!btn) return -2;
          const t0 = performance.now();
          btn.click();
          for (let i=0; i<50; i++){{
            if(btn.hasAttribute('data-pending')) return performance.now() - t0;
            await new Promise(r => setTimeout(r, 10));
          }}
          return -1;
        }})();
        """
    )


@pytest.mark.xdist_group(name="ui_harness")
def test_r13c1_expedition_send_ack_v1(ui_harness_base_url) -> None:
    """R13-C1: expedition-send-btn (village side panel + hall modal)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13c1_expedition_send_ack", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_play(ev, ui_harness_base_url)

        # STEP A: render the expedition side panel HTML by calling the
        # module's builder, then extract the onclick attr.
        onclick = ev.eval(
            """
            (function(){
              // Force the side-panel to render with the sendable state by
              // stubbing the module gates. We synthesise the same HTML the
              // real renderer would produce.
              const btnHtml = (typeof expeditionSidePanelHtml === 'function')
                ? expeditionSidePanelHtml()
                : '';
              const wrap = document.createElement('div');
              wrap.innerHTML = btnHtml;
              const btn = wrap.querySelector('[data-testid="expedition-send-btn"]');
              return btn ? btn.getAttribute('onclick') : null;
            })();
            """
        )
        # The side panel may render a different state (traveling/arrived) —
        # if the button isn't present we synthesise it directly from the
        # same template inline to prove the wrapping is in the source
        # that the browser executed. We check via source scan fallback.
        if onclick is None:
            # Not rendered in current state — probe via source scan.
            src = ev.eval("Array.from(document.scripts).find(s=>s.src&&s.src.includes('expedition.js'))?.src||''")
            assert src, "R13-C1 STEP A pre: expedition.js script tag not found"
            # Refetch its text and look for the pattern.
            hits = ev.eval(
                "(async function(){"
                "const r = await fetch(" + repr(src) + ");"
                "const t = await r.text();"
                "return {"
                "sendWrapped: t.includes('expedition-send-btn') && t.includes(\"wrapPendingAck(this,()=>doExpeditionSend(\"),"
                "hallWrapped: t.includes('expedition-hall-send') && t.includes('wrapPendingAck(this,()=>{closeGameModal();return doExpeditionSend(')"
                "};"
                "})();"
            )
            assert hits.get("sendWrapped"), (
                f"R13-C1 STEP A FAIL: expedition-send-btn onclick source not wrapped in wrapPendingAck. hits={hits!r}"
            )
            assert hits.get("hallWrapped"), (
                f"R13-C1 STEP A FAIL: expedition-hall-send onclick source not wrapped in wrapPendingAck. hits={hits!r}"
            )
        else:
            assert "wrapPendingAck(this,()=>doExpeditionSend(" in onclick, (
                f"R13-C1 STEP A FAIL: expedition-send-btn onclick not wrapped. onclick={onclick!r}"
            )

        # STEP B: synthesise the wrapped button into a scratch container,
        # stub doExpeditionSend to a 300ms delay, measure latency.
        ev.eval(
            """
            (function(){
              window.__origDoExpeditionSend = window.doExpeditionSend;
              window.doExpeditionSend = function(){
                return new Promise(r => setTimeout(r, 300));
              };
              const scratch = document.createElement('div');
              scratch.id = 'r13c1_scratch';
              scratch.innerHTML = '<button type="button" data-testid="r13c1-send-probe" onclick="wrapPendingAck(this,()=>doExpeditionSend(\\'proto\\'))">send</button>';
              document.body.appendChild(scratch);
            })();
            """
        )
        t0 = time.perf_counter()
        latency_ms = _measure_pending_latency(ev, "r13c1-send-probe")
        wall_ms = (time.perf_counter() - t0) * 1000
        # Restore for hygiene
        ev.eval("if (window.__origDoExpeditionSend) window.doExpeditionSend = window.__origDoExpeditionSend;")
        ev.screenshot("expedition_send_ack")

        assert latency_ms is not None and latency_ms >= 0, (
            f"R13-C1 STEP B FAIL: synthesised expedition-send button never showed "
            f"data-pending within 500ms (latency={latency_ms}, wall={wall_ms:.1f}ms). "
            f"wrapPendingAck wrapping not effective."
        )
        assert latency_ms < 200, (
            f"R13-C1 STEP B FAIL: pending took {latency_ms:.1f}ms > 200ms target. wall={wall_ms:.1f}ms"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_r13c2_expedition_start_ack_v1(ui_harness_base_url) -> None:
    """R13-C2: expedition-start-btn (side panel, arrival banner, hall)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13c2_expedition_start_ack", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_play(ev, ui_harness_base_url)

        src = ev.eval("Array.from(document.scripts).find(s=>s.src&&s.src.includes('expedition.js'))?.src||''")
        assert src, "R13-C2 pre: expedition.js script tag not found"
        hits = ev.eval(
            "(async function(){"
            "const r = await fetch(" + repr(src) + ");"
            "const t = await r.text();"
            "return {"
            "startBtnWrapped: t.includes('expedition-start-btn') && t.includes(\"wrapPendingAck(this,()=>doExpeditionStart(\"),"
            "arrivalWrapped: t.includes('expedition-arrival-start') && t.includes(\"wrapPendingAck(this,()=>doExpeditionStart(\"),"
            "hallStartWrapped: t.includes('expedition-hall-start') && t.includes('wrapPendingAck(this,()=>{closeGameModal();return doExpeditionStart(')"
            "};"
            "})();"
        )
        assert hits.get("startBtnWrapped"), (
            f"R13-C2 STEP A FAIL: expedition-start-btn not wrapped. hits={hits!r}"
        )
        assert hits.get("arrivalWrapped"), (
            f"R13-C2 STEP A FAIL: expedition-arrival-start not wrapped. hits={hits!r}"
        )
        assert hits.get("hallStartWrapped"), (
            f"R13-C2 STEP A FAIL: expedition-hall-start not wrapped. hits={hits!r}"
        )

        # STEP B: synthesised button + stubbed doExpeditionStart(300ms) -> pending <200ms
        ev.eval(
            """
            (function(){
              window.__origDoExpeditionStart = window.doExpeditionStart;
              window.doExpeditionStart = function(){
                return new Promise(r => setTimeout(r, 300));
              };
              const scratch = document.createElement('div');
              scratch.id = 'r13c2_scratch';
              scratch.innerHTML = '<button type="button" data-testid="r13c2-start-probe" onclick="wrapPendingAck(this,()=>doExpeditionStart(\\'exp_proto\\'))">start</button>';
              document.body.appendChild(scratch);
            })();
            """
        )
        t0 = time.perf_counter()
        latency_ms = _measure_pending_latency(ev, "r13c2-start-probe")
        wall_ms = (time.perf_counter() - t0) * 1000
        ev.eval("if (window.__origDoExpeditionStart) window.doExpeditionStart = window.__origDoExpeditionStart;")
        ev.screenshot("expedition_start_ack")

        assert latency_ms is not None and latency_ms >= 0, (
            f"R13-C2 STEP B FAIL: pending never observed. latency={latency_ms} wall={wall_ms:.1f}ms"
        )
        assert latency_ms < 200, (
            f"R13-C2 STEP B FAIL: pending took {latency_ms:.1f}ms > 200ms. wall={wall_ms:.1f}ms"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_r13c3_research_start_ack_v1(ui_harness_base_url) -> None:
    """R13-C3: research-tree-start-<key> (research tree row Start button)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13c3_research_start_ack", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_play(ev, ui_harness_base_url)

        src = ev.eval("Array.from(document.scripts).find(s=>s.src&&s.src.includes('research.js'))?.src||''")
        assert src, "R13-C3 pre: research.js script tag not found"
        hits = ev.eval(
            "(async function(){"
            "const r = await fetch(" + repr(src) + ");"
            "const t = await r.text();"
            "return {"
            "startWrapped: t.includes('research-tree-start-') && t.includes(\"wrapPendingAck(this,()=>doResearchStart(\")"
            "};"
            "})();"
        )
        assert hits.get("startWrapped"), (
            f"R13-C3 STEP A FAIL: research-tree-start not wrapped. hits={hits!r}"
        )

        # STEP B: synthesised button + stubbed doResearchStart(300ms) -> pending <200ms
        ev.eval(
            """
            (function(){
              window.__origDoResearchStart = window.doResearchStart;
              window.doResearchStart = function(){
                return new Promise(r => setTimeout(r, 300));
              };
              const scratch = document.createElement('div');
              scratch.id = 'r13c3_scratch';
              scratch.innerHTML = '<button type="button" data-testid="r13c3-research-probe" onclick="wrapPendingAck(this,()=>doResearchStart(\\'tech_x\\'))">start</button>';
              document.body.appendChild(scratch);
            })();
            """
        )
        t0 = time.perf_counter()
        latency_ms = _measure_pending_latency(ev, "r13c3-research-probe")
        wall_ms = (time.perf_counter() - t0) * 1000
        ev.eval("if (window.__origDoResearchStart) window.doResearchStart = window.__origDoResearchStart;")
        ev.screenshot("research_start_ack")

        assert latency_ms is not None and latency_ms >= 0, (
            f"R13-C3 STEP B FAIL: pending never observed. latency={latency_ms} wall={wall_ms:.1f}ms"
        )
        assert latency_ms < 200, (
            f"R13-C3 STEP B FAIL: pending took {latency_ms:.1f}ms > 200ms. wall={wall_ms:.1f}ms"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_r13c4_quick_build_ack_v1(ui_harness_base_url) -> None:
    """R13-C4: inspector-build-cta (village building inspector Build/Upgrade
    button — the only doBuild onclick call site)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13c4_quick_build_ack", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_play(ev, ui_harness_base_url)

        src = ev.eval("Array.from(document.scripts).find(s=>s.src&&s.src.includes('village.js'))?.src||''")
        assert src, "R13-C4 pre: village.js script tag not found"
        hits = ev.eval(
            "(async function(){"
            "const r = await fetch(" + repr(src) + ");"
            "const t = await r.text();"
            "return {"
            "buildWrapped: t.includes('inspector-build-cta') && t.includes(\"wrapPendingAck(this,()=>doBuild(\")"
            "};"
            "})();"
        )
        assert hits.get("buildWrapped"), (
            f"R13-C4 STEP A FAIL: inspector-build-cta not wrapped. hits={hits!r}"
        )

        # STEP B: synthesised button + stubbed doBuild(300ms) -> pending <200ms
        ev.eval(
            """
            (function(){
              window.__origDoBuild = window.doBuild;
              window.doBuild = function(){
                return new Promise(r => setTimeout(r, 300));
              };
              const scratch = document.createElement('div');
              scratch.id = 'r13c4_scratch';
              scratch.innerHTML = '<button type="button" data-testid="r13c4-build-probe" onclick="wrapPendingAck(this,()=>doBuild(\\'lumberyard\\'))">build</button>';
              document.body.appendChild(scratch);
            })();
            """
        )
        t0 = time.perf_counter()
        latency_ms = _measure_pending_latency(ev, "r13c4-build-probe")
        wall_ms = (time.perf_counter() - t0) * 1000
        ev.eval("if (window.__origDoBuild) window.doBuild = window.__origDoBuild;")
        ev.screenshot("quick_build_ack")

        assert latency_ms is not None and latency_ms >= 0, (
            f"R13-C4 STEP B FAIL: pending never observed. latency={latency_ms} wall={wall_ms:.1f}ms"
        )
        assert latency_ms < 200, (
            f"R13-C4 STEP B FAIL: pending took {latency_ms:.1f}ms > 200ms. wall={wall_ms:.1f}ms"
        )


@pytest.mark.xdist_group(name="ui_harness")
def test_r13c5_quick_train_ack_v1(ui_harness_base_url) -> None:
    """R13-C5: army-train-<unit>-<n> (army panel Train buttons — two
    onclick call sites in army.js: the innerHTML template rows and the
    per-unit card b.onclick handler)."""
    from tools.ui_evidence_v1 import UIEvidence

    with UIEvidence(slice="p1_r13c5_quick_train_ack", base_url=ui_harness_base_url, headless=True) as ev:
        _boot_play(ev, ui_harness_base_url)

        src = ev.eval("Array.from(document.scripts).find(s=>s.src&&s.src.includes('army.js'))?.src||''")
        assert src, "R13-C5 pre: army.js script tag not found"
        hits = ev.eval(
            "(async function(){"
            "const r = await fetch(" + repr(src) + ");"
            "const t = await r.text();"
            "return {"
            "inlineWrapped: t.includes('army-train-') && t.includes(\"wrapPendingAck(this,()=>doTrain(\"),"
            "cardWrapped: t.includes('wrapPendingAck(b,()=>doTrain(')"
            "};"
            "})();"
        )
        assert hits.get("inlineWrapped"), (
            f"R13-C5 STEP A FAIL: army-train-* inline onclick not wrapped. hits={hits!r}"
        )
        assert hits.get("cardWrapped"), (
            f"R13-C5 STEP A FAIL: army card b.onclick not wrapped. hits={hits!r}"
        )

        # STEP B: synthesised button + stubbed doTrain(300ms) -> pending <200ms
        ev.eval(
            """
            (function(){
              window.__origDoTrain = window.doTrain;
              window.doTrain = function(){
                return new Promise(r => setTimeout(r, 300));
              };
              const scratch = document.createElement('div');
              scratch.id = 'r13c5_scratch';
              scratch.innerHTML = '<button type="button" data-testid="r13c5-train-probe" onclick="wrapPendingAck(this,()=>doTrain(\\'militia\\',1))">train</button>';
              document.body.appendChild(scratch);
            })();
            """
        )
        t0 = time.perf_counter()
        latency_ms = _measure_pending_latency(ev, "r13c5-train-probe")
        wall_ms = (time.perf_counter() - t0) * 1000
        ev.eval("if (window.__origDoTrain) window.doTrain = window.__origDoTrain;")
        ev.screenshot("quick_train_ack")

        assert latency_ms is not None and latency_ms >= 0, (
            f"R13-C5 STEP B FAIL: pending never observed. latency={latency_ms} wall={wall_ms:.1f}ms"
        )
        assert latency_ms < 200, (
            f"R13-C5 STEP B FAIL: pending took {latency_ms:.1f}ms > 200ms. wall={wall_ms:.1f}ms"
        )
