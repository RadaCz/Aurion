"use strict";
/* Localized scout / target flavor.
   scout_intel_v1 emits stable i18n keys + structured params (title_key,
   hook_key, hook_params). This renders them fully localized, falling back to
   the legacy English fields if a key is absent. No copy invented here. */
function scoutResLabel(res){
  const k="resource."+String(res||"");
  return (typeof t==="function"&&t(k)!==k)?t(k):String(res||"");
}
function scoutLootText(list){
  if(!Array.isArray(list)||!list.length) return "";
  return list.map(it=>{
    const res=scoutResLabel(it&&it.res);
    const band=String((it&&it.band)||"medium");
    if(band==="low") return t("scout.lootLittle",{res});
    if(band==="high") return t("scout.lootLots",{res});
    return res;
  }).join(", ");
}
function scoutResolveParam(ns, val){
  const k=ns+"."+String(val||"");
  return (typeof t==="function"&&t(k)!==k)?t(k):String(val||"");
}
function scoutFlavorText(flavor){
  const f=(flavor&&typeof flavor==="object")?flavor:{};
  const title=(f.title_key&&typeof t==="function"&&t(f.title_key)!==f.title_key)?t(f.title_key):(f.title||"");
  let hook=f.hook||"";
  if(f.hook_key&&typeof t==="function"){
    const p=(f.hook_params&&typeof f.hook_params==="object")?f.hook_params:{};
    const params={};
    if(p.terrain!=null) params.terrain=scoutResolveParam("terrain",p.terrain);
    if(p.risk!=null) params.risk=scoutResolveParam("scout.risk",p.risk);
    if(p.threat!=null) params.threat=scoutResolveParam("scout.threat",p.threat);
    if(p.loot!=null) params.loot=scoutLootText(p.loot);
    const rendered=t(f.hook_key,params);
    if(rendered&&rendered!==f.hook_key) hook=rendered;
  }
  return {title:title,hook:hook};
}
function scoutFlavorHook(flavor){ return scoutFlavorText(flavor).hook; }
function scoutFlavorTitle(flavor){ return scoutFlavorText(flavor).title; }
window.scoutFlavorText=scoutFlavorText;
window.scoutFlavorHook=scoutFlavorHook;
window.scoutFlavorTitle=scoutFlavorTitle;
window.scoutLootText=scoutLootText;
