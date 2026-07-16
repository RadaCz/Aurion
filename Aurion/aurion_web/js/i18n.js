"use strict";
(function(){
  // Default EN; a runtime locale switch (setLocale) swaps the active pack when a CS pack is present.
  let LOCALE = "en";
  let PACK = window.AURION_I18N_EN || {};

  function t(key, params){
    let s = PACK[key];
    if(s == null) s = String(key || "");
    if(params && typeof params === "object"){
      Object.keys(params).forEach(k=>{
        s = s.replace(new RegExp("\\{"+k+"\\}","g"), String(params[k]));
      });
    }
    return s;
  }

  function resolveLabel(item){
    if(!item) return "";
    if(item.label_key){
      const s = t(item.label_key, item.label_params || {});
      if(s && s !== item.label_key) return s;
    }
    if(item.title_key){
      const s = t(item.title_key, item.title_params || {});
      if(s && s !== item.title_key) return s;
    }
    if(item.headline_key){
      const s = t(item.headline_key, item.headline_params || {});
      if(s && s !== item.headline_key) return s;
    }
    const raw = item.label || item.title || item.headline || "";
    if(raw && /^(t2_|q[0-9B]|GUIDE_)/.test(String(raw))){
      const k = "quest." + raw;
      const s = t(k);
      if(s && s !== k) return s;
    }
    return raw;
  }

  function resolveQuestPreview(qr){
    if(!qr) return "";
    if(qr.next_preview_key){
      const s = t(qr.next_preview_key, qr.next_preview_params || {});
      if(s && s !== qr.next_preview_key) return s;
    }
    const id = String(qr.next_preview_id || "").trim();
    if(id){
      const k = "quest." + id;
      const s = t(k);
      if(s && s !== k) return s;
    }
    const raw = String(qr.next_preview || "").trim();
    if(raw && /^(t2_|q[0-9B]|GUIDE_)/.test(raw)){
      const k = "quest." + raw;
      const s = t(k);
      if(s && s !== k) return s;
    }
    return raw;
  }

  function resolveDeckHeadline(tgt){
    if(!tgt) return "";
    if(tgt.headline_key){
      const params = Object.assign({}, tgt.headline_params || {});
      if(params.title_key){
        params.title = t(params.title_key, params.title_params || {});
        delete params.title_key;
      }
      const s = t(tgt.headline_key, params);
      if(s && s !== tgt.headline_key) return s;
    }
    return resolveLabel(tgt);
  }

  function resolveActionReason(item){
    if(!item) return "";
    if(item.reason_key){
      const s = t(item.reason_key, item.reason_params || {});
      if(s && s !== item.reason_key) return s;
    }
    return item.reason || "";
  }

  function resolveRiskLabel(risk, stakes){
    const stakesObj=(stakes&&typeof stakes==="object")?stakes:null;
    const rk=String(risk||"unknown").toLowerCase();
    const key="risk."+rk;
    const localized=t(key);
    if(localized && localized!==key) return localized;
    if(stakesObj&&stakesObj.risk_text) return String(stakesObj.risk_text);
    const fb=t("risk.unknown");
    return fb!== "risk.unknown"?fb:String(risk||"?");
  }

  function applyStaticI18n(){
    document.querySelectorAll("[data-i18n]").forEach(el=>{
      const k = el.getAttribute("data-i18n");
      if(!k) return;
      const val = t(k);
      if(el.tagName === "INPUT" || el.tagName === "TEXTAREA") el.placeholder = val;
      else el.textContent = val;
    });
    document.documentElement.lang = String(LOCALE || "en");
  }

  function getLocale(){ return LOCALE; }

  function _applyPack(l){
    const cs = window.AURION_I18N_CS;
    if(String(l).toLowerCase() === "cs" && cs && typeof cs === "object"){ LOCALE = "cs"; PACK = cs; }
    else { LOCALE = "en"; PACK = window.AURION_I18N_EN || {}; }   // fallback EN for unknown locale
  }
  function _saveLocale(){ try{ localStorage.setItem("aurion.locale", LOCALE); }catch(_e){} }
  function _updateSwitchUI(){
    try{
      document.querySelectorAll("#localeSwitch [data-testid^='locale-switch-']").forEach(b=>{
        const on = b.getAttribute("data-testid") === ("locale-switch-" + LOCALE);
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
    }catch(_e){}
  }
  function setLocale(lang){
    _applyPack(lang);
    _saveLocale();
    try{ applyStaticI18n(); }catch(_e){}
    _updateSwitchUI();
    if(typeof window.aurionRerender === "function"){ try{ window.aurionRerender(); }catch(_e){} }
  }
  function initLocale(){
    // R15 BLOK C (2026-07-16): honor browser locale when the player has
    // no saved preference. Owner reported fresh world starting EN even
    // for a CS-locale browser — the ?lang=xx URL override still wins,
    // and once the player toggles the locale switcher it's saved to
    // localStorage.aurion.locale which wins over navigator.
    // Priority: ?lang=xx -> localStorage.aurion.locale -> navigator.language -> EN
    let l = "en";
    try{
      const q = new URLSearchParams(location.search).get("lang");
      if(q){
        l = q;
      } else {
        const saved = localStorage.getItem("aurion.locale");
        if(saved){
          l = saved;
        } else if(typeof navigator !== "undefined" && navigator.language){
          const nav = String(navigator.language).toLowerCase();
          if(nav.startsWith("cs") || nav.startsWith("sk")) l = "cs";  // sk is close enough for now
        }
      }
    }catch(_e){}
    _applyPack(l);
    _updateSwitchUI();
  }

  window.t = t;
  window.resolveLabel = resolveLabel;
  window.resolveQuestPreview = resolveQuestPreview;
  window.resolveDeckHeadline = resolveDeckHeadline;
  window.resolveActionReason = resolveActionReason;
  window.resolveRiskLabel = resolveRiskLabel;
  window.getLocale = getLocale;
  window.setLocale = setLocale;
  window.initLocale = initLocale;
  window.applyStaticI18n = applyStaticI18n;

  initLocale();  // pick EN/CS from ?lang or localStorage before the first render
  if(document.readyState === "loading"){
    document.addEventListener("DOMContentLoaded", function(){ applyStaticI18n(); _updateSwitchUI(); });
  } else {
    applyStaticI18n();
    _updateSwitchUI();
  }
})();
