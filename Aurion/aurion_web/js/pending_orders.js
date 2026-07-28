"use strict";
/* Pending orders — client-side acknowledgment for just-queued quick actions.
   /api/game/quick/build|train queue a command that only appears in
   status.queues on the NEXT tick, and the background poll runs every 6s —
   so without this, panels deny the player's action for several seconds
   ("Nothing running", "Builders idle") right after they click Build/Train.
   Same pattern as pending scouts (world.js): a small in-memory registry the
   panels consult as a fallback until real status supersedes it.

   Drop rule: an entry dies when the real queue for its kind shows a row
   (server truth took over), or when a status arrives from reg_tick+2 or
   later. The +1 grace tick matters: a command written while the next tick
   is already mid-run executes one tick later, so a reg_tick+1 status can
   legitimately still show an empty queue. A rejected command therefore
   shows an optimistic row for at most ~2 ticks before the panels go honest
   again (the rejection toast tells the player what happened). */

function registerPendingOrder(kind, key, label){
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const list=(S._pendingOrders=Array.isArray(S._pendingOrders)?S._pendingOrders:[]);
  list.push({kind:String(kind||""), key:String(key||""), label:String(label||key||""), reg_tick:tick});
  if(list.length>8) list.splice(0, list.length-8);
  // Acknowledge on-screen immediately — the panels only re-render on
  // refresh otherwise, and the whole point is instant feedback.
  if(typeof renderActiveOrders==="function") renderActiveOrders();
  if(S.tab==="village"&&typeof renderVillage==="function") renderVillage();
  else if(S.tab==="army"&&typeof renderArmy==="function") renderArmy();
}

// P1-1b: per-kind supersede — an entry also dies the moment REAL status shows
// its order (march appears in travels, expedition/research turn active), so a
// pending row never sits next to the server-truth row it acknowledged.
function _pendingKindSuperseded(p){
  const q=(S.status&&S.status.queues)||{};
  if((q[p.kind]||[]).length) return true;              // real queue row took over
  if(p.kind==="march"){
    const travels=(typeof activeTravels==="function")?activeTravels():((S.status&&S.status.travels)||[]);
    return (travels||[]).some(tr=>tr&&String(tr.to_x)+","+String(tr.to_y)===p.key);
  }
  if(p.kind==="expedition"){
    const mio=(typeof marchesIncomingOutgoing==="function")?marchesIncomingOutgoing():null;
    return !!(mio&&mio.exp);
  }
  if(p.kind==="research"){
    const rs=(typeof researchSurface==="function")?researchSurface():null;
    return !!(rs&&rs.research_active);
  }
  return false;
}

function pendingOrders(kind){
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const list=(Array.isArray(S._pendingOrders)?S._pendingOrders:[]).filter(p=>{
    if(!p||tick>Number(p.reg_tick)+1) return false;    // past the grace tick: server truth
    if(_pendingKindSuperseded(p)) return false;        // real status row took over
    return true;
  });
  S._pendingOrders=list;
  return kind?list.filter(p=>p.kind===String(kind)):list;
}

window.registerPendingOrder=registerPendingOrder;
window.pendingOrders=pendingOrders;
