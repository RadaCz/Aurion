"use strict";
/* v8b ONB1 — first-run overlay (localStorage.aurion_onboard_step + ?onboard=1). */
const ONBOARD_STEP_KEY = "aurion_onboard_step";
const ONBOARD_DONE_VAL = "done";
const ONBOARD_STEPS = [1, 2, 3, 4, 5, 6];

function onboardQueryActive(){
  try{
    const p = new URLSearchParams(location.search);
    return p.get("onboard") === "1" || p.get("onboard") === "reset";
  }catch(_e){ return false; }
}

function onboardStoredStep(){
  try{
    const s = localStorage.getItem(ONBOARD_STEP_KEY);
    if(s === ONBOARD_DONE_VAL) return ONBOARD_DONE_VAL;
    const n = parseInt(s, 10);
    return ONBOARD_STEPS.includes(n) ? n : null;
  }catch(_e){ return null; }
}

function onboardSetStep(step){
  try{
    if(step === ONBOARD_DONE_VAL || ONBOARD_STEPS.includes(step)){
      localStorage.setItem(ONBOARD_STEP_KEY, String(step));
    }
  }catch(_e){}
}

function onboardShouldRun(){
  const s = onboardStoredStep();
  // R14 BLOK A (2026-07-15) — real bug caught by R13-D playtester F3:
  // once step advanced past 1, this returned false and the tour ended
  // immediately after "STEP 1 OF 6". The lie in the label was the
  // symptom; the missing "step-in-progress" branch was the cause.
  // Now: run when never-shown (null), when force-reset (?onboard=1),
  // or when we're mid-tour on a valid step number. Only "done" stops.
  if(s === ONBOARD_DONE_VAL) return false;
  if(onboardQueryActive()) return true;
  if(typeof s === "number" && ONBOARD_STEPS.includes(s)) return true;
  return s === null;
}

function isOnboardPlayActive(){
  const ov = document.getElementById("onboardOverlay");
  return !!(ov && ov.style.display !== "none" && ov.classList.contains("onboard-on"));
}

function onboardHasFarmQueued(){
  const blds = ((S.status && S.status.village) || {}).buildings || {};
  const q = (S.status && S.status.queues) || {};
  const builds = q.build || [];
  if(buildingLevel(blds,"farm")>0) return true;
  return builds.some(it => String(it.building_id || it.building || "") === "farm");
}

function onboardHasTroops(){
  const tr = (S.status && S.status.troops) || {};
  return Math.floor(tr.militia || 0) + Math.floor(tr.archer || 0) > 0;
}

function onboardHadCombat(){
  const feed=(S.status&&S.status.player_feed)||[];
  if(typeof isCombatFeedItem==="function") return feed.some(it=>isCombatFeedItem(it));
  return typeof hasCompletedRaid==="function"&&hasCompletedRaid();
}

function onboardTargetStep(){
  if(!statusHasVillage()) return 1;
  if(!onboardHasFarmQueued()) return 1;
  if(!onboardHasTroops()){
    const q = (S.status && S.status.queues) || {};
    if((q.train || []).length) return 2;
    return 3;
  }
  if(S.tab !== "map" && !(typeof activeTravels === "function" && activeTravels().length)) return 4;
  if(onboardHadCombat()&&S.tab!=="reports") return 5;
  return 6;
}

function syncOnboardPlayStep(){
  if(!onboardShouldRun()) return onboardStoredStep();
  let stored = onboardStoredStep();
  if(stored === null) stored = 1;
  const target = onboardTargetStep();
  if(target > stored) onboardSetStep(target);
  return onboardStoredStep() || stored;
}

function clearOnboardHighlights(){
  document.querySelectorAll(".onboard-play-highlight").forEach(el => el.classList.remove("onboard-play-highlight"));
}

function onboardSpotlightSelectors(step){
  const map = {
    1: ['[data-testid="taskmaster-dock"]', '[data-testid="taskmaster-cta"]', '#tabs .tab[data-tab="village"]', '#view .travian-stage'],
    2: ['#activityRail', '#activityRailBody', '[data-testid="build-queue-item"]'],
    3: ['#tabs .tab[data-tab="army"]', '[data-testid="army-train-militia-5"]', '[data-testid="army-train-militia-1"]'],
    4: ['#tabs .tab[data-tab="map"]', '#view .map-panel', '#view .mapgrid-iso'],
    5: ['#tabs .tab[data-tab="reports"]', '[data-testid="reports-newest-combat"]', '[data-testid="reports-new-badge"]'],
    6: ['[data-testid="nav-kingdom-btn"]', '#navKingdomBtn', '[data-testid="kingdom-hub"]']
  };
  return map[step] || ["#primaryScene"];
}

function firstVisibleOnboardTarget(step){
  for(const sel of onboardSpotlightSelectors(step)){
    const el = document.querySelector(sel);
    if(el && el.offsetParent !== null && el.getBoundingClientRect().width > 0) return el;
  }
  // B6 (2026-07-26): NEVER fall back to highlighting the whole #primaryScene. A step whose target is
  // currently hidden/locked (e.g. Kingdom behind "More" before it is unlocked) used to spotlight the
  // ENTIRE scene, which then painted over + pointer-intercepted the guided taskmaster CTA at the
  // village->map handoff (.onboard-play-highlight z-index:8602 vs the dock's 25/45). Returning null
  // lets renderOnboardPlay SKIP the step so the tour respects progressive disclosure and never blocks
  // the guided CTA. The step's spotlight resumes if/when its target becomes visible.
  return null;
}

function positionOnboardRing(target){
  const ring = document.getElementById("onboardRing");
  if(!ring || !target) return;
  const r = target.getBoundingClientRect();
  const pad = 8;
  ring.style.display = "block";
  ring.style.top = Math.max(4, r.top - pad) + "px";
  ring.style.left = Math.max(4, r.left - pad) + "px";
  ring.style.width = Math.min(window.innerWidth - 8, r.width + pad * 2) + "px";
  ring.style.height = (r.height + pad * 2) + "px";
}

function positionOnboardCard(step){
  const card = document.getElementById("onboardCard");
  const target = firstVisibleOnboardTarget(step);
  if(!card || !target) return;
  const r = target.getBoundingClientRect();
  card.style.top = Math.min(window.innerHeight - 240, r.bottom + 16) + "px";
  card.style.left = Math.max(12, Math.min(window.innerWidth - 360, r.left)) + "px";
}

function hideOnboardOverlay(){
  const ov = document.getElementById("onboardOverlay");
  if(ov){ ov.style.display = "none"; ov.classList.remove("onboard-on"); ov.innerHTML = ""; }
  clearOnboardHighlights();
}

function isOnboardPlaySuspended(){
  return !!(S._onboardSuspended && Object.keys(S._onboardSuspended).length);
}

function suspendOnboardPlay(reason){
  const key = String(reason || "default");
  S._onboardSuspended = S._onboardSuspended || {};
  if(!S._onboardSuspended[key]){
    S._onboardSuspended[key] = true;
    if(isOnboardPlayActive()){
      S._onboardWasActiveBeforeSuspend = true;
    }
    hideOnboardOverlay();
  }
}

function resumeOnboardPlay(reason){
  const key = String(reason || "default");
  if(!S._onboardSuspended || !S._onboardSuspended[key]) return;
  delete S._onboardSuspended[key];
  if(Object.keys(S._onboardSuspended).length) return;
  if(S._onboardWasActiveBeforeSuspend && onboardShouldRun()){
    S._onboardWasActiveBeforeSuspend = false;
    renderOnboardPlay();
  } else {
    S._onboardWasActiveBeforeSuspend = false;
  }
}

function onboardStepCopy(step){
  const key = "onboard.step" + step;
  return typeof t === "function" ? t(key) : key;
}

function renderOnboardPlay(){
  if(isOnboardPlaySuspended()){ hideOnboardOverlay(); return; }
  if(!onboardShouldRun()){ hideOnboardOverlay(); return; }
  if(!statusHasVillage()) return;

  const step = syncOnboardPlayStep();
  if(step === ONBOARD_DONE_VAL){ hideOnboardOverlay(); return; }

  // B6 (2026-07-26): the tour is no longer a linear "STEP X OF 6" march — it is contextual hints that
  // subordinate to the taskmaster rail (one leading voice). Resolve the target FIRST; if none is
  // visible, this step's feature is hidden/locked (e.g. Kingdom behind "More") — SKIP it: no backdrop,
  // no ring, no whole-scene highlight blocking the guided CTA. The step resumes on a later render if
  // its target appears (progressive disclosure). And once the player is clearly progressing via the
  // rail (they have fought), retire a tour that can only sit dormant on a hidden step, so it never
  // re-triggers later when they finally open "More".
  const target = firstVisibleOnboardTarget(step);
  if(!target){
    if(typeof onboardHadCombat === "function" && onboardHadCombat()){
      onboardSetStep(ONBOARD_DONE_VAL);
    }
    hideOnboardOverlay();
    return;
  }

  let ov = document.getElementById("onboardOverlay");
  if(!ov) return;
  if(!ov.querySelector("#onboardRing")){
    ov.innerHTML =
      '<div class="onboard-backdrop" id="onboardBackdrop"></div>' +
      '<div class="onboard-ring" id="onboardRing"></div>' +
      '<div class="onboard-card panel" id="onboardCard" role="dialog" aria-live="polite"></div>';
  }
  ov.style.display = "block";
  ov.classList.add("onboard-on");

  clearOnboardHighlights();
  target.classList.add("onboard-play-highlight");
  if(step === 1){
    const cta = document.querySelector('[data-testid="attention-primary-cta"]');
    if(cta) cta.classList.add("onboard-play-highlight");
  }
  if(step === 2){
    const rail = document.getElementById("activityRail");
    if(rail && rail.classList.contains("rail-collapsed")) rail.classList.remove("rail-collapsed");
  }
  positionOnboardRing(target);
  positionOnboardCard(step);

  const total = ONBOARD_STEPS.length;
  const skipLbl = typeof t === "function" ? t("onboard.skip") : "Skip";
  const nextLbl = typeof t === "function" ? t("onboard.next") : "Got it";
  const stepLbl = typeof t === "function" ? t("onboard.progress", {n: step, total}) : step + "/" + total;

  const card = document.getElementById("onboardCard");
  if(!card) return;
  card.dataset.testid = "onboard-step-" + step;
  card.innerHTML =
    '<div class="onboard-step-tag">' + escHtml(stepLbl) + '</div>' +
    '<div class="onboard-body">' + escHtml(onboardStepCopy(step)) + '</div>' +
    '<div class="onboard-actions">' +
    '<button type="button" class="btn sm" data-testid="onboard-skip" id="onboardSkipBtn">' + escHtml(skipLbl) + '</button>' +
    '<button type="button" class="btn sm gold" data-testid="onboard-next" id="onboardNextBtn">' + escHtml(nextLbl) + '</button>' +
    '</div>';

  document.getElementById("onboardSkipBtn")?.addEventListener("click", function(){
    onboardSetStep(ONBOARD_DONE_VAL);
    hideOnboardOverlay();
    if(typeof renderOnboardFunnel === "function") renderOnboardFunnel();
  });
  document.getElementById("onboardNextBtn")?.addEventListener("click", function(){
    if(step >= total){
      onboardSetStep(ONBOARD_DONE_VAL);
      hideOnboardOverlay();
    } else {
      onboardSetStep(step + 1);
      if(step + 1 === 3) switchTab("army");
      else if(step + 1 === 4) switchTab("map");
      else if(step + 1 === 5) switchTab("reports");
      else if(step + 1 === 6) switchTab("quests");
      else if(step + 1 === 2) switchTab("village");
    }
    setTimeout(renderOnboardPlay, 80);
    if(typeof renderOnboardFunnel === "function") renderOnboardFunnel();
  });
}

function resetOnboardForPortal(){
  try{
    const p = new URLSearchParams(location.search);
    if(p.get("onboard") === "reset"){
      localStorage.removeItem(ONBOARD_STEP_KEY);
    } else if(p.get("onboard") === "1" && onboardStoredStep() === null){
      onboardSetStep(1);
    }
  }catch(_e){}
}

resetOnboardForPortal();
window.renderOnboardPlay = renderOnboardPlay;
window.isOnboardPlayActive = isOnboardPlayActive;
window.isOnboardPlaySuspended = isOnboardPlaySuspended;
window.suspendOnboardPlay = suspendOnboardPlay;
window.resumeOnboardPlay = resumeOnboardPlay;
window.onboardSetStep = onboardSetStep;
