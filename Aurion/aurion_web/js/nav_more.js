"use strict";
/* Bottom-nav "More" menu (UI audit P0 #4): Quests/Market/Expedition/Research/
   Kingdom live in a collapsed menu inside #tabs so the primary nav stays
   Village | Map | Army | Reports | More. The moved buttons keep their ids and
   data-modal/data-tab wiring — app.js delegation on #tabs handles their clicks;
   this module only owns open/close state and the quest-badge mirror. */
(function(){
  function menuEl(){ return document.getElementById("navMoreMenu"); }
  function btnEl(){ return document.getElementById("navMoreBtn"); }
  function isOpen(){ const m=menuEl(); return !!(m && !m.hidden); }
  function setOpen(open){
    const m=menuEl(), b=btnEl();
    if(!m||!b) return;
    m.hidden=!open;
    b.setAttribute("aria-expanded", open?"true":"false");
    b.classList.toggle("on", open);
  }
  document.addEventListener("click", function(ev){
    const b=btnEl(), m=menuEl();
    if(!b||!m) return;
    if(b.contains(ev.target)){ setOpen(!isOpen()); return; }
    // A click on a menu item (or anywhere else) closes the menu; the item's own
    // data-modal/data-tab handler still runs via the #tabs delegation.
    if(isOpen()) setOpen(false);
  });
  document.addEventListener("keydown", function(ev){
    if(ev.key==="Escape" && isOpen()) setOpen(false);
  });
  // qBadge sits inside the collapsed menu — mirror its count on the More button.
  function navMoreSyncBadge(){
    const q=document.getElementById("qBadge");
    const mb=document.getElementById("moreBadge");
    if(!q||!mb) return;
    const shown=q.style.display!=="none" && String(q.textContent||"").trim()!=="";
    mb.style.display=shown?"":"none";
    mb.textContent=String(q.textContent||"");
  }
  window.navMoreSyncBadge=navMoreSyncBadge;
})();
