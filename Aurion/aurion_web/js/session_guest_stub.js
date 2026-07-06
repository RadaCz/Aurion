"use strict";
/* Portal Phase 8.4–8.5 — shared guest session stub (game ↔ studio, localStorage + cookie). */
(function (global) {
  const GUEST_KEY = "aurion.session.guest";
  const COOKIE_NAME = "aurion_guest";
  const COOKIE_MAX_AGE = 86400; /* 24 h short-lived same-origin stub */

  function setGuestCookie(playerId) {
    if (!playerId) return;
    try {
      document.cookie =
        COOKIE_NAME +
        "=" +
        encodeURIComponent(String(playerId)) +
        "; Path=/; SameSite=Lax; Max-Age=" +
        COOKIE_MAX_AGE;
    } catch (_e) {}
  }

  function readGuestCookie() {
    try {
      const parts = String(document.cookie || "")
        .split(";")
        .map(function (s) {
          return s.trim();
        });
      for (let i = 0; i < parts.length; i++) {
        const eq = parts[i].indexOf("=");
        if (eq < 0) continue;
        if (parts[i].slice(0, eq) !== COOKIE_NAME) continue;
        return decodeURIComponent(parts[i].slice(eq + 1));
      }
    } catch (_e) {}
    return null;
  }

  function writeGuestSessionStub(playerId) {
    if (!playerId) return;
    try {
      localStorage.setItem(
        GUEST_KEY,
        JSON.stringify({ player_id: String(playerId), ts: Date.now() })
      );
    } catch (_e) {}
    setGuestCookie(playerId);
  }

  function readGuestSessionStub() {
    const cookiePid = readGuestCookie();
    if (cookiePid) return { player_id: String(cookiePid), ts: 0, source: "cookie" };
    try {
      const raw = localStorage.getItem(GUEST_KEY);
      if (!raw) return null;
      const d = JSON.parse(raw);
      if (!d || !d.player_id) return null;
      d.source = "localStorage";
      return d;
    } catch (_e) {
      return null;
    }
  }

  function renderGuestContinueChip(opts) {
    opts = opts || {};
    const mount =
      opts.mount ||
      document.querySelector('[data-testid="studio-guest-continue-mount"]');
    if (!mount) return;
    mount.replaceChildren();
    const stub = readGuestSessionStub();
    if (!stub) {
      mount.hidden = true;
      return;
    }
    const pid = String(stub.player_id);
    const link = document.createElement("a");
    link.href = "/play.html";
    link.className = "guest-continue-chip";
    link.setAttribute("data-testid", "studio-guest-continue");
    link.textContent = "Continue as " + pid;
    mount.appendChild(link);
    mount.hidden = false;
  }

  global.AurionGuestSession = {
    key: GUEST_KEY,
    cookieName: COOKIE_NAME,
    write: writeGuestSessionStub,
    read: readGuestSessionStub,
    renderChip: renderGuestContinueChip,
  };
})(typeof window !== "undefined" ? window : globalThis);
