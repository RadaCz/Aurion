"use strict";
/* P1-1a — live ETA ticking (ship-path brief Phase 1: "every timer visibly
   ticks down"). Every tick-denominated ETA label used to be re-rendered only
   on the ~3-6s poll, so countdowns jumped instead of ticking. This module is
   the shared per-second renderer: render paths stamp
     <span class="eta-live" data-eta-tick="<absolute tick>">~12s</span>
   via etaLiveSpanHtml(), and one 1s loop rewrites every stamped span's
   textContent from wall-clock — same contract shape as resource_interp_v1
   (renderTop stamps data-server-val; a loop rewrites textContent in place).

   Time source: S._tickPulse (coach.js observeTickPulse) — measured tick
   cadence (intervalMs) + the timestamp of the last observed tick (lastMs).
   Remaining wall-clock for absolute tick T =
     (T - currentTick - 1) * cadence + time left in the current tick.
   Falls back to the contract 3s cadence before the first measurement.
   UI-only; the deterministic tick stays the sole authority (GFA P6 rule). */

const ETA_LIVE_FALLBACK_TICK_MS = 1500;
// Anchor for the pre-first-pulse window: before observeTickPulse has seen a
// tick (p.lastMs=0) there is no real phase, so derive a synthetic one from
// module-load time — the countdown still visibly ticks instead of freezing.
const ETA_LIVE_BOOT_MS = Date.now();

function etaLiveRemainingMs(etaTick){
  const p=S._tickPulse||{};
  const cur=Math.floor(Number((S.status&&S.status.tick)||0));
  const iv=(p.intervalMs>0)?p.intervalMs:ETA_LIVE_FALLBACK_TICK_MS;
  const ticksLeft=Math.floor(Number(etaTick))-cur;
  if(!(ticksLeft>0)) return 0;
  const inTick=(p.lastMs>0)
    ? Math.max(0,(p.lastMs+iv)-Date.now())
    : (iv-((Date.now()-ETA_LIVE_BOOT_MS)%iv));
  return (ticksLeft-1)*iv+inTick;
}

function etaLiveText(etaTick){
  const s=Math.max(0,Math.ceil(etaLiveRemainingMs(etaTick)/1000));
  if(s<60) return t("eta.secs",{s:s});
  return t("eta.minSecs",{m:Math.floor(s/60), s:s%60});
}

// Render-time stamp: returns the live span (or "" for past/invalid ticks).
function etaLiveSpanHtml(etaTick){
  const n=Math.floor(Number(etaTick));
  if(!Number.isFinite(n)||n<=0) return "";
  if(etaLiveRemainingMs(n)<=0) return "";
  return `<span class="eta-live" data-eta-tick="${n}">${escHtml(etaLiveText(n))}</span>`;
}

function renderEtaLive(){
  const els=document.querySelectorAll(".eta-live[data-eta-tick]");
  if(!els.length) return;
  els.forEach(el=>{
    const n=Number(el.dataset.etaTick);
    if(!Number.isFinite(n)) return;
    const txt=etaLiveText(n);
    if(el.textContent!==txt) el.textContent=txt;
  });
}

// One shared 1s loop (mirrors coach.js's renderTickPulse interval).
if(!window.__etaLiveTimer) window.__etaLiveTimer=setInterval(renderEtaLive,1000);

window.etaLiveRemainingMs=etaLiveRemainingMs;
window.etaLiveText=etaLiveText;
window.etaLiveSpanHtml=etaLiveSpanHtml;
window.renderEtaLive=renderEtaLive;
