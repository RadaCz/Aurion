"use strict";
const ASSET_MANIFEST_URL = "assets/assets.json";
const ASSET_BASE_URL = new URL("./", new URL(ASSET_MANIFEST_URL, document.baseURI));
S._assetManifest = null;

async function loadAssetManifest(){
  if(S._assetManifest) return S._assetManifest;
  try{
    const r = await fetch(ASSET_MANIFEST_URL, {cache:"no-store"});
    if(r.ok) S._assetManifest = await r.json();
  }catch(_e){}
  return S._assetManifest || null;
}

function buildingLevelKey(lv){
  const n = Number(lv)||0;
  if(n <= 0) return "empty";
  if(n <= 2) return "l1";
  if(n <= 4) return "l3";
  return "l5";
}

function buildingAssetPath(id, lv){
  const m = S._assetManifest;
  const b = m && m.buildings && m.buildings[id];
  if(!b) return null;
  const key = buildingLevelKey(lv);
  let path = b[key] || b.empty || null;
  if(!path) return null;
  if(!path.startsWith("assets/")) path = "assets/" + path.replace(/^\/?/, "");
  return new URL(path, document.baseURI).href;
}

function buildingSpriteHtml(id, lv, altEmoji){
  const path = buildingAssetPath(id, lv);
  if(path){
    return `<img class="bld-sprite" src="${path}" alt="" onerror="this.style.display='none';this.nextElementSibling&&(this.nextElementSibling.style.display='block')"/><span class="bld-fallback" style="display:none">${altEmoji||""}</span>`;
  }
  return `<span class="bld-fallback">${altEmoji||"➕"}</span>`;
}

loadAssetManifest();
