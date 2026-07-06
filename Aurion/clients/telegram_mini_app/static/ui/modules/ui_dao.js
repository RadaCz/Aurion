// DAO UI (v1)
// Goal: keep deterministic, human-readable views for proposals/votes/tally.

function _escape(s) {
  return String(s ?? "").replace(/\r/g, "").replace(/\t/g, "  ");
}

function _formatEffects(p) {
  const lines = [];
  const prev = Array.isArray(p?.effects_preview) ? p.effects_preview : [];
  if (prev.length) {
    lines.push("Effects if approved:");
    for (const s of prev) {
      const t = String(s ?? "").trim();
      if (t) lines.push(`  - ${_escape(t)}`);
    }
    return lines;
  }

  // Fallback: best-effort summary for older proposals.
  const eff = Array.isArray(p?.effects) ? p.effects : [];
  if (eff.length) {
    lines.push("Effects if approved:");
    for (const e of eff) {
      if (!e || typeof e !== "object") continue;
      const kind = String(e.type || e.kind || "effect");
      if (kind === "set_param") {
        lines.push(`  - set ${_escape(e.key)} = ${_escape(e.value)}`);
      } else if (kind === "grant") {
        lines.push(`  - grant ${_escape(e.amount)} ${_escape(e.asset)} to ${_escape(e.player_id)}`);
      } else {
        lines.push(`  - ${_escape(kind)} ${_escape(JSON.stringify(e))}`);
      }
    }
  }
  return lines;
}

function _formatProposal(p) {
  const lines = [];
  const pid = p?.proposal_id ?? p?.id ?? "";
  const title = p?.title ?? p?.name ?? p?.kind ?? "proposal";
  lines.push(`# ${_escape(pid)} — ${_escape(title)}`);

  const status = p?.status ?? (p?.approved ? "approved" : (p?.rejected ? "rejected" : "open"));
  lines.push(`Status: ${_escape(status)}`);

  const created = p?.created_tick;
  if (Number.isFinite(created)) lines.push(`Created tick: ${created}`);

  if (p?.summary) lines.push(`Summary: ${_escape(p.summary)}`);
  if (p?.description) lines.push(`Description: ${_escape(p.description)}`);

  const fx = _formatEffects(p);
  if (fx.length) lines.push(...fx);

  const votes = p?.votes && typeof p.votes === "object" ? p.votes : null;
  if (votes) {
    const keys = Object.keys(votes).sort();
    lines.push(`Votes (${keys.length}):`);
    for (const k of keys) lines.push(`  - ${_escape(k)}: ${_escape(votes[k])}`);
  }

  return lines.join("\n");
}

function _formatProposalsBlock(proposals) {
  if (!Array.isArray(proposals) || proposals.length === 0) return "(no proposals)";
  // keep stable ordering
  const ps = proposals.slice().sort((a, b) => {
    const at = Number(a?.created_tick ?? 0);
    const bt = Number(b?.created_tick ?? 0);
    if (at !== bt) return at - bt;
    return String(a?.proposal_id ?? a?.id ?? "").localeCompare(String(b?.proposal_id ?? b?.id ?? ""));
  });
  return ps.map(_formatProposal).join("\n\n");
}

// NOTE: UI modules are loaded as classic scripts (not ES modules).
// Do NOT use `export` here or the whole UI will crash with SyntaxError.
async function initDAO() {
  // Show initial state immediately.
  show("daoOut", {ok:true, human:"DAO: loading…"});

  // Wire actions if present.
  const btnRefresh = document.getElementById("daoRefresh");
  if (btnRefresh) btnRefresh.onclick = () => refreshDAO();

  const btnPropose = document.getElementById("daoPropose");
  if (btnPropose) btnPropose.onclick = () => proposeDAO();

  const btnVoteYes = document.getElementById("daoVoteYes");
  if (btnVoteYes) btnVoteYes.onclick = () => voteDAO("yes");

  const btnVoteNo = document.getElementById("daoVoteNo");
  if (btnVoteNo) btnVoteNo.onclick = () => voteDAO("no");

  await refreshDAO();
}

// Expose for other scripts.
try {
  if (typeof window !== 'undefined') {
    if (typeof window.initDAO !== 'function') window.initDAO = initDAO;
  }
} catch (e) {
  // ignore
}

async function refreshDAO() {
  // Prefer /api/game/dao/* when available, but keep legacy alias for UI stability.
  const tally = await apiGet("/api/game/dao/tally");
  const proposals = await apiGet("/api/game/dao/proposals");

  // Pick best available payload.
  const base = (tally && tally.status === 200 && tally.data) ? tally.data : ((proposals && proposals.status === 200 && proposals.data) ? proposals.data : null);
  const ps = base?.proposals || [];

  const human = [
    "DAO (belief-grade view)",
    "---------------------",
    _formatProposalsBlock(ps),
  ].join("\n");

  show("daoOut", {
    ok: (tally?.status === 200 || proposals?.status === 200),
    status: {tally: tally?.status, proposals: proposals?.status},
    human,
    raw: {tally: tally?.data, proposals: proposals?.data},
  });
}

async function proposeDAO() {
  const kindEl = document.getElementById("daoKind");
  const payloadEl = document.getElementById("daoPayload");
  const playerEl = document.getElementById("daoPlayerId");

  const kind = kindEl ? String(kindEl.value || "") : "";
  const player_id = playerEl ? String(playerEl.value || "") : "";
  let payload = {};
  if (payloadEl && payloadEl.value) {
    try { payload = JSON.parse(String(payloadEl.value)); } catch(e) { payload = {raw: String(payloadEl.value)}; }
  }

  const body = {player_id, kind, payload};
  const r = await apiPost("/api/game/dao/propose", body);
  show("daoOut", {ok: r.status < 400, action:"propose", request: body, response: r});
  await refreshDAO();
}

async function voteDAO(vote) {
  const pidEl = document.getElementById("daoProposalId");
  const playerEl = document.getElementById("daoPlayerId");
  const proposal_id = pidEl ? String(pidEl.value || "") : "";
  const player_id = playerEl ? String(playerEl.value || "") : "";

  const body = {proposal_id, player_id, vote};
  const r = await apiPost("/api/game/dao/vote", body);
  show("daoOut", {ok: r.status < 400, action:"vote", request: body, response: r});
  await refreshDAO();
}
