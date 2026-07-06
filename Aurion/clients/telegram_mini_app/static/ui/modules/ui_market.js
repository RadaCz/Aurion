// UI Market Module: market list/accept/create offers
// KROK 17.2: Market UI minimum

// Market sub-modes:
//  - resources: classic offerbook (wood/clay/iron/food)
//  - items: UI-only "Item Bazaar" preview (no onchain/NFT plumbing in Open Beta)
window.__ui_market_getMode = function(){
  try {
    const m = String(window.__ui_market_mode || '').trim();
    return m || 'resources';
  } catch (e) {
    return 'resources';
  }
};

function __ui_market_isDevOn(){
  try {
    return !!(document.body && document.body.classList && document.body.classList.contains('devOn'));
  } catch (e) {
    return false;
  }
}

function __ui_market_renderOffers(r){
  const out = window.__AURION_$("marketOut");
  if (!out) return;
  if (!r || r.status !== 200 || !r.data || !Array.isArray(r.data.offers)) {
    out.innerHTML = `<div class="muted">(market unavailable)</div>`;
    return;
  }
  const offers = r.data.offers;
  if (!offers.length) {
    out.innerHTML = `<div class="muted">No offers yet.</div>`;
    return;
  }
  function fmtSide(side){
    try {
      const ks = Object.keys(side||{}).map(String).sort();
      if (!ks.length) return '(none)';
      return ks.map(k => `${escapeHtml(k)}: ${_fmt(side[k])}`).join(', ');
    } catch (e) {
      return '(?)';
    }
  }
  let html = '';
  html += `<div class="small" style="opacity:.85; margin-bottom:6px;">Offers</div>`;
  html += `<table style="width:100%; border-collapse:collapse;">
    <tr>
      <th style="text-align:left; padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.12);">give</th>
      <th style="text-align:left; padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.12);">get</th>
      <th style="text-align:left; padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.12);">status</th>
    </tr>`;
  for (const o of offers.slice(0, 50)) {
    const give = fmtSide(o.give);
    const get = fmtSide(o.get);
    const st = escapeHtml(String(o.status||''));
    html += `<tr>
      <td style="padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.06);">${give}</td>
      <td style="padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.06);">${get}</td>
      <td style="padding:6px 4px; border-bottom:1px solid rgba(255,255,255,.06);">${st}</td>
    </tr>`;
  }
  html += `</table>`;
  out.innerHTML = html;
}

function _renderItemBazaar(){
  try {
    const d = (window.__lastStatus && typeof window.__lastStatus === 'object') ? window.__lastStatus : {};
    const unitgear = (d.unitgear_owned && typeof d.unitgear_owned === 'object') ? d.unitgear_owned : {};
    const invF = (d.items_fungible && typeof d.items_fungible === 'object') ? d.items_fungible : {};
    const shards = (d.salvage_shards && typeof d.salvage_shards === 'object') ? d.salvage_shards : {};

    const ugKs = Object.keys(unitgear).map(String).sort();
    const bpKs = Object.keys(invF).filter(k => String(k).startsWith('bp/')).map(String).sort();
    const shKs = Object.keys(shards).map(String).sort();

    let html = `<div class="small" style="opacity:.9;"><b>Item Bazaar</b> (Open Beta: preview)</div>`;
    html += `<div class="small" style="opacity:.75; margin-top:4px;">This will later connect to P2P/NFT trading. For now it shows what you can craft/equip.</div>`;

    // Unitgear
    html += `<div class="small" style="margin-top:10px;"><b>Unit gear</b> (equip villagers → units)</div>`;
    if (!ugKs.length) html += `<div class="small" style="opacity:.75;">(none yet)</div>`;
    else {
      html += `<div style="margin-top:4px;">`;
      for (const k of ugKs.slice(0, 60)) {
        const q = Number(unitgear[k]||0);
        html += `<div class="small">${escapeHtml(String(k).replace('unitgear/',''))} ×${_fmt(q)}</div>`;
      }
      html += `</div>`;
    }

    // Blueprints
    html += `<div class="small" style="margin-top:10px;"><b>Blueprints</b> (drop → craft)</div>`;
    if (!bpKs.length) html += `<div class="small" style="opacity:.75;">(none yet)</div>`;
    else {
      html += `<div style="margin-top:4px;">`;
      for (const k of bpKs.slice(0, 80)) {
        const q = Number(invF[k]||0);
        html += `<div class="small">${escapeHtml(String(k).replace('bp/',''))} ×${_fmt(q)}</div>`;
      }
      html += `</div>`;
    }

    // Shards
    html += `<div class="small" style="margin-top:10px;"><b>Salvage shards</b></div>`;
    if (!shKs.length) html += `<div class="small" style="opacity:.75;">0</div>`;
    else {
      html += `<div style="margin-top:4px;">`;
      for (const k of shKs.slice(0, 60)) {
        const q = Number(shards[k]||0);
        html += `<div class="small">${escapeHtml(String(k))} ×${_fmt(q)}</div>`;
      }
      html += `</div>`;
    }

    html += `<div class="row" style="margin-top:10px; gap:6px; flex-wrap:wrap;">`;
    html += `<button data-ui-action="goVillage" data-target="armory">Armory</button>`;
    html += `<button data-ui-action="goVillage" data-target="inventory">Inventory</button>`;
    html += `</div>`;
    return html;
  } catch (e) {
    return `<div class="small" style="opacity:.75;">Item Bazaar unavailable.</div>`;
  }
}

// Load market offers
window.__ui_market_loadOffers = async function loadOffers() {
  const mode = (typeof window.__ui_market_getMode === 'function') ? window.__ui_market_getMode() : 'resources';
  if (String(mode) === 'items') {
    const out = window.__AURION_$("marketOut");
    if (out) out.innerHTML = _renderItemBazaar();
    return { status: 200, data: { mode: 'items' } };
  }
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const hasInit = !!(window.Telegram && Telegram.WebApp && Telegram.WebApp.initData);
  const url = hasInit ? `/api/game/market/list_offers` : `/api/game/market/list_offers?player_id=${encodeURIComponent(pid)}`;
  const r = await apiGet(url);
  if (__ui_market_isDevOn()) {
    const out = window.__AURION_$("marketOut");
    if (out) show("marketOut", r);
  } else {
    __ui_market_renderOffers(r);
  }
  return r;
};

// Create market offer
window.__ui_market_createOffer = async function createOffer(give, get) {
  const mode = (typeof window.__ui_market_getMode === 'function') ? window.__ui_market_getMode() : 'resources';
  if (String(mode) === 'items') {
    if (typeof uiShowBanner === 'function') uiShowBanner('info', 'Item Bazaar is preview-only in Open Beta.');
    const out = window.__AURION_$("marketOut");
    if (out) out.innerHTML = _renderItemBazaar();
    return { status: 200, data: { ok: true, preview: true } };
  }
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const req = reqId("market_create");
  const r = await apiPost("/api/game/market/create_offer", {
    player_id: pid,
    client_request_id: req,
    give: give || {},
    get: get || {}
  });
  if (__ui_market_isDevOn()) show("marketOut", r);
  
  // KROK 27: Show banner
  if (r && r.status === 200) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('ok', 'Market offer created!');
    }
  } else {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Failed to create market offer');
    }
  }
  
  await refreshAll();
  await loadOffers();
  return r;
};

// Accept offer (direct API call, not command)
window.__ui_market_acceptOffer = async function acceptOffer(offerId) {
  const mode = (typeof window.__ui_market_getMode === 'function') ? window.__ui_market_getMode() : 'resources';
  if (String(mode) === 'items') {
    if (typeof uiShowBanner === 'function') uiShowBanner('info', 'Item Bazaar is preview-only in Open Beta.');
    const out = window.__AURION_$("marketOut");
    if (out) out.innerHTML = _renderItemBazaar();
    return { status: 200, data: { ok: true, preview: true } };
  }
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  const req = reqId("market_accept");
  // Market accept is done via direct API, not command
  const r = await apiPost("/api/game/market/accept_offer", {
    player_id: pid,
    offer_id: String(offerId || "").trim(),
    client_request_id: req
  });
  if (__ui_market_isDevOn()) show("marketOut", r);
  
  // KROK 32: Show banner
  if (r && r.status === 200) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('ok', 'Offer accepted!');
    }
  } else {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('error', 'Failed to accept offer');
    }
  }
  
  await refreshAll();
  await loadOffers();
  return r;
};

// KROK 32: Accept best offer (1 click)
window.__ui_market_acceptBestOffer = async function acceptBestOffer() {
  const r = await loadOffers();
  if (!r || r.status !== 200 || !r.data || !r.data.offers || !Array.isArray(r.data.offers) || r.data.offers.length === 0) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('warn', 'No offers available');
    }
    return null;
  }
  
  // Get first open offer
  const bestOffer = r.data.offers.find(o => o.status === 'OPEN');
  if (!bestOffer) {
    if (typeof uiShowBanner === 'function') {
      uiShowBanner('warn', 'No open offers');
    }
    return null;
  }
  
  return await acceptOffer(bestOffer.offer_id || bestOffer.id);
};

// KROK 26: Unified refresh entrypoint
window.__ui_market_refresh = async function refreshMarket(status) {
  return await loadOffers();
};

// Local UI wiring for Item Bazaar preview buttons (no inline onclick).
try {
  document.addEventListener('click', function(ev){
    const el = ev && ev.target ? ev.target.closest('[data-ui-action]') : null;
    if (!el) return;
    const act = String(el.getAttribute('data-ui-action') || '');
    if (act !== 'goVillage') return;
    const tgt = String(el.getAttribute('data-target') || '');
    if (tgt === 'armory') {
      if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('armoryBox');
      return;
    }
    if (tgt === 'inventory') {
      if (typeof window.__ui_map_openSection === 'function') window.__ui_map_openSection('inventoryBox');
      return;
    }
  }, true);
} catch (e) {}
