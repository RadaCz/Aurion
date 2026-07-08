"use strict";
/** Escape text for safe insertion into HTML templates (server/API-driven strings). */
function escHtml(s){
  if(s == null) return "";
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatDisplayName(id){
  const s=String(id||"").trim();
  if(!s) return "";
  const loc=(key,params,fb)=>{ if(typeof t==="function"){ const v=t(key,params); if(v&&v!==key) return v; } return fb; };
  if(/^v_[A-Za-z0-9]+$/i.test(s)){ const n=s.replace(/^v_/i,""); return loc("entity.village",{n:n},"Village "+n); }
  if(/^npc_/i.test(s)){ const name=s.replace(/^npc_/i,"").replace(/_/g," ").replace(/\b\w/g,c=>c.toUpperCase()); return loc("entity.npcCamp",{name:name},name+" camp"); }
  if(/^guest_/i.test(s)){ const id5=s.slice(-5); return loc("entity.commander",{id:id5},"Commander "+id5); }
  return s;
}

function humanizeEntityText(text){
  if(text==null) return "";
  return String(text)
    .replace(/\bv_[A-Za-z0-9]+\b/g, m=>formatDisplayName(m))
    .replace(/\bnpc_[A-Za-z0-9_]+\b/gi, m=>formatDisplayName(m));
}

window.escHtml = escHtml;
window.formatDisplayName = formatDisplayName;
window.humanizeEntityText = humanizeEntityText;
