"use strict";
/* Motion + optional WebAudio SFX (off unless localStorage aurion.sfx=1) */

let _sfxCtx=null;
function sfxEnabled(){
  try{ return localStorage.getItem("aurion.sfx")==="1"; }catch(_e){ return false; }
}
function sfxContext(){
  if(!sfxEnabled()) return null;
  if(!_sfxCtx){
    try{ _sfxCtx=new (window.AudioContext||window.webkitAudioContext)(); }catch(_e){ _sfxCtx=null; }
  }
  return _sfxCtx;
}
function playTone(freq,dur,type){
  const ctx=sfxContext();
  if(!ctx) return;
  try{
    const o=ctx.createOscillator();
    const g=ctx.createGain();
    o.type=type||"sine";
    o.frequency.value=freq;
    g.gain.value=0.04;
    o.connect(g); g.connect(ctx.destination);
    o.start();
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime+(dur||0.12));
    o.stop(ctx.currentTime+(dur||0.12)+0.02);
  }catch(_e){}
}
function playSfx(kind){
  if(!sfxEnabled()) return;
  const k=String(kind||"").toLowerCase();
  if(k==="march") playTone(220,0.08,"triangle");
  else if(k==="battle") playTone(180,0.14,"square");
  else if(k==="build") playTone(440,0.1,"sine");
  else if(k==="victory"){ playTone(523,0.1); setTimeout(()=>playTone(659,0.12),90); }
}

function pulseResourceBars(){
  const v=(S.status&&S.status.village)||{};
  const res=v.resources||{};
  const prev=S._prevResources||{};
  RES.forEach(r=>{
    const cur=Math.floor(res[r.k]||0);
    const was=Math.floor(prev[r.k]||0);
    if(cur>was){
      const el=document.querySelector('[data-testid="res-'+r.k+'"]');
      if(el){ el.classList.add("res-pulse","res-gain"); setTimeout(()=>el.classList.remove("res-pulse","res-gain"),900); }
    }
  });
  S._prevResources={...res};
}

function flashBuildingComplete(bid){
  document.querySelectorAll('.isoBld[data-bid="'+bid+'"], .village-slot[data-bid="'+bid+'"]').forEach(el=>{
    el.classList.add("build-complete-flash");
    setTimeout(()=>el.classList.remove("build-complete-flash"),900);
  });
}

function detectBuildCompletions(){
  const q=((S.status&&S.status.queues)||{}).build||[];
  const ids=q.map(it=>String(it.building||it.building_id||"")).filter(Boolean);
  if(!S._prevBuildIds){
    S._prevBuildIds=ids.slice();
    return;
  }
  S._prevBuildIds.forEach(bid=>{
    if(bid&&!ids.includes(bid)) flashBuildingComplete(bid);
  });
  S._prevBuildIds=ids.slice();
}

function animateKeyEarned(){
  const badge=document.createElement("div");
  badge.className="key-fly-badge";
  badge.textContent="🗝️";
  badge.style.left="50%"; badge.style.top="45%";
  document.body.appendChild(badge);
  setTimeout(()=>badge.remove(),1300);
}

function _totalTroops(){
  const tr=(S.status&&S.status.troops)||{};
  return Object.keys(tr).reduce((sum,k)=>sum+Math.max(0,Math.floor(Number(tr[k])||0)),0);
}

// Floating "⚔️ +N" badge when the garrison grows — the payoff moment for a TRAIN order landing
// (mirrors flashBuildingComplete for builds and animateKeyEarned for keys). Language-neutral (emoji +
// number), so no i18n copy. Transient: removed after the animation.
function animateTrainComplete(n){
  const badge=document.createElement("div");
  badge.className="troop-fly-badge";
  badge.dataset.testid="troop-fly-badge";
  badge.textContent="⚔️ +"+n;
  document.body.appendChild(badge);
  setTimeout(()=>badge.remove(),1400);
}

// Fire the badge when the total garrison increases between refreshes (a train batch completed /
// reinforcements arrived). Only celebrates increases — losses/marches out stay silent. First observation
// primes the baseline so no spurious badge fires on initial load.
function detectTrainCompletions(){
  const cur=_totalTroops();
  const prev=(typeof S._prevTroops==="number")?S._prevTroops:cur;
  if(cur>prev) animateTrainComplete(cur-prev);
  S._prevTroops=cur;
}

function onRefreshJuice(){
  if(!statusHasVillage()) return;
  detectBuildCompletions();
  detectTrainCompletions();
  pulseResourceBars();
}

window.playSfx=playSfx;
window.animateKeyEarned=animateKeyEarned;
window.animateTrainComplete=animateTrainComplete;
window.onRefreshJuice=onRefreshJuice;
