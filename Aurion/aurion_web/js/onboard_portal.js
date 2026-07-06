"use strict";
(function(){
  const PENDING_KEY = "aurion.account.pending";

  function showMsg(text){
    const el = document.getElementById("accountMsg");
    if(!el) return;
    el.textContent = text;
    el.style.display = "block";
  }

  document.getElementById("accountForm")?.addEventListener("submit", function(ev){
    ev.preventDefault();
    const email = String(document.getElementById("accountEmail")?.value || "").trim();
    if(!email) return;
    try{
      localStorage.setItem(PENDING_KEY, JSON.stringify({email: email, ts: Date.now()}));
    }catch(_e){}
    showMsg(typeof t === "function" ? t("portal.onboard.comingSoon") : "Account registration is coming soon.");
  });

  if(typeof applyStaticI18n === "function") applyStaticI18n();
})();
