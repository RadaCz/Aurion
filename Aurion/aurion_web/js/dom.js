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
  if(/^v_[A-Za-z0-9]+$/i.test(s)) return "Village "+s.replace(/^v_/i,"");
  if(/^npc_/i.test(s)) return s.replace(/^npc_/i,"").replace(/_/g," ").replace(/\b\w/g,c=>c.toUpperCase())+" camp";
  if(/^guest_/i.test(s)) return "Commander "+s.slice(-5);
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
