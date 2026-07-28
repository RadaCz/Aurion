"use strict";
/* C8.2 — retaliation defense decision (API truth only; no client economy rules) */

const DEFENSE_UI = { phase: "idle", lastRid: null, pendingAction: null, open: false, selectedChoice: null, showAccepted: false };

function defenseLifecycle() {
  const d = S.defense;
  return (d && d.lifecycle && typeof d.lifecycle === "object") ? d.lifecycle : null;
}

function defenseLifecyclePhase() {
  if (DEFENSE_UI.phase === "rejected" || DEFENSE_UI.phase === "pending") return DEFENSE_UI.phase;
  const lc = defenseLifecycle();
  if (lc && lc.phase) return String(lc.phase);
  return DEFENSE_UI.phase;
}

function defenseIncoming() {
  return !!(S.defense && S.defense.incoming);
}

function defenseI18n(key, params) {
  const out = t(key, params);
  return out !== key ? out : "";
}

function defenseDisabledLabel(opt) {
  const k = opt && opt.disabled_reason_key;
  if (!k) return "";
  return defenseI18n(k) || defenseI18n("defense.disabled.fallback");
}

function defenseCostLine(cost, kind) {
  const chips = typeof formatLootChips === "function" ? formatLootChips(cost) : "";
  if (!chips) return "";
  const tid = kind ? ` data-testid="defense-cost-${kind}"` : "";
  return `<span class="defense-cost-chips"${tid}>${chips}</span>`;
}

function defenseTicksUntil(completionTick) {
  const tick = Number((S.status && S.status.tick) || 0);
  return Math.max(0, Number(completionTick || 0) - tick);
}

function defenseRecoKind() {
  const r = S.defense && S.defense.recommended_action;
  if (r === "patrol") return "patrol";
  if (r === "fortify") return "wall";
  if (r === "train") return "train";
  return null;
}

function defenseTrackLifecycle() {
  const d = S.defense;
  const lc = defenseLifecycle();
  const rid = d && d.retaliation_id;
  const prev = DEFENSE_UI.lastRid;
  const phaseBefore = DEFENSE_UI.phase;
  if (rid && prev && rid !== prev) {
    DEFENSE_UI.phase = "warning";
    DEFENSE_UI.showAccepted = false;
  }
  if (lc && lc.phase && lc.phase !== "none") {
    DEFENSE_UI.phase = String(lc.phase);
    if (lc.phase === "accepted" || lc.phase === "completed") DEFENSE_UI.showAccepted = true;
    if (lc.phase === "cancelled" || lc.phase === "resolved") DEFENSE_UI.showAccepted = false;
  } else if (!defenseIncoming() && prev) {
    if (DEFENSE_UI.phase === "pending") DEFENSE_UI.phase = "cancelled";
    else if (DEFENSE_UI.phase !== "cancelled" && DEFENSE_UI.phase !== "rejected" && DEFENSE_UI.phase !== "resolved") {
      DEFENSE_UI.phase = "resolved";
    }
  }
  if (rid) DEFENSE_UI.lastRid = rid;
  if (defenseIncoming()) {
    const eta = Number(d.eta_ticks || 0);
    const committed = d.committed;
    if (committed && (committed.status === "active" || committed.status === "queued" || committed.status === "completed")) {
      DEFENSE_UI.showAccepted = true;
      DEFENSE_UI.phase = committed.status === "completed" ? "completed" : "accepted";
    } else if (eta <= 2 && DEFENSE_UI.phase !== "pending" && DEFENSE_UI.phase !== "accepted") {
      DEFENSE_UI.phase = "imminent";
    } else if (DEFENSE_UI.phase === "idle" || DEFENSE_UI.phase === "resolved" || DEFENSE_UI.phase === "cancelled") {
      DEFENSE_UI.phase = "warning";
    }
  } else if (!S._defensePending && DEFENSE_UI.phase !== "rejected" && DEFENSE_UI.phase !== "loading") {
    const lcp = lc && lc.phase;
    if (lcp === "cancelled") DEFENSE_UI.phase = "cancelled";
    else if (lcp === "resolved") DEFENSE_UI.phase = "resolved";
    else if (DEFENSE_UI.phase === "pending") DEFENSE_UI.phase = "cancelled";
    else if ((DEFENSE_UI.phase === "warning" || DEFENSE_UI.phase === "imminent") && lcp !== "cancelled" && lcp !== "resolved") {
      DEFENSE_UI.phase = "idle";
    }
  }
  // P1-1d: the MOMENT a new threat appears used to be silent (only persistent
  // banners). Fire a one-shot amber sting + toast on the transition INTO
  // warning/imminent, deduped per retaliation id so re-renders can't re-sting.
  const nowThreat = DEFENSE_UI.phase === "warning" || DEFENSE_UI.phase === "imminent";
  const wasThreat = phaseBefore === "warning" || phaseBefore === "imminent" ||
    phaseBefore === "pending" || phaseBefore === "accepted" || phaseBefore === "completed";
  if (nowThreat && !wasThreat) {
    const jrid = String(rid || DEFENSE_UI.lastRid || "t0");
    if (S._threatStingRid !== jrid) {
      S._threatStingRid = jrid;
      if (typeof animateThreatSting === "function") animateThreatSting();
      toast("⚠️ " + t("threat.incomingAttack"), true);
    }
  }
}

async function refreshDefense() {
  if (!pid() || !statusHasVillage()) {
    S.defense = null;
    S._defenseError = null;
    return;
  }
  S._defenseLoading = true;
  if (typeof renderDefenseWarningBanner === "function") renderDefenseWarningBanner();
  try {
    S.defense = await apiGet("/api/game/defense");
    S._defenseError = null;
    defenseTrackLifecycle();
  } catch (e) {
    S._defenseError = String(e.message || e);
  } finally {
    S._defenseLoading = false;
    if (typeof renderDefenseWarningBanner === "function") renderDefenseWarningBanner();
    if (DEFENSE_UI.open && typeof reopenDefenseDecision === "function") reopenDefenseDecision();
  }
}

async function retryDefenseLoad() {
  await refreshDefense();
  if (S._defenseError) toast(defenseI18n("defense.apiError") || t("common.retry"), true);
}

function defenseSummaryHtml(d) {
  const atk = d.attacker_estimate || {};
  const troops = atk.troops || {};
  const troopParts = Object.keys(troops).filter(k => Number(troops[k]) > 0)
    .map(k => `${Number(troops[k])} ${escHtml(k)}`);
  const cur = d.current_defense || {};
  const defN = Number(cur.defense_power || 0);
  const atkN = Number(atk.strength || 0);
  const eta = Number(d.eta_ticks || 0);
  const threat = Number(d.current_threat || 0);
  return `<div class="defense-summary" data-testid="defense-summary">
    <div class="defense-summary-row"><span>${escHtml(defenseI18n("defense.attacker"))}</span><b>${escHtml(defenseI18n("defense.raiders"))}</b></div>
    <div class="defense-summary-row"><span>${escHtml(defenseI18n("defense.attackerTroops"))}</span><b>${troopParts.length ? troopParts.join(", ") : "—"}</b></div>
    <div class="defense-summary-row"><span>${escHtml(defenseI18n("defense.attackStrength"))}</span><b data-testid="defense-atk-strength">${atkN}</b></div>
    <div class="defense-summary-row"><span>${escHtml(defenseI18n("defense.yourDefense"))}</span><b data-testid="defense-def-strength">${defN}</b></div>
    <div class="defense-summary-row"><span>${escHtml(defenseI18n("defense.eta"))}</span><b data-testid="defense-eta">${escHtml(t("common.ticks", { n: eta }))}</b></div>
    <div class="defense-summary-row"><span>${escHtml(defenseI18n("defense.threat"))}</span><b>${threat}</b></div>
    ${d.reason_key ? `<p class="defense-reco-hint hint" data-testid="defense-reco-hint">${escHtml(defenseI18n(d.reason_key))}</p>` : ""}
  </div>`;
}

function defenseEffectLine(kind, opt) {
  if (!opt || typeof opt !== "object") return "";
  const eff = opt.effect || {};
  if (kind === "patrol") {
    if (opt.available) return defenseI18n("defense.effect.patrolCancels");
    const red = Number(opt.threat_reduction || 0);
    const after = Number(opt.resulting_threat || 0);
    return defenseI18n("defense.effect.patrolThreat", { red, after });
  }
  if (kind === "wall") {
    const delta = Number(opt.defense_delta || eff.defense_delta || 0);
    const lvl = Number(eff.wall_level_to || opt.target_level || 0);
    if (opt.completes_before_attack && delta > 0) {
      return defenseI18n("defense.effect.wallReady", { delta, lvl });
    }
    return defenseI18n("defense.effect.wallLate", { delta, lvl });
  }
  if (kind === "train") {
    const n = Number(eff.militia_added || opt.affordable_amount || opt.amount || 0);
    const delta = Number(eff.defense_delta || opt.defense_delta || 0);
    if (opt.completes_before_attack && n > 0) {
      return defenseI18n("defense.effect.trainReady", { n, delta });
    }
    return defenseI18n("defense.effect.trainLate", { n: Number(opt.amount || 0) });
  }
  return "";
}

function defenseTimingLine(opt) {
  if (!opt) return "";
  const wait = defenseTicksUntil(opt.earliest_start_tick);
  const done = defenseTicksUntil(opt.completion_tick);
  if (Number(opt.duration_ticks || 0) > 0) {
    const suffix = opt.completes_before_attack
      ? defenseI18n("defense.timingBefore")
      : defenseI18n("defense.timingLate");
    return defenseI18n("defense.timing", {
      wait,
      duration: Number(opt.duration_ticks || 0),
      done,
      suffix,
    });
  }
  return "";
}

function defenseChoiceMeta(kind) {
  return {
    patrol: { icon: "🛡️", title: "defense.choice.patrolTitle", blurb: "defense.choice.patrolBlurb", act: "patrol" },
    wall: { icon: "🏰", title: "defense.choice.wallTitle", blurb: "defense.choice.wallBlurb", act: "wall" },
    train: { icon: "⚔️", title: "defense.choice.trainTitle", blurb: "defense.choice.trainBlurb", act: "train" },
  }[kind] || { icon: "•", title: "defense.choice.generic", blurb: "", act: kind };
}

function defenseChoiceKinds() {
  return ["patrol", "wall", "train"];
}

function defenseOptionForKind(d, kind) {
  if (!d) return null;
  if (kind === "patrol") return d.patrol;
  if (kind === "wall") return d.wall;
  if (kind === "train") return d.training;
  return null;
}

function defenseSelectedKind(d) {
  const reco = defenseRecoKind();
  const kinds = defenseChoiceKinds();
  const pick = DEFENSE_UI.selectedChoice;
  if (pick && kinds.includes(pick)) return pick;
  if (reco && kinds.includes(reco)) return reco;
  return kinds[0];
}

function selectDefenseChoice(kind) {
  if (!defenseChoiceKinds().includes(kind)) return;
  DEFENSE_UI.selectedChoice = kind;
  reopenDefenseDecision();
  requestAnimationFrame(() => {
    const cta = document.querySelector('[data-testid="defense-primary-cta"]');
    if (cta && typeof cta.scrollIntoView === "function") {
      cta.scrollIntoView({ block: "nearest", behavior: "instant" });
    }
  });
}

function defensePickerBrief(kind, opt) {
  if (!opt) return "—";
  if (opt.enabled === false) {
    const note = defenseDisabledLabel(opt);
    return note || defenseI18n("defense.disabled.fallback");
  }
  if (kind === "patrol") return defenseEffectLine(kind, opt).split(".")[0] || "✓";
  const timing = defenseTimingLine(opt);
  if (timing) return timing.split("—")[0].trim();
  return defenseCostLine(opt.cost, kind).replace(/<[^>]+>/g, " ").trim() || "✓";
}

function defenseChoicePickerHtml(d, recoKind, selected) {
  return `<div class="defense-choice-picker" data-testid="defense-choice-picker" role="tablist" aria-label="${escHtml(defenseI18n("defense.decisionTitle"))}">
    ${defenseChoiceKinds().map(kind => {
      const opt = defenseOptionForKind(d, kind);
      const meta = defenseChoiceMeta(kind);
      const isSel = selected === kind;
      const isReco = recoKind === kind;
      const disabled = !opt || opt.enabled === false;
      const cls = [
        "defense-pick-btn",
        isSel ? "is-selected" : "",
        isReco ? "is-reco" : "",
        disabled ? "is-disabled" : "",
      ].filter(Boolean).join(" ");
      return `<button type="button" class="${cls}" role="tab" aria-selected="${isSel ? "true" : "false"}"
        data-testid="defense-pick-${kind}" ${disabled ? "disabled" : ""} onclick="selectDefenseChoice('${kind}')">
        <span class="defense-pick-icon" aria-hidden="true">${meta.icon}</span>
        <span class="defense-pick-label">${escHtml(defenseI18n(meta.title))}</span>
        ${isReco ? `<span class="defense-pick-reco">${escHtml(defenseI18n("defense.recommended"))}</span>` : ""}
        <span class="defense-pick-brief hint">${escHtml(defensePickerBrief(kind, opt))}</span>
      </button>`;
    }).join("")}
  </div>`;
}

function defenseChoiceDetailHtml(kind, opt, recoKind) {
  if (!opt) return "";
  const meta = defenseChoiceMeta(kind);
  const enabled = opt.enabled !== false;
  const isReco = recoKind === kind;
  const pending = S._defensePending === meta.act;
  const btnClass = isReco && enabled
    ? "btn gold defense-choice-cta"
    : "btn sm defense-choice-cta defense-choice-cta-secondary";
  const disabledNote = !enabled
    ? `<p class="defense-disabled hint" data-testid="defense-disabled-${kind}">${escHtml(defenseDisabledLabel(opt))}</p>`
    : "";
  const recoBadge = isReco
    ? `<span class="defense-reco-badge" data-testid="defense-reco-${kind}">${escHtml(defenseI18n("defense.recommended"))}</span>`
    : "";
  const pendingBadge = pending
    ? `<span class="defense-pending-badge" data-testid="defense-pending-${kind}">${escHtml(defenseI18n("defense.pending"))}</span>`
    : "";
  return `<article class="defense-choice defense-choice-${kind} defense-choice-detail${isReco ? " defense-choice-reco" : ""}${enabled ? "" : " defense-choice-disabled"}"
    data-testid="defense-choice-${kind}" role="tabpanel">
    <header class="defense-choice-head">
      <span class="defense-choice-icon" aria-hidden="true">${meta.icon}</span>
      <div>
        <h3>${escHtml(defenseI18n(meta.title))} ${recoBadge}${pendingBadge}</h3>
        <p class="hint">${escHtml(defenseI18n(meta.blurb))}</p>
      </div>
    </header>
    <dl class="defense-choice-facts">
      <div><dt>${escHtml(defenseI18n("defense.cost"))}</dt><dd>${defenseCostLine(opt.cost, kind) || "—"}</dd></div>
      <div><dt>${escHtml(defenseI18n("defense.timingLabel"))}</dt><dd>${escHtml(defenseTimingLine(opt) || "—")}</dd></div>
      <div><dt>${escHtml(defenseI18n("defense.effectLabel"))}</dt><dd>${escHtml(defenseEffectLine(kind, opt) || "—")}</dd></div>
    </dl>
    ${disabledNote}
    ${enabled ? `<button type="button" class="${btnClass}" data-testid="defense-primary-cta" ${pending || S.busy ? "disabled" : ""} onclick="submitDefenseAction('${meta.act}')">${escHtml(defenseI18n(isReco ? "defense.ctaRecommended" : "defense.ctaChoose"))}</button>` : ""}
  </article>`;
}

function defenseContrastRatio(fg, bg) {
  function chan(c) {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  }
  function parse(col) {
    const m = String(col || "").match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (!m) return null;
    return [Number(m[1]), Number(m[2]), Number(m[3])];
  }
  const f = parse(fg);
  const b = parse(bg);
  if (!f || !b) return 0;
  const l1 = 0.2126 * chan(f[0]) + 0.7152 * chan(f[1]) + 0.0722 * chan(f[2]);
  const l2 = 0.2126 * chan(b[0]) + 0.7152 * chan(b[1]) + 0.0722 * chan(b[2]);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

function defenseMeasureLayout() {
  const modal = document.querySelector(".game-modal-box.game-modal-defense");
  const root = document.querySelector('[data-testid="defense-decision"]');
  if (!modal || !root) return { ok: false, why: "no_modal" };
  const modalRect = modal.getBoundingClientRect();
  const detail = root.querySelector(".defense-choice-detail-wrap");
  const viewRect = detail ? detail.getBoundingClientRect() : modalRect;
  function rectOverlaps(a, b) {
    return a.w > 0 && a.h > 0 && b.w > 0 && b.h > 0
      && a.left < b.right - 1 && a.right > b.left + 1
      && a.top < b.bottom - 1 && a.bottom > b.top + 1;
  }
  function rectInside(outer, r) {
    return r.width > 0 && r.height > 0
      && r.top >= outer.top - 1 && r.bottom <= outer.bottom + 1
      && r.left >= outer.left - 1 && r.right <= outer.right + 1;
  }
  function rectVisible(outer, r) {
    return r.width > 0 && r.height > 0
      && r.bottom > outer.top + 2 && r.top < outer.bottom - 2
      && r.right > outer.left + 2 && r.left < outer.right - 2;
  }
  const chips = [...root.querySelectorAll(".defense-cost-chips .loot-chip")];
  const chipRects = chips.map(el => {
    const r = el.getBoundingClientRect();
    return { w: r.width, h: r.height, left: r.left, top: r.top, right: r.right, bottom: r.bottom };
  });
  const overlaps = [];
  for (let i = 0; i < chipRects.length; i++) {
    for (let j = i + 1; j < chipRects.length; j++) {
      if (rectOverlaps(chipRects[i], chipRects[j])) overlaps.push([i, j]);
    }
  }
  const picks = [...root.querySelectorAll("[data-testid^='defense-pick-']")];
  const pickInModal = picks.length === 3 && picks.every(el => rectVisible(modalRect, el.getBoundingClientRect()));
  const chipOk = chipRects.every(r => r.w > 0 && r.h > 0);
  const chipsInside = chips.every(el => {
    const card = el.closest(".defense-choice-detail, .defense-choice");
    const cr = card ? card.getBoundingClientRect() : modalRect;
    return rectInside(cr, el.getBoundingClientRect());
  });
  const cta = root.querySelector('[data-testid="defense-primary-cta"]');
  let ctaInView = true;
  if (cta) {
    ctaInView = rectVisible(viewRect, cta.getBoundingClientRect());
  }
  const docOverflow = document.documentElement.scrollWidth > window.innerWidth + 2;
  const nav = document.querySelector(".game-nav-bar, .bottom-nav, #gameNavBar");
  let navOverlap = false;
  if (cta && nav) {
    const nr = nav.getBoundingClientRect();
    const cr = cta.getBoundingClientRect();
    navOverlap = cr.bottom > nr.top + 2 && cr.top < nr.bottom - 2;
  }
  return {
    ok: chipOk && !overlaps.length && pickInModal && chipsInside && !docOverflow && ctaInView && !navOverlap,
    overlaps: overlaps.length,
    chipOk,
    pickInModal,
    chipsInside,
    docOverflow,
    ctaInView,
    navOverlap,
    pickCount: picks.length,
  };
}

function defenseCheckSecondaryContrast() {
  const btn = document.querySelector(".defense-choice-cta-secondary:not(:disabled)");
  if (!btn) return { ok: true, skip: true };
  const fg = getComputedStyle(btn).color;
  const bg = getComputedStyle(btn).backgroundColor;
  const ratio = defenseContrastRatio(fg, bg);
  return { ok: ratio >= 4.5, ratio, fg, bg };
}

function defenseLossLootLines(lc) {
  if (!lc || typeof lc !== "object") return "";
  const losses = lc.defender_losses || {};
  const loot = lc.loot_stolen || {};
  const lossParts = Object.keys(losses).filter(k => Number(losses[k]) > 0)
    .map(k => `${Number(losses[k])} ${escHtml(k)}`);
  const lootParts = Object.keys(loot).filter(k => Number(loot[k]) > 0)
    .map(k => `${Number(loot[k])} ${escHtml(k)}`);
  let html = "";
  if (lossParts.length) {
    html += `<div class="defense-outcome-row" data-testid="defense-outcome-losses"><span>${escHtml(defenseI18n("defense.outcome.losses"))}</span><b>${lossParts.join(", ")}</b></div>`;
  }
  if (lootParts.length) {
    html += `<div class="defense-outcome-row" data-testid="defense-outcome-loot"><span>${escHtml(defenseI18n("defense.outcome.loot"))}</span><b>${lootParts.join(", ")}</b></div>`;
  }
  return html;
}

function defenseNextActionHtml(lc) {
  const act = lc && lc.next_action;
  if (!act || !act.label_key) return "";
  const label = t(act.label_key) !== act.label_key ? t(act.label_key) : defenseI18n("defense.viewReport");
  const tab = String(act.tab || "reports");
  return `<button type="button" class="btn sm gold" data-testid="defense-next-action" onclick="defenseDoNextAction('${String(tab).replace(/'/g, "")}')">${escHtml(label)}</button>`;
}

function defenseDoNextAction(tab) {
  closeGameModal();
  if (typeof switchTab === "function") switchTab(tab || "reports");
}

function defenseOpenQueue() {
  const d = S.defense && S.defense.committed;
  const kind = d && d.kind;
  closeGameModal();
  if (kind === "train" && typeof switchTab === "function") switchTab("army");
  else if (typeof switchTab === "function") switchTab("village");
}

function defenseReturnToWarning() {
  DEFENSE_UI.showAccepted = false;
  reopenDefenseDecision();
}

function defenseAcceptedPanelHtml(d) {
  const c = d && d.committed;
  if (!c || typeof c !== "object") return "";
  const status = String(c.status || "");
  const isDone = status === "completed";
  const badge = isDone ? "defense-accepted-completed" : "defense-accepted-queued";
  const stateKey = isDone ? "defense.state.completedAction" : "defense.state.accepted";
  const before = c.completes_before_attack
    ? defenseI18n("defense.accepted.beforeImpact")
    : defenseI18n("defense.accepted.afterImpact");
  const qpos = Number(c.queue_position);
  const qLabel = qpos < 0 ? "—" : String(qpos);
  const kindLabel = c.kind === "wall"
    ? defenseI18n("defense.choice.wallTitle")
    : defenseI18n("defense.choice.trainTitle");
  return `<section class="defense-accepted ${badge}" data-testid="defense-accepted-panel">
    <header class="defense-accepted-head">
      <h3>${escHtml(defenseI18n("defense.accepted.title"))}</h3>
      <span class="defense-accepted-kind">${escHtml(kindLabel)}</span>
    </header>
    <p class="defense-accepted-state" data-testid="defense-accepted-state">${escHtml(defenseI18n(stateKey))}</p>
    <dl class="defense-accepted-facts">
      <div><dt>${escHtml(defenseI18n("defense.accepted.queuePosition"))}</dt><dd data-testid="defense-accepted-queue">${escHtml(qLabel)}</dd></div>
      <div><dt>${escHtml(defenseI18n("defense.accepted.startTick"))}</dt><dd>${escHtml(t("common.ticks", { n: defenseTicksUntil(c.start_tick) }))}</dd></div>
      <div><dt>${escHtml(defenseI18n("defense.accepted.completionTick"))}</dt><dd data-testid="defense-accepted-completion">${escHtml(t("common.ticks", { n: defenseTicksUntil(c.completion_tick) }))}</dd></div>
      <div><dt>${escHtml(defenseI18n("defense.accepted.arriveTick"))}</dt><dd>${escHtml(t("common.ticks", { n: Number(d.eta_ticks || 0) }))}</dd></div>
      <div><dt>${escHtml(before)}</dt><dd data-testid="defense-accepted-before-impact">${c.completes_before_attack ? "✓" : "—"}</dd></div>
      <div><dt>${escHtml(defenseI18n("defense.accepted.projectedDelta"))}</dt><dd data-testid="defense-accepted-delta">+${Number(c.defense_delta || 0)}</dd></div>
    </dl>
    <div class="defense-accepted-actions">
      <button type="button" class="btn sm" data-testid="defense-view-queue" onclick="defenseOpenQueue()">${escHtml(defenseI18n("defense.accepted.viewQueue"))}</button>
      <button type="button" class="btn sm ghost-secondary" data-testid="defense-back-warning" onclick="defenseReturnToWarning()">${escHtml(defenseI18n("defense.accepted.backToWarning"))}</button>
    </div>
  </section>`;
}

function defenseOutcomeStrip() {
  const phase = defenseLifecyclePhase();
  const lc = defenseLifecycle() || {};
  if (phase === "pending") {
    return `<div class="defense-outcome defense-outcome-pending" data-testid="defense-state-pending">${escHtml(defenseI18n("defense.state.pending"))}</div>`;
  }
  if (phase === "accepted" || phase === "completed") {
    return `<div class="defense-outcome defense-outcome-accepted" data-testid="defense-state-${phase}">${escHtml(defenseI18n(phase === "completed" ? "defense.state.completedAction" : "defense.state.accepted"))}</div>`;
  }
  if (phase === "rejected") {
    const lr = S.status && S.status.last_rejected;
    return `<div class="defense-outcome defense-outcome-rejected" data-testid="defense-state-rejected">${escHtml(rejectReasonLabel(lr))}</div>`;
  }
  if (phase === "cancelled") {
    return `<div class="defense-outcome defense-outcome-cancelled" data-testid="defense-state-cancelled">
      <p>${escHtml(defenseI18n("defense.state.cancelled"))}</p>
      <button type="button" class="btn sm gold" data-testid="defense-report-cta" onclick="defenseOpenReports()">${escHtml(defenseI18n("defense.viewReport"))}</button>
      ${defenseNextActionHtml(lc)}
    </div>`;
  }
  if (phase === "imminent") {
    return `<div class="defense-outcome defense-outcome-imminent" data-testid="defense-state-imminent">${escHtml(defenseI18n("defense.state.imminent"))}</div>`;
  }
  if (phase === "resolved") {
    const outcome = String(lc.outcome || "");
    const won = outcome === "defender_win";
    const summary = won ? defenseI18n("defense.outcome.victory") : defenseI18n("defense.outcome.defeat");
    return `<div class="defense-outcome defense-outcome-resolved${won ? " defense-outcome-won" : " defense-outcome-lost"}" data-testid="defense-state-resolved">
      <p data-testid="defense-battle-summary">${escHtml(summary || defenseI18n("defense.outcome.battle"))}</p>
      ${defenseLossLootLines(lc)}
      <div class="defense-outcome-actions">
        <button type="button" class="btn sm gold" data-testid="defense-report-cta" onclick="defenseOpenReports()">${escHtml(defenseI18n("defense.viewReport"))}</button>
        ${defenseNextActionHtml(lc)}
      </div>
    </div>`;
  }
  if (S._defenseError) {
    return `<div class="defense-outcome defense-outcome-error" data-testid="defense-state-error">
      <p>${escHtml(defenseI18n("defense.apiError"))}</p>
      <button type="button" class="btn sm" data-testid="defense-retry-modal" onclick="retryDefenseLoad()">${escHtml(t("common.retry"))}</button>
    </div>`;
  }
  return "";
}

function defenseDecisionBodyHtml() {
  if (S._defenseLoading && !S.defense) {
    return `<div class="defense-decision defense-loading" data-testid="defense-decision-loading">${escHtml(defenseI18n("defense.loading"))}</div>`;
  }
  const d = S.defense;
  if (!d || !d.incoming) {
    if (defenseLifecyclePhase() === "cancelled" || defenseLifecyclePhase() === "resolved" || DEFENSE_UI.phase === "cancelled" || DEFENSE_UI.phase === "resolved" || DEFENSE_UI.phase === "rejected") {
      return `<div class="defense-decision" data-testid="defense-decision-outcome">
        ${defenseOutcomeStrip()}
        <div class="defense-decision-foot">
          <button type="button" class="btn ghost-secondary sm" data-testid="defense-close" onclick="closeGameModal()">${escHtml(defenseI18n("defense.close"))}</button>
        </div>
      </div>`;
    }
    return `<div class="defense-decision" data-testid="defense-no-incoming">
      <p>${escHtml(defenseI18n("defense.noIncomingBody"))}</p>
    </div>`;
  }
  const reco = defenseRecoKind();
  const selected = defenseSelectedKind(d);
  const selOpt = defenseOptionForKind(d, selected);
  const showAccepted = DEFENSE_UI.showAccepted && d.committed;
  const acceptedBlock = showAccepted ? defenseAcceptedPanelHtml(d) : "";
  const pickerBlock = (showAccepted && DEFENSE_UI.phase !== "rejected")
    ? ""
    : `${defenseChoicePickerHtml(d, reco, selected)}
    <div class="defense-choice-detail-wrap" data-testid="defense-choice-detail">
      ${defenseChoiceDetailHtml(selected, selOpt, reco)}
    </div>`;
  return `<div class="defense-decision" data-testid="defense-decision">
    ${defenseSummaryHtml(d)}
    ${acceptedBlock}
    ${pickerBlock}
    ${defenseOutcomeStrip()}
    <div class="defense-decision-foot">
      <button type="button" class="btn ghost-secondary sm" data-testid="defense-close" onclick="closeGameModal()">${escHtml(defenseI18n("defense.close"))}</button>
    </div>
  </div>`;
}

function reopenDefenseDecision() {
  if (!DEFENSE_UI.open) return;
  const bodyEl = $("#gameModalBody");
  if (bodyEl) bodyEl.innerHTML = defenseDecisionBodyHtml();
}

function openDefenseDecision() {
  if (S.busy && S._defensePending) return;
  if (typeof suspendOnboardPlay === "function") suspendOnboardPlay("defense");
  DEFENSE_UI.open = true;
  if (!DEFENSE_UI.selectedChoice) DEFENSE_UI.selectedChoice = defenseRecoKind() || "patrol";
  openGameModal({
    title: defenseI18n("defense.decisionTitle"),
    bodyHtml: defenseDecisionBodyHtml(),
    testId: "defense-decision-modal",
    onOpen: () => {
      document.body.classList.add("defense-decision-open");
      const box = $("#gameModalRoot .game-modal-box");
      if (box) box.classList.add("game-modal-defense");
    },
    onClose: () => {
      document.body.classList.remove("defense-decision-open");
      const box = $("#gameModalRoot .game-modal-box");
      if (box) box.classList.remove("game-modal-defense");
      DEFENSE_UI.open = false;
      DEFENSE_UI.selectedChoice = null;
      if (typeof resumeOnboardPlay === "function") resumeOnboardPlay("defense");
    },
  });
}

function defenseOpenReports() {
  closeGameModal();
  if (typeof markReportsNew === "function") markReportsNew();
  if (typeof switchTab === "function") switchTab("reports");
}

async function submitDefenseAction(kind) {
  if (S.busy) return;
  const vid = (S.status && S.status.village_id) || (S.sess && S.sess.village_id);
  if (!vid) {
    toast(defenseI18n("defense.missingVillage"), true);
    return;
  }
  const d = S.defense || {};
  let body = null;
  if (kind === "patrol") body = { type: "PATROL", payload: { village_id: vid } };
  else if (kind === "wall") body = { type: "VILLAGE_BUILD_START", payload: { village_id: vid, building: "wall" } };
  else if (kind === "train") {
    body = {
      type: "TRAIN",
      payload: { village_id: vid, unit: "militia", count: Number((d.training && d.training.amount) || 5) },
    };
  }
  if (!body) return;
  S.busy = true;
  S._defensePending = kind;
  DEFENSE_UI.phase = "pending";
  DEFENSE_UI.pendingAction = kind;
  reopenDefenseDecision();
  try {
    const r = await apiPostConfirm("/api/game/command", body);
    await refreshDefense();
    if (typeof renderBuildQueueDock === "function") renderBuildQueueDock();
    if (typeof renderMarchesDock === "function") renderMarchesDock();
    if (r.ok) {
      toast(defenseI18n("defense.commandAccepted"));
      if (kind === "patrol" && !defenseIncoming()) {
        DEFENSE_UI.phase = "cancelled";
        DEFENSE_UI.showAccepted = false;
      } else if (kind === "wall" || kind === "train") {
        DEFENSE_UI.showAccepted = true;
        DEFENSE_UI.phase = "accepted";
        DEFENSE_UI.selectedChoice = kind;
      }
      if (typeof markReportsNew === "function") markReportsNew();
    } else {
      DEFENSE_UI.phase = "rejected";
      toast(rejectReasonLabel(S.status && S.status.last_rejected), true);
    }
    reopenDefenseDecision();
  } catch (e) {
    DEFENSE_UI.phase = "rejected";
    toast(defenseI18n("defense.commandErr", { msg: e.message }), true);
    reopenDefenseDecision();
  } finally {
    S.busy = false;
    S._defensePending = null;
  }
}

function renderDefenseWarningBanner() {
  const host = $("#defenseWarningHost");
  if (!host) return;
  if (typeof isTravianShell === "function" && !isTravianShell()) {
    host.style.display = "none";
    host.innerHTML = "";
    return;
  }
  if (!statusHasVillage()) {
    host.style.display = "none";
    host.innerHTML = "";
    return;
  }
  if (S._defenseLoading && !S.defense) {
    host.style.display = "block";
    host.innerHTML = `<div class="defense-warning defense-loading" data-testid="defense-warning-loading">${escHtml(defenseI18n("defense.loading"))}</div>`;
    return;
  }
  if (S._defenseError && !defenseIncoming()) {
    host.style.display = "block";
    host.innerHTML = `<div class="defense-warning defense-error" data-testid="defense-warning-error">
      <span>${escHtml(defenseI18n("defense.apiError"))}</span>
      <button type="button" class="btn sm" data-testid="defense-retry" onclick="retryDefenseLoad()">${escHtml(t("common.retry"))}</button>
    </div>`;
    return;
  }
  if (!defenseIncoming()) {
    host.style.display = "none";
    host.innerHTML = "";
    return;
  }
  const d = S.defense;
  const eta = Number(d.eta_ticks || 0);
  const atk = Number((d.attacker_estimate || {}).strength || 0);
  const def = Number((d.current_defense || {}).defense_power || 0);
  const urgent = DEFENSE_UI.phase === "imminent" ? " defense-warning-imminent" : "";
  host.style.display = "block";
  host.innerHTML = `<button type="button" class="defense-warning${urgent}" data-testid="defense-warning-banner" onclick="openDefenseDecision()">
    <span class="defense-warning-icon" aria-hidden="true">⚠️</span>
    <span class="defense-warning-copy">
      <b>${escHtml(defenseI18n("defense.warningTitle"))}</b>
      <span class="defense-warning-meta">${escHtml(defenseI18n("defense.warningMeta", { eta, attack: atk, defense: def }))}</span>
    </span>
    <span class="defense-warning-cta">${escHtml(defenseI18n("defense.openDecision"))}</span>
  </button>`;
}

function defenseMarchesRowHook() {
  const dock = $("#marchesDock");
  if (!dock || !defenseIncoming()) return;
  if (dock.querySelector("[data-testid='defense-marches-entry']")) return;
  const d = S.defense;
  const eta = Number(d.eta_ticks || 0);
  const list = dock.querySelector(".marches-list");
  const row = document.createElement("div");
  row.className = "marches-row inbound defense-marches-entry";
  row.dataset.testid = "defense-marches-entry";
  row.innerHTML = `<span>⚠️ ${escHtml(defenseI18n("defense.marchesEntry"))}</span>
    <span class="marches-eta">${escHtml(t("common.ticks", { n: eta }))}</span>`;
  row.addEventListener("click", () => openDefenseDecision());
  if (list) list.prepend(row);
  else {
    const card = dock.querySelector(".marches-card");
    if (card) {
      const wrap = el("div", "marches-list");
      wrap.appendChild(row);
      const head = card.querySelector(".marches-head");
      if (head && head.nextSibling) card.insertBefore(wrap, head.nextSibling);
      else card.appendChild(wrap);
    }
  }
}

window.defenseOpenQueue = defenseOpenQueue;
window.defenseReturnToWarning = defenseReturnToWarning;
window.defenseDoNextAction = defenseDoNextAction;
window.refreshDefense = refreshDefense;
window.renderDefenseWarningBanner = renderDefenseWarningBanner;
window.openDefenseDecision = openDefenseDecision;
window.submitDefenseAction = submitDefenseAction;
window.retryDefenseLoad = retryDefenseLoad;
window.defenseIncoming = defenseIncoming;
window.defenseMarchesRowHook = defenseMarchesRowHook;
window.reopenDefenseDecision = reopenDefenseDecision;
window.defenseOpenReports = defenseOpenReports;
window.selectDefenseChoice = selectDefenseChoice;
window.defenseMeasureLayout = defenseMeasureLayout;
window.defenseCheckSecondaryContrast = defenseCheckSecondaryContrast;
