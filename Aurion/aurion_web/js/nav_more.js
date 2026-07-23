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
  // The More menu must respect the same flags the rails respect (reviewer P0):
  // content_arc.suppress_ui (Act 1 suppresses market/alliance/season_meta) and
  // vertical_slice.ui_hide via the existing vsUiHidden rule. Display-only —
  // buttons stay in the DOM (surfacing guards assert their existence).
  function navMoreApplyVisibility(){
    const st=(window.S&&S.status)||{};
    const arc=st.content_arc||{};
    const sup=Array.isArray(arc.suppress_ui)?arc.suppress_ui.map(String):[];
    const qr=((st.player_flow||{}).quest_rail)||st.quest_rail||{};
    const firstCombat=!!qr.first_combat_done;
    const pf=st.player_flow||{};
    const marketQuest=String(qr.active_id||"").includes("market")
      || String((pf.current_goal&&pf.current_goal.id)||"").includes("market")
      || String(pf.phase||"")==="market";
    const setShown=(id,shown)=>{
      const b=document.getElementById(id);
      if(b) b.style.display=shown?"":"none";
    };
    // UI dieta: Market stays hidden until first combat or an active market quest.
    setShown("navMarketBtn", (firstCombat||marketQuest) && sup.indexOf("market")===-1);
    // CONTRACT std.5 (audit finding 5): onboarding step 6 says "Open
    // Kingdom" — while Act 1 suppresses the kingdom button, the tour was
    // pointing the player at a hidden control (next-action must always be
    // doable). While the tour is at step 6, the button stays visible so
    // the promised click works; Act pacing resumes once the tour is done.
    const tourAtKingdomStep=(typeof onboardShouldRun==="function" && onboardShouldRun()
      && typeof onboardStoredStep==="function" && Number(onboardStoredStep())===6);
    setShown("navKingdomBtn", tourAtKingdomStep
      || (firstCombat && (sup.indexOf("alliance")===-1 && sup.indexOf("season_meta")===-1)));
    const researchHidden=(typeof vsUiHidden==="function")?vsUiHidden("research"):false;
    // Research: only after first combat (VS1 combat-first).
    setShown("navResearchBtn", firstCombat && !researchHidden);
  }
  window.navMoreApplyVisibility=navMoreApplyVisibility;
  // qBadge sits inside the collapsed menu — mirror its count on the More button.
  function navMoreSyncBadge(){
    navMoreApplyVisibility(); // re-apply on every status refresh (same hook)
    const q=document.getElementById("qBadge");
    const mb=document.getElementById("moreBadge");
    if(!q||!mb) return;
    const shown=q.style.display!=="none" && String(q.textContent||"").trim()!=="";
    mb.style.display=shown?"":"none";
    mb.textContent=String(q.textContent||"");
  }
  window.navMoreSyncBadge=navMoreSyncBadge;
})();
