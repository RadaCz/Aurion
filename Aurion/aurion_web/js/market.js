"use strict";
/* Market — list, create, accept offers */

async function fetchMarketOffers(){
  try{
    const d=await apiGet("/api/game/market/list_offers?status=OPEN&limit=24");
    return (d&&d.offers)||(d&&d.items)||[];
  }catch(_e){
    try{
      const d2=await apiGet("/api/game/market/offers?limit=24");
      return (d2&&d2.items)||(d2&&d2.offers)||[];
    }catch(_e2){ return []; }
  }
}

function formatOfferResources(obj){
  if(!obj||typeof obj!=="object") return "—";
  const chips=formatLootChips(obj);
  if(chips) return chips;
  const ic={wood:"🪵",clay:"🧱",iron:"⛏",food:"🌾",crop:"🌾"};
  return Object.entries(obj).filter(([,v])=>Number(v)>0).map(([k,v])=>(ic[k]||k)+" "+v).join(" ");
}

async function renderMarketBodyHtml(){
  if(!statusHasVillage()){
    return `<div class="empty">${escHtml(t("common.needVillageFirst"))}</div>`;
  }
  const offers=await fetchMarketOffers();
  const sug=(S.status&&S.status.market_suggestion)||null;
  const marketLvl=Number(((S.status&&S.status.village)||{}).buildings?.market||0);
  let h=`<div class="market-modal-body" data-testid="market-modal">`;
  h+=`<p class="hint">${escHtml(t("market.hint"))}</p>`;
  if(marketLvl<1){
    // Browsing stays open (matches the backend gate: list_offers is
    // deliberately ungated) -- only the trade ACTIONS are replaced by one
    // locked CTA, instead of exposing buttons that would just error.
    h+=`<div class="market-locked" data-testid="market-locked" style="margin-bottom:10px">
      <div class="hint">${escHtml(t("market.buildFirstHint"))}</div>
      <button type="button" class="btn gold sm" data-testid="market-build-first-cta" onclick="villageFocusBuilding('market')">${escHtml(t("market.buildFirst"))}</button>
    </div>`;
  } else {
    h+=`<div class="game-modal-actions-row" style="margin-bottom:10px">
    <button type="button" class="btn gold sm" data-testid="market-create-suggested" onclick="wrapPendingAck(this,()=>doMarketCreateSuggested())">${escHtml(t("market.createSuggested"))}</button>
    <button type="button" class="btn sm" data-testid="market-accept-npc" onclick="wrapPendingAck(this,()=>doMarketAcceptNpc())">${escHtml(t("market.acceptNpc"))}</button>
  </div>`;
  }
  if(sug&&sug.label){
    h+=`<div class="hint market-suggestion-hint" data-testid="market-suggestion">${escHtml(resolveLabel(sug)||sug.label)}</div>`;
  }
  if(!offers.length){
    const npc=sug&&sug.npc_give?`<div class="market-starter-card" data-testid="market-starter-card">
      <div class="market-starter-portrait" aria-hidden="true">🧙</div>
      <div class="task-title">${escHtml(t("market.starterTitle"))}</div>
      <div class="hint">${escHtml(t("market.starterHint"))}</div>
      <div class="hint">${formatOfferResources(sug.npc_give||{})} → ${formatOfferResources(sug.npc_want||{})}</div>
    </div>`:`<div class="empty">${escHtml(t("market.empty"))}</div>`;
    h+=npc;
  } else {
    offers.slice(0,20).forEach(o=>{
      const oid=String(o.offer_id||o.id||"");
      const give=o.give||o.offer||{};
      const want=o.get||o.price||o.want||{};
      // CONTRACT-9c (2026-07-17, iter-3): the server's offer field is
      // creator_id — seller_id/player_id never matched, so the player's OWN
      // offer rendered a dead "Accept" that died with
      // cannot_accept_own_offer (raw code in the toast).
      const mine=String(o.creator_id||o.seller_id||o.player_id||"")===String(pid());
      // R15 BLOK E (2026-07-16, owner playtest): raw offer_id like
      // "m_000001" was leaking as the offer HEADLINE — player rule:
      // no raw IDs in player copy. The trade summary IS the headline;
      // the ID moves to a data attribute for owner debug pasteback.
      const tradeSummary=`${formatOfferResources(give)} → ${formatOfferResources(want)}`;
      h+=`<div class="market-offer" data-testid="market-offer" data-offer-id="${escHtml(oid)}">
        <div><b>${tradeSummary}</b>${mine?` <span class="chip">${escHtml(t("market.yours"))}</span>`:""}</div>
        ${!mine&&oid&&marketLvl>=1?`<button type="button" class="btn sm gold" style="margin-top:6px" data-testid="market-accept-${escHtml(oid.slice(0,8))}" onclick="wrapPendingAck(this,()=>doMarketAccept('${escHtml(oid.replace(/'/g,""))}'))">${escHtml(t("market.accept"))}</button>`:""}
      </div>`;
    });
  }
  h+=`</div>`;
  return h;
}

async function openMarketModal(){
  if(typeof openGameModal!=="function") return;
  openGameModal({title:t("market.title"), bodyHtml:`<div class="boot" style="height:60px"><div class="spin"></div></div>`, testId:"market-modal"});
  const body=await renderMarketBodyHtml();
  const root=document.querySelector("#gameModalRoot [data-testid='market-modal']");
  if(root) root.innerHTML=body;
  else openGameModal({title:t("market.title"), bodyHtml:body, testId:"market-modal", wide:true});
}

async function doMarketCreateSuggested(){
  if(busyGate()) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/quick/market_create_suggested",{});
    toast(t("market.created"));
    await refresh(true);
    await openMarketModal();
  }catch(e){ toast(t("market.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doMarketAcceptNpc(){
  if(busyGate()) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/quick/market_accept_npc",{});
    toast(t("market.accepted"));
    await refresh(true);
    await openMarketModal();
  }catch(e){ toast(t("market.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function doMarketAccept(offerId){
  if(S.busy||!offerId) return; S.busy=true;
  try{
    // CONTRACT art.9 (2026-07-17): /api/game/market/accept_offer is mounted
    // on GET only (legacy) — a POST there 404s and the trade silently never
    // happens (playtester iter-2, blocks-loop finding 1). POST the
    // session-authed route instead.
    await apiPostConfirm("/api/game/market/accept",{offer_id:offerId});
    toast(t("market.accepted"));
    await refresh(true);
    await openMarketModal();
  }catch(e){ toast(t("market.err",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

async function renderMarket(){
  if(!statusHasVillage()){
    $("#view").innerHTML=`<div class="panel"><div class="empty">${escHtml(t("common.needVillageFirst"))}</div></div>`;
    return;
  }
  $("#view").innerHTML=`<div class="panel"><div class="boot" style="height:120px"><div class="spin"></div></div></div>`;
  const body=await renderMarketBodyHtml();
  const root=el("div");
  const p=el("div","panel market-panel typo-premium");
  p.dataset.testid="market-panel";
  p.innerHTML=`<div class="panelhead"><h2>${t("market.title")}</h2></div>${body}`;
  root.appendChild(p);
  $("#view").innerHTML="";
  $("#view").appendChild(root);
}

window.openMarketModal=openMarketModal;
window.renderMarket=renderMarket;
window.doMarketCreateSuggested=doMarketCreateSuggested;
window.doMarketAcceptNpc=doMarketAcceptNpc;
window.doMarketAccept=doMarketAccept;
