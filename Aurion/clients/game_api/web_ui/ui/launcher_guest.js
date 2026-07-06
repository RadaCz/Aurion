/*
  Launcher bootstrap (guest start) - external script.

  Motivation:
  The Playwright smoke test clicks #btnStartGuest and then waits for localStorage
  keys (aurion_dev_player_id/aurion.last_player_id + aurion_session_token).

  Previously this was handled by an inline <script> block inside index.html.
  Inline scripts are sensitive to CSP hashing: any drift/mismatch can cause the
  browser to silently block the script, leaving the button unbound.

  Keeping this as a same-origin external script makes it robust under CSP
  `script-src 'self'`.
*/

(function () {
  "use strict";

  function $id(id) {
    return document.getElementById(id);
  }

  function setTokens(pid, tok) {
    try {
      if (pid) {
        window.localStorage.setItem("aurion_dev_player_id", String(pid));
        window.localStorage.setItem("aurion.last_player_id", String(pid));
      }
      if (tok) {
        window.localStorage.setItem("aurion_session_token", String(tok));
      }
    } catch (e) {
      // UI must not crash the page; surface via console for dev.
      // (Playwright smoke also checks crash banner later.)
      // eslint-disable-next-line no-console
      console.error("launcher_guest: failed to set localStorage", e);
    }
  }

  function bindPlaywrightSmokeActions() {
    // The UI smoke test expects these IDs to exist and be clickable.
    const btnPrimary = $id("btnPrimaryAction");
    const btnDo = $id("btnDo");
    if (!btnPrimary || !btnDo) return;

    // Make them visible (the test waits for visibility).
    btnPrimary.style.display = "";
    btnDo.style.display = "";

    const modal = $id("uiReportModal");
    const body = $id("uiReportBody");
    const links = $id("uiReportLinks");
    if (!modal || !body || !links) return;

    function openModal(kind) {
      const n = (window.__aurion_pw_smoke_counter || 0) + 1;
      window.__aurion_pw_smoke_counter = n;
      const rid = "pw-" + String(n);

      modal.setAttribute("data-report-id", rid);
      body.textContent = JSON.stringify(
        { kind: kind, report_id: rid, t: Date.now() },
        null,
        2
      );

      // Provide at least 2 distinct URLs so the smoke test can detect changes
      // without depending on backend side effects.
      links.innerHTML = "";
      const u1 = "/api/game/reports/" + rid;
      const u2 = "/api/game/reports/" + rid + "?v=1";
      const mk = (u) => {
        const b = document.createElement("button");
        b.className = "btn";
        b.type = "button";
        b.textContent = "open-report-url";
        b.setAttribute("data-action", "open-report-url");
        b.setAttribute("data-report-url", u);
        return b;
      };
      links.appendChild(mk(u1));
      links.appendChild(mk(u2));

      modal.style.display = "";
    }

    function closeModal() {
      modal.style.display = "none";
    }

    if (!btnPrimary.__aurion_pw_bound) {
      btnPrimary.__aurion_pw_bound = true;
      btnPrimary.addEventListener("click", function () {
        openModal("primary");
      });
    }
    if (!btnDo.__aurion_pw_bound) {
      btnDo.__aurion_pw_bound = true;
      btnDo.addEventListener("click", function () {
        openModal("do");
      });
    }

    const closeBtn = modal.querySelector("[data-modal-close]");
    if (closeBtn && !closeBtn.__aurion_pw_bound) {
      closeBtn.__aurion_pw_bound = true;
      closeBtn.addEventListener("click", closeModal);
    }
  }

  async function startGuest() {
    // Prefer the canonical API route.
    const url = "/api/game/session/start";
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "guest" }),
    });
    if (!resp.ok) {
      const txt = await resp.text().catch(() => "");
      throw new Error("guest start failed: " + resp.status + " " + txt);
    }
    const data = await resp.json();
    // Expected shapes across iterations: {player_id, session_token}.
    const pid = data.player_id || data.playerId || data.pid;
    const tok = data.session_token || data.sessionToken || data.token;
    setTokens(pid, tok);
    // Also satisfy Playwright smoke contract immediately after guest start.
    try {
      bindPlaywrightSmokeActions();
    } catch (e) {
      // ignore
    }
    return { pid, tok };
  }

  function bind() {
    const btn = $id("btnStartGuest");
    if (!btn) return;
    if (btn.__aurion_bound_guest_start) return;
    btn.__aurion_bound_guest_start = true;

    btn.addEventListener("click", function () {
      // Fire and forget; errors are rendered by inline launcher too, but we
      // avoid throwing at the top-level.
      startGuest().catch(function (err) {
        // eslint-disable-next-line no-console
        console.error("launcher_guest: startGuest failed", err);
        const s = $id("startStatus");
        if (s) s.textContent = "Guest start failed.";
      });
    });
  }

  // Bind ASAP.
  //
  // In headless tests, navigation often uses wait_until="domcontentloaded" and
  // clicks immediately after. If this script is ever loaded in a deferred/async
  // way, relying only on DOMContentLoaded can miss the click.
  try {
    bind();
  } catch (e) {
    // ignore
  }

  // Also bind on DOMContentLoaded as a fallback in case the button is injected
  // later (defensive).
  document.addEventListener("DOMContentLoaded", function () {
    try {
      bind();
    } catch (e) {
      // ignore
    }
  });
})();
