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

// P1-1d: gear drop — a new equipment item (stash or equipped) pops a badge with
// the item's name. Mirrors detectTrainCompletions: baseline+diff on refresh.
function _equipmentItems(){
  const inv=(S.status&&S.status.inventory)||{};
  const out=[];
  (Array.isArray(inv.stash)?inv.stash:[]).forEach(i=>{
    if(i&&i.type==="equipment") out.push({id:String(i.id||i.name||""), name:String(i.name||"")});
  });
  const eq=inv.equipped||{};
  Object.keys(eq).forEach(k=>{
    const it=eq[k];
    if(it&&(it.id||it.name)) out.push({id:String(it.id||it.name||""), name:String(it.name||"")});
  });
  return out;
}

function animateGearDrop(label){
  const badge=document.createElement("div");
  badge.className="troop-fly-badge gear-fly-badge";
  badge.dataset.testid="gear-fly-badge";
  badge.textContent="🛡️ "+String(label||"");
  document.body.appendChild(badge);
  setTimeout(()=>badge.remove(),1600);
}

function detectGearGains(){
  const items=_equipmentItems();
  const ids=items.map(i=>i.id).sort();
  const prev=Array.isArray(S._prevGearIds)?S._prevGearIds:null;
  S._prevGearIds=ids;
  if(!prev||ids.length<=prev.length) return;   // first sight primes the baseline
  const prevSet=new Set(prev);
  const fresh=items.filter(i=>!prevSet.has(i.id));
  const first=fresh[0];
  animateGearDrop((first&&first.name)||("+"+(ids.length-prev.length)));
}

// P1-1d: hero/commander level-up — "⭐ Lv N" float + a temporary glow on the
// hero portrait HUD. The Lv badge used to re-render silently.
function detectHeroLevelUp(){
  const lvl=Math.floor(Number(((S.status||{}).hero||{}).level||0));
  const prev=(typeof S._prevHeroLevel==="number")?S._prevHeroLevel:null;
  if(lvl>0) S._prevHeroLevel=lvl;
  if(prev==null||!(lvl>prev)) return;
  const badge=document.createElement("div");
  badge.className="troop-fly-badge hero-level-badge";
  badge.dataset.testid="hero-level-badge";
  badge.textContent="⭐ Lv "+lvl;
  document.body.appendChild(badge);
  setTimeout(()=>badge.remove(),1600);
  const hud=document.querySelector(".hero-portrait-hud");
  if(hud){ hud.classList.add("hero-portrait-pulse"); setTimeout(()=>hud.classList.remove("hero-portrait-pulse"),4000); }
}

// A3: equip moment — "you got stronger". One-shot badge with the honest item
// power delta + a glow on the hero portrait and the battle-rating headline.
function animateGearEquip(name, deltaPct){
  const badge=document.createElement("div");
  badge.className="troop-fly-badge equip-fly-badge";
  badge.dataset.testid="equip-fly-badge";
  const d=Math.floor(Number(deltaPct)||0);
  badge.textContent="⚡ "+String(name||"")+(d>0?(" · +"+d+"%"):"");
  document.body.appendChild(badge);
  setTimeout(()=>badge.remove(),1600);
  const hud=document.querySelector(".hero-portrait-hud");
  if(hud){ hud.classList.add("hero-portrait-pulse"); setTimeout(()=>hud.classList.remove("hero-portrait-pulse"),3000); }
  const rating=document.querySelector('[data-testid="army-battle-rating"]');
  if(rating){ rating.classList.add("rating-pulse"); setTimeout(()=>rating.classList.remove("rating-pulse"),1200); }
  const doll=document.querySelector('[data-testid="gear-paperdoll"]');
  if(doll){ doll.classList.add("rating-pulse"); setTimeout(()=>doll.classList.remove("rating-pulse"),1200); }
}

// P1-1d: quest reward claim — float the reward chips (called from claimQuest).
function animateRewardClaim(reward){
  const badge=document.createElement("div");
  badge.className="troop-fly-badge reward-fly-badge";
  badge.dataset.testid="reward-fly-badge";
  const chips=(typeof formatLootChips==="function")?formatLootChips(reward||{}):"";
  if(chips) badge.innerHTML="🎁 "+chips;
  else badge.textContent="🎁";
  document.body.appendChild(badge);
  setTimeout(()=>badge.remove(),1600);
}

// P1-1d: one-shot edge vignettes — defeat (red) and incoming threat (amber).
// Felt, not celebrated; both are pointer-transparent and auto-remove.
function animateDefeatSting(){
  const v=document.createElement("div");
  v.className="defeat-sting"; v.dataset.testid="defeat-sting";
  document.body.appendChild(v);
  setTimeout(()=>v.remove(),1400);
}
function animateThreatSting(){
  const v=document.createElement("div");
  v.className="threat-sting"; v.dataset.testid="threat-sting";
  document.body.appendChild(v);
  setTimeout(()=>v.remove(),1700);
}

function onRefreshJuice(){
  if(!statusHasVillage()) return;
  detectBuildCompletions();
  detectTrainCompletions();
  detectGearGains();
  detectHeroLevelUp();
  pulseResourceBars();
}

window.playSfx=playSfx;
window.animateKeyEarned=animateKeyEarned;
window.animateTrainComplete=animateTrainComplete;
window.animateGearDrop=animateGearDrop;
window.animateGearEquip=animateGearEquip;
window.animateRewardClaim=animateRewardClaim;
window.animateDefeatSting=animateDefeatSting;
window.animateThreatSting=animateThreatSting;
window.onRefreshJuice=onRefreshJuice;
