"use strict";
(function(){
  const params = new URLSearchParams(location.search);
  if(params.get("onboard") !== "1") return;
  // Phase 8.3: golden-loop funnel renders this banner after status loads (onboard_funnel.js).
  return;
  const banner = document.getElementById("onboardBanner");
  if(!banner) return;
  const dismissKey = "aurion.onboard.banner.dismissed";
  if(sessionStorage.getItem(dismissKey)){
    banner.style.display = "none";
    return;
  }
  const back = typeof t === "function" ? t("portal.onboard.back") : "Portal";
  const line = typeof t === "function" ? t("portal.onboard.banner") : "Started as guest — finish setup on the portal:";
  banner.innerHTML =
    '<span class="onboard-banner-text">' + escHtml(line) +
    ' <a href="/onboard.html">' + escHtml(back) + '</a></span>' +
    '<button type="button" class="onboard-banner-dismiss" data-testid="onboard-banner-dismiss" aria-label="Dismiss">×</button>';
  banner.style.display = "flex";
  banner.querySelector(".onboard-banner-dismiss")?.addEventListener("click", function(){
    try{ sessionStorage.setItem(dismissKey, "1"); }catch(_e){}
    banner.style.display = "none";
  });
})();
