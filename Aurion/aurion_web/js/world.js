"use strict";
/* ---------------- MAP ---------------- */
const MAP_FETCH_TIMEOUT_MS = 8000;
const MAP_FIRST_PAINT_TIMEOUT_MS = 1200;
const MAP_RADIUS_DEFAULT = 6;
if(!S.mapFilters) S.mapFilters={all:true,enemies:false,oasis:false,npc:false,owned:false,fog:false,dungeon:false};

function mapFilterCount(k){
  // Per-category tile count from the SAME source the map paints (S.map.tiles).
  // "mine" mirrors the paint loop: occupied_by === my village_id.
  const tiles=(S.map&&Array.isArray(S.map.tiles))?S.map.tiles:[];
  const myVid=(S.sess&&S.sess.village_id)||null;
  const isMine=t=>!!(t&&t.occupied_by&&myVid&&t.occupied_by===myVid);
  let n=0;
  for(const t of tiles){
    if(!t) continue;
    let hit=false;
    switch(k){
      case "all": hit=true; break;
      case "enemies": hit=!!(t.occupied_by&&!isMine(t)); break;
      case "owned": hit=isMine(t); break;
      // Classify through the SAME predicates the glyph paints with (poiKind /
      // isDungeonTile read poi.type||poi.kind). Reading poi.type alone counted a
      // kind-only dungeon as 0 while its glyph showed ("Dungeon 0" over 8 visible),
      // and "npc" counted every POI — dungeons and oases included.
      case "npc": hit=!!(t.poi&&poiKind(t.poi)==="camp"); break;
      case "dungeon": hit=!!(t.dungeon_tier||isDungeonTile(t)); break;
      case "oasis": hit=(typeof isOasisTile==="function")?isOasisTile(t):false; break;
      case "fog": hit=!!t.fog; break;
    }
    if(hit) n++;
  }
  return n;
}
function renderMapFilterBar(){
  const bar=el("div","map-filter-bar");
  bar.dataset.testid="map-filter-bar";
  const defs=[
    {k:"all",label:t("map.filterAll")},
    {k:"enemies",label:t("map.filterEnemies")},
    {k:"owned",label:t("map.filterOwned")},
    {k:"npc",label:t("map.filterNpc")},
    {k:"dungeon",label:t("map.filterDungeon")},
    {k:"oasis",label:t("map.filterOasis")},
    {k:"fog",label:t("map.filterFog")}
  ];
  defs.forEach(d=>{
    const btn=el("button","map-filter-btn"+(S.mapFilters[d.k]?" on":""));
    btn.type="button";
    btn.dataset.filter=d.k;
    btn.dataset.testid="map-filter-"+d.k;
    const cnt=mapFilterCount(d.k);
    btn.innerHTML=`<span class="map-filter-label">${escHtml(d.label)}</span><span class="map-filter-count" data-testid="map-filter-count-${d.k}">${cnt}</span>`;
    btn.onclick=()=>{
      if(d.k==="all"){ S.mapFilters={all:true,enemies:false,oasis:false,npc:false,owned:false,fog:false,dungeon:false}; }
      else { S.mapFilters.all=false; S.mapFilters[d.k]=!S.mapFilters[d.k]; if(!Object.keys(S.mapFilters).some(k=>k!=="all"&&S.mapFilters[k])) S.mapFilters.all=true; }
      renderMap();
    };
    bar.appendChild(btn);
  });
  if(typeof openFarmListModal==="function"){
    const farmBtn=el("button","map-filter-btn map-farm-list-btn");
    farmBtn.type="button";
    farmBtn.dataset.testid="map-open-farm-list";
    farmBtn.textContent="🎯 "+t("farmList.title");
    farmBtn.onclick=()=>openFarmListModal();
    bar.appendChild(farmBtn);
  }
  return bar;
}

function tileMatchesMapFilter(tile, mine){
  if(S.mapFilters.all) return true;
  if(S.mapFilters.enemies&&tile&&tile.occupied_by&&!mine) return true;
  if(S.mapFilters.owned&&mine) return true;
  if(S.mapFilters.oasis&&tile&&isOasisTile(tile)) return true;
  if(S.mapFilters.npc&&tile&&tile.poi&&poiKind(tile.poi)==="camp") return true;
  if(S.mapFilters.dungeon&&tile&&(tile.dungeon_tier||isDungeonTile(tile))) return true;
  if(S.mapFilters.fog&&tile&&tile.fog) return true;
  return false;
}

function renderMapMarchLinesSvg(tiles,minx,miny,cols,rows){
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("class","map-march-lines");
  svg.dataset.testid="map-march-lines";
  svg.setAttribute("viewBox","0 0 "+cols+" "+rows);
  svg.setAttribute("preserveAspectRatio","none");
  const home=(S.status&&S.status.village)||{};
  const hx=Number(home.x||0), hy=Number(home.y||0);
  const hxN=hx-minx+0.5, hyN=hy-miny+0.5;
  (typeof activeTravels==="function"?activeTravels():[]).forEach(tr=>{
    const tx=Number(tr.to_x), ty=Number(tr.to_y);
    const fx=Number(tr.from_x), fy=Number(tr.from_y);
    const x1=fx-minx+0.5, y1=fy-miny+0.5, x2=tx-minx+0.5, y2=ty-miny+0.5;
    const line=document.createElementNS("http://www.w3.org/2000/svg","line");
    line.setAttribute("x1",String(x1)); line.setAttribute("y1",String(y1));
    line.setAttribute("x2",String(x2)); line.setAttribute("y2",String(y2));
    line.setAttribute("stroke","rgba(232,192,96,.55)"); line.setAttribute("stroke-width","0.08");
    line.setAttribute("stroke-dasharray","0.15 0.1");
    line.classList.add("march-line-anim");
    svg.appendChild(line);
    const mx=(x1+x2)/2, my=(y1+y2)/2;
    const dot=document.createElementNS("http://www.w3.org/2000/svg","circle");
    dot.setAttribute("cx",String(mx)); dot.setAttribute("cy",String(my));
    dot.setAttribute("r","0.12"); dot.setAttribute("fill","rgba(255,206,92,.9)");
    dot.classList.add("march-line-dot");
    svg.appendChild(dot);
  });
  return svg;
}

function formatMapCoords(x,y){
  return t("map.coordsPipe",{x:Number(x),y:Number(y)});
}
function villageClusterMiniSvg(kind){
  if(kind==="home"){
    // M11 — home silhouette: house + raised flag pennant (distinct, non-gold).
    return `<svg class="cluster-svg" viewBox="0 0 20 20" xmlns="http://www.w3.org/2000/svg"><ellipse cx="10" cy="17.5" rx="7" ry="1.8" fill="rgba(0,0,0,.35)"/><line x1="14.5" y1="3" x2="14.5" y2="11" stroke="#3a2810" stroke-width="1"/><polygon points="14.5,3.2 19,5 14.5,6.8" fill="#4aa3d8" stroke="#20516c" stroke-width=".6"/><rect x="4" y="10" width="11" height="7.5" fill="#c49860" stroke="#3a2810" stroke-width=".9"/><polygon points="3,10 16,10 9.5,4.5" fill="#d4ab63" stroke="#3a2810" stroke-width=".9"/><rect x="7.5" y="12.5" width="4" height="5" fill="#5a3820"/></svg>`;
  }
  // M11 — enemy silhouette: house + shield crest.
  return `<svg class="cluster-svg" viewBox="0 0 20 20" xmlns="http://www.w3.org/2000/svg"><ellipse cx="10" cy="17.5" rx="7" ry="1.8" fill="rgba(0,0,0,.35)"/><rect x="4" y="10" width="11" height="7.5" fill="#a05050" stroke="#3a1010" stroke-width=".9"/><polygon points="3,10 16,10 9.5,4.5" fill="#c06060" stroke="#3a1010" stroke-width=".9"/><path d="M9.5 5.5 L14 7 L14 11 Q14 14 9.5 15.5 Q5 14 5 11 L5 7 Z" fill="#e8dcc0" stroke="#3a1010" stroke-width=".8"/><path d="M9.5 6 L9.5 15" stroke="#a03030" stroke-width=".9"/><path d="M5.4 9.5 L13.6 9.5" stroke="#a03030" stroke-width=".9"/></svg>`;
}
function poiSilhouetteSvg(poi){
  // M11 — POI silhouettes (no big emoji): tent+weapons (camp), stone arch (dungeon),
  // tree/spring (oasis), gem (mine). Rendered inside the .map-poi-glyph plate.
  const kind=poiKind(poi);
  if(kind==="camp"){
    return `<svg class="poi-svg" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><line x1="5" y1="18" x2="10" y2="6" stroke="#e8dcc0" stroke-width="1.4"/><line x1="19" y1="18" x2="14" y2="6" stroke="#e8dcc0" stroke-width="1.4"/><polygon points="12,7 4.5,18 19.5,18" fill="#7a4a2a" stroke="#e8dcc0" stroke-width="1"/><path d="M12 10 L12 18" stroke="#2a1a10" stroke-width="1.2"/></svg>`;
  }
  if(kind==="dungeon"){
    return `<svg class="poi-svg" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="M6 20 L6 11 Q6 4 12 4 Q18 4 18 11 L18 20" fill="none" stroke="#dcc8ff" stroke-width="2"/><rect x="9.5" y="12" width="5" height="8" fill="#241d30" stroke="#dcc8ff" stroke-width="1"/><rect x="5" y="19.5" width="14" height="2.2" fill="#493a5c" stroke="#dcc8ff" stroke-width=".7"/></svg>`;
  }
  if(kind==="oasis"){
    return `<svg class="poi-svg" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><ellipse cx="12" cy="20" rx="8" ry="2.4" fill="#2f6ea0"/><path d="M12 20 L12 11" stroke="#6a4a24" stroke-width="1.6"/><path d="M12 12 Q5 9 4 5 Q10 6 12 11 Q14 6 20 5 Q19 9 12 12" fill="#5fbf5a" stroke="#2f7a2f" stroke-width=".8"/></svg>`;
  }
  if(kind==="mine"){
    return `<svg class="poi-svg" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><polygon points="12,4 20,10 12,21 4,10" fill="#8fd8ef" stroke="#2f5666" stroke-width="1.2"/><path d="M4 10 L20 10 M12,4 L9,10 L12,21 M12,4 L15,10" stroke="#2f5666" stroke-width=".8" fill="none"/></svg>`;
  }
  return `<svg class="poi-svg" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><circle cx="12" cy="12" r="8" fill="none" stroke="#e8dcc0" stroke-width="2"/><text x="12" y="17" text-anchor="middle" font-size="12" fill="#e8dcc0" font-weight="900">?</text></svg>`;
}
function isOasisTile(tile){
  if(!tile||!tile.poi) return false;
  const typ=String(tile.poi.type||tile.poi.kind||"").toLowerCase();
  return typ.includes("oasis")||typ.includes("bonus")||!!tile.poi.bonus_resource;
}
// Shared map legend — terrain types + target types (my/enemy/NPC/dungeon/oasis/fog)
// in the faction vocabulary (Track A: mine=blue, enemy=crimson). Shown in both the
// fullscreen and the panelled map so types read at a glance.
function renderMapLegend(){
  const legend=el("div","legend map-type-legend");
  legend.dataset.testid="map-legend";
  Object.entries(TERR).filter(([k])=>["plains","forest","mountains","lake","hills","desert"].includes(k))
    .forEach(([k])=>legend.appendChild(el("span",null,`<span class="sw" style="background:${TERR[k].c}"></span>${terrLabel(k)}`)));
  legend.appendChild(el("span",null,`<span class="sw oasis-sw"></span>${t("map.oasis")}`));
  legend.appendChild(el("span",null,`<span class="sw legend-sw-mine"></span>${t("map.legendYou")}`));
  legend.appendChild(el("span",null,`<span class="sw enemy-shield-sw"></span>${t("map.legendEnemy")}`));
  legend.appendChild(el("span",null,`<span class="sw legend-sw-npc"></span>${t("map.legendNpc")}`));
  legend.appendChild(el("span",null,`<span class="sw legend-sw-dungeon"></span>${t("map.legendDungeon")}`));
  legend.appendChild(el("span",null,`<span class="sw" style="background:repeating-linear-gradient(135deg,#1a2040,#0a0c18 4px 8px);border:1px solid var(--line)"></span>${t("map.legendFog")}`));
  return legend;
}
window.renderMapLegend=renderMapLegend;
function renderMapCoordRulers(minx,maxx,miny,maxy){
  const wrap=el("div","map-coord-rulers");
  wrap.dataset.testid="map-coord-ruler";
  const top=el("div","map-ruler map-ruler-top");
  for(let x=minx;x<=maxx;x++) top.appendChild(el("span","map-ruler-tick",String(x)));
  const left=el("div","map-ruler map-ruler-left");
  for(let y=miny;y<=maxy;y++) left.appendChild(el("span","map-ruler-tick",String(y)));
  wrap.appendChild(top); wrap.appendChild(left);
  return wrap;
}
function renderMapMinimap(tiles,byxy,minx,maxx,miny,maxy){
  const mm=el("div","map-minimap");
  mm.dataset.testid="map-minimap";
  mm.appendChild(el("div","map-minimap-label",t("map.minimap")));
  const canvas=el("div","map-minimap-canvas");
  const cols=(maxx-minx+1)||1, rows=(maxy-miny+1)||1;
  const scale=Math.min(1,72/Math.max(cols,rows));
  canvas.style.width=Math.round(cols*scale)+"px";
  canvas.style.height=Math.round(rows*scale)+"px";
  tiles.forEach(tile=>{
    if(tile.unknown||String(tile.type||"").toLowerCase()==="unknown") return;
    const dot=el("span","map-minimap-dot");
    dot.style.left=Math.round((tile.x-minx)*scale)+"px";
    dot.style.top=Math.round((tile.y-miny)*scale)+"px";
    const mine=tile.occupied_by&&S.sess&&tile.occupied_by===S.sess.village_id;
    if(mine) dot.classList.add("player");
    canvas.appendChild(dot);
  });
  mm.appendChild(canvas);
  return mm;
}
function centerMapOnTile(x,y){
  S.mapCenter={x:Number(x),y:Number(y)};
  if(S.tab==="map") renderMap();
  else switchTab("map");
}
function centerMapOnGuide(){
  const rec=recommendedMapTarget();
  if(rec&&rec.tile) centerMapOnTile(rec.tile.x, rec.tile.y);
}
function mapPrimaryGuide(){
  return ((S.status&&S.status.map_guidance)||{}).recommended_target||null;
}
function recommendedMapTarget(){
  const deck=typeof sortDeckForSession==="function"?sortDeckForSession((S.status&&S.status.target_deck)||[]):((S.status&&S.status.target_deck)||[]);
  const top=deck[0];
  if(top&&top.tile&&top.tile.x!=null&&top.tile.y!=null){
    return {source:"deck",target:top,tile:top.tile,action_kind:String(top.action_kind||"scout")};
  }
  const guide=mapPrimaryGuide();
  if(guide&&guide.tile&&guide.tile.x!=null&&guide.tile.y!=null){
    return {source:"guide",target:guide,tile:guide.tile,action_kind:String(guide.action_kind||guide.kind||"scout")};
  }
  return null;
}
function ensureMapCenteredOnMission(){
  if(S._mapUserPanned) return;
  const rec=recommendedMapTarget();
  if(!rec||!rec.tile) return;
  const pf=(S.status&&S.status.player_flow)||{};
  const firstCombatDone=!!((pf.quest_rail||{}).first_combat_done);
  if(!firstCombatDone||!hasCompletedRaid()||isEarlyActionPhase()){
    S.mapCenter={x:Number(rec.tile.x),y:Number(rec.tile.y)};
  }
}
function renderMapThreatBanner(){
  // A clear ⚠ warning on the map when a hostile strike is inbound on our village.
  const travels=(typeof activeTravels==="function")?activeTravels():((S.status&&S.status.travels)||[]);
  const hostile=(travels||[]).filter(tr=>typeof isHostileTravel==="function"&&isHostileTravel(tr));
  if(!hostile.length) return null;
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  let soon=hostile[0], best=Infinity;
  hostile.forEach(tr=>{ const at=Number(tr.execute_tick||tr.arrive_tick||0); const eta=Math.max(0,at-tick); if(eta<best){best=eta;soon=tr;} });
  const fx=Number(soon.from_x), fy=Number(soon.from_y);
  const banner=el("div","map-threat-banner");
  banner.dataset.testid="map-threat-banner";
  banner.innerHTML=`<div class="map-threat-text"><b>${escHtml(t("threat.mapBanner",{n:best}))}</b><span class="hint">${escHtml(t("threat.fromCoords",{x:fx,y:fy}))}</span></div>`;
  return banner;
}
function renderMapMissionBanner(){
  const rec=recommendedMapTarget();
  if(!rec||!rec.tile) return null;
  const pf=(S.status&&S.status.player_flow)||{};
  if((pf.quest_rail||{}).first_combat_done) return null;
  const ak=String(rec.action_kind||"").toLowerCase();
  const tx=Number(rec.tile.x), ty=Number(rec.tile.y);
  const threatName=String((rec.target&&rec.target.threat_name)||"").trim();
  const headline=threatName||(rec.target&&(resolveDeckHeadline(rec.target)||resolveLabel(rec.target)||rec.target.headline));
  // Honest guidance: an already-scouted camp that outmatches you needs TRAINING,
  // not another scout ("scout to reveal" on a revealed camp was a lie).
  const outmatched=String((rec.target&&rec.target.action_reason)||"")==="outmatched"&&!!(rec.target&&rec.target.known);
  const needN=Number((rec.target&&rec.target.militia_needed)||0);
  // Same honesty rule as the outmatched branch: recommending a scout with
  // zero scouts at home walks the player into a no_scouts rejection.
  const noScouts=ak!=="raid"&&!outmatched
    &&Math.floor(Number(((S.status&&S.status.troops)||{}).scout)||0)<=0;
  const lead=outmatched
    ?(needN>0
      ?t("map.missionOutmatchedNeed",{name:threatName||t("map.target"),coords:formatMapCoords(tx,ty),need:needN})
      :t("map.missionOutmatched",{name:threatName||t("map.target"),coords:formatMapCoords(tx,ty)}))
    :(ak==="raid"?t("map.missionRaid",{coords:formatMapCoords(tx,ty)})
      :(noScouts?t("map.missionNeedScouts",{coords:formatMapCoords(tx,ty)})
        :t("map.missionScout",{coords:formatMapCoords(tx,ty)})));
  const act=typeof deckFlowAction==="function"?deckFlowAction(rec.target):null;
  const banner=el("div","map-mission-banner"+(isTravianShell()?" compact-mission":""));
  banner.dataset.testid="map-mission-banner";
  banner.innerHTML=`<div class="map-mission-text"><b>${escHtml(headline||lead)}</b><span class="hint">${escHtml(lead)}</span></div>`;
  if(outmatched){
    const btn=el("button","btn gold sm");
    btn.type="button";
    btn.dataset.testid="map-mission-train-cta";
    btn.textContent=t("map.missionTrainCta")+" →";
    btn.onclick=()=>switchTab("army");
    banner.appendChild(btn);
  } else if(noScouts){
    // Army tab handles both states coherently (barracks locked -> build path).
    const btn=el("button","btn gold sm");
    btn.type="button";
    btn.dataset.testid="map-mission-train-scout-cta";
    btn.textContent=t("map.missionTrainScoutCta")+" →";
    btn.onclick=()=>switchTab("army");
    banner.appendChild(btn);
  } else if(act){
    const btn=el("button","btn gold sm");
    btn.type="button";
    btn.dataset.testid="map-mission-cta";
    btn.textContent=(ak==="raid"?t("army.raid"):t("army.scout"))+" →";
    btn.onclick=()=>{
      if(ak==="raid"&&typeof interceptRaidFlowAction==="function"&&interceptRaidFlowAction(act)) return;
      if(typeof doFlowAction==="function") doFlowAction(act);
    };
    banner.appendChild(btn);
  }
  const jump=el("button","btn sm");
  jump.type="button";
  jump.textContent=t("map.missionJump");
  jump.onclick=()=>centerMapOnTile(tx,ty);
  banner.appendChild(jump);
  return banner;
}
function tileAtCoords(x,y){
  const tiles=(S.map&&S.map.tiles)||[];
  return tiles.find(t=>Number(t.x)===Number(x)&&Number(t.y)===Number(y))||null;
}
function isDungeonTile(tile){
  return !!(tile&&tile.poi&&String(tile.poi.type||tile.poi.kind||"").toLowerCase().includes("dungeon"));
}
function formatMarchSummary(tr){
  const eta=travelEtaTicks(tr);
  const fx=Number(tr.from_x), fy=Number(tr.from_y);
  const tx=Number(tr.to_x), ty=Number(tr.to_y);
  return `${travelMissionLabel(tr)} (${fx},${fy})→(${tx},${ty}) · ${t("common.ticks",{n:eta||"?"})}`;
}

function renderMapSkeleton(){
  const root=el("div","map-scene-full map-skeleton-scene");
  root.dataset.testid="map-skeleton";
  const title=el("div","map-skeleton-title");
  title.textContent=t("map.loading");
  const grid=el("div","map-skeleton-grid");
  for(let i=0;i<49;i++) grid.appendChild(el("div","map-skeleton-tile"));
  root.appendChild(title);
  root.appendChild(grid);
  $("#view").innerHTML="";
  $("#view").appendChild(root);
}

function renderMapPanelState(kind, msg){
  const retryBtn=`<button class="btn gold" style="margin-top:12px" data-testid="map-retry" onclick="renderMap()">${t("map.retry")}</button>`;
  const wrapCls=isTravianShell()?"map-scene-full":"panel";
  if(kind==="loading"){
    $("#view").innerHTML=`<div class="${wrapCls}"><div class="boot" style="height:200px"><div class="spin"></div><div style="text-align:center;margin-top:12px;color:var(--ink2)">${t("map.loading")}</div></div></div>`;
    return;
  }
  if(kind==="error"){
    $("#view").innerHTML=`<div class="${wrapCls}"><div class="empty">${escHtml(msg||t("map.error"))}<br><br>${retryBtn}</div></div>`;
    return;
  }
  if(kind==="empty"){
    $("#view").innerHTML=`<div class="${wrapCls}"><div class="empty">${t("map.empty")}<br><br>${retryBtn}</div></div>`;
  }
}

async function fetchUiWorldWithTimeout(ms){
  const ctrl=new AbortController();
  const timer=setTimeout(()=>ctrl.abort(), ms||MAP_FETCH_TIMEOUT_MS);
  try{
    const u=API+"/api/game/ui/world?player_id="+encodeURIComponent(pid());
    const r=await fetch(u,{headers:hdr(),cache:"no-store",signal:ctrl.signal});
    const txt=await r.text();
    if(!r.ok) throw new Error("GET /api/game/ui/world "+r.status+(txt?(": "+txt.trim().slice(0,80)):""));
    return JSON.parse(txt);
  }finally{ clearTimeout(timer); }
}

function mapViewRadius(){
  if(typeof isTravianShell!=="function"||!isTravianShell()) return MAP_RADIUS_DEFAULT;
  // Adaptive so tiles stay readable + tappable AND the whole grid fits the viewport width:
  // mobile<=720 -> 3 (7x7, tiles ~46-52px), tablet<=1024 -> 4-5, desktop -> 6 (13x13).
  const w=window.innerWidth||1280;
  if(w<=720) return 3;
  if(w<=900) return 4;
  if(w<=1024) return 5;
  return MAP_RADIUS_DEFAULT;
}
function renderMapSeasonPressureStrip(){
  const qr=((S.status&&S.status.player_flow)||{}).quest_rail||(S.status&&S.status.quest_rail)||{};
  if(!qr.first_combat_done) return null;
  // Phase E gate: season pressure strip is season/alliance content — hidden under VS1.
  if(typeof vsUiHidden==="function"&&(vsUiHidden("season")||vsUiHidden("alliance_season_surface"))) return null;
  const ss=(S.status&&S.status.alliance_season_surface)||{};
  const mg=(S.status&&S.status.map_guidance)||{};
  const danger=String(mg.danger_level||mg.pressure||"").trim();
  const left=Math.floor(Number(ss.ticks_left||0));
  const claim=(S.status&&S.status.claim_suggestion)||null;
  const tilesOwned=claim&&claim.tiles_owned!=null?Number(claim.tiles_owned):null;
  if(!left&&!danger&&!ss.season_id&&tilesOwned==null) return null;
  const strip=el("div","map-season-pressure");
  strip.dataset.testid="map-season-pressure";
  const parts=[];
  if(ss.season_id) parts.push(t("season.id",{id:ss.season_id}));
  if(left>0) parts.push(t("season.ticksLeft",{n:left}));
  if(danger) parts.push(t("map.seasonDanger",{level:danger}));
  if(tilesOwned!=null) parts.push(t("map.tilesOwned",{n:tilesOwned}));
  strip.innerHTML=`<span class="map-season-icon" aria-hidden="true">🏆</span><span>${escHtml(parts.join(" · ")||t("map.seasonPressure"))}</span>`;
  return strip;
}

async function renderMap(){
  if(!statusHasVillage()){
    const root=el("div"); const p=el("div","panel");
    p.appendChild(el("div","panelhead",`<h2>${t("map.title")}</h2><span class="hint">${t("common.locked")}</span>`));
    p.appendChild(el("div","lead",t("map.lockedLead")));
    const b=el("button","btn gold",t("common.startVillage"));
    b.onclick=()=>restartSessionFromUi();
    p.appendChild(b); root.appendChild(p);
    $("#view").innerHTML=""; $("#view").appendChild(root);
    return;
  }
  const hadCache=!!(S.map&&S.map.tiles&&S.map.tiles.length);
  const mapFetchStart=typeof performance!=="undefined"?performance.now():0;
  if(hadCache){
    paintMapFromData(S.map, S.uiWorld||null, {refreshing:true});
  }else{
    renderMapSkeleton();
  }
  let d=null;
  let uiWorld=null;
  try{
    const r=mapViewRadius();
    const mapReq=fetch(API+"/api/game/map?cx="+S.mapCenter.x+"&cy="+S.mapCenter.y+"&r="+r+"&player_id="+encodeURIComponent(pid()),{headers:hdr(),cache:"no-store"});
    const mapTimer=new Promise((_,rej)=>setTimeout(()=>rej(new Error("timeout")), MAP_FETCH_TIMEOUT_MS));
    d=await Promise.race([mapReq.then(async r=>{
      const txt=await r.text();
      if(!r.ok) throw new Error("GET /api/game/map "+r.status);
      return JSON.parse(txt);
    }), mapTimer]);
    S.map=d;
    // CONTRACT art.3 / TCF "map is never a blank spinner" (2026-07-18, playtest F3):
    // /api/game/map carries the tiles (measured 115 ms); /api/game/ui/world is an
    // OVERLAY enrichment (measured 2208 ms). Awaiting it before the first paint kept
    // the "Loading map…" skeleton up for the whole round-trip. Paint what we already
    // have, then enrich — the cached path above already paints with a null uiWorld,
    // so this shape is supported.
    if(typeof performance!=="undefined") S._mapFirstPaintMs=Math.round(performance.now()-mapFetchStart);
    ensureMapCenteredOnMission();
    paintMapFromData(d, S.uiWorld||null, {refreshing:false});
    if(statusHasVillage()){
      try{ uiWorld=await fetchUiWorldWithTimeout(MAP_FETCH_TIMEOUT_MS); }catch(_e){ uiWorld=null; }
    }
    if(uiWorld){
      S.uiWorld=uiWorld;
      ensureMapCenteredOnMission();
      paintMapFromData(d, uiWorld, {refreshing:false});
    }
  }
  catch(e){
    if(hadCache) paintMapFromData(S.map, S.uiWorld||null, {refreshing:false, stale:true});
    else renderMapPanelState("error", t("map.unavailable",{msg:e.message}));
    return;
  }
}
function paintMapFromData(d, uiWorld, opts){
  const o=opts||{};
  const tiles=d.tiles||[];
  if(!tiles.length){
    if(!o.stale) renderMapPanelState("empty");
    return;
  }
  let minx=99,maxx=-99,miny=99,maxy=-99;
  tiles.forEach(tile=>{minx=Math.min(minx,tile.x);maxx=Math.max(maxx,tile.x);miny=Math.min(miny,tile.y);maxy=Math.max(maxy,tile.y);});
  const cols=(maxx-minx+1)||1;
  const byxy={}; tiles.forEach(tile=>byxy[tile.x+","+tile.y]=tile);
  const guide=mapPrimaryGuide();
  const missionRec=recommendedMapTarget();
  // M4 — exactly ONE recommended tile, deterministic: active mission -> else primary guide
  // -> else first target-deck entry -> else none. Deck tiles get a quiet marker, NOT the
  // gold pulse, so there are never several competing gold tiles.
  const _recSrc = (missionRec&&missionRec.tile) ? missionRec
                 : (guide&&guide.tile) ? guide
                 : (((S.status&&S.status.target_deck)||[]).find(e=>e&&e.tile)||null);
  const recKey = (_recSrc&&_recSrc.tile) ? (Number(_recSrc.tile.x)+","+Number(_recSrc.tile.y)) : null;
  const recActKind = String((_recSrc&&(_recSrc.action_kind||_recSrc.kind))||"").toLowerCase();
  const deckByCoord={};
  (((S.status&&S.status.target_deck)||[])).forEach(entry=>{
    if(!entry||!entry.tile) return;
    deckByCoord[Number(entry.tile.x)+","+Number(entry.tile.y)]=entry;
  });
  const claimSugg=(S.status&&S.status.claim_suggestion)||null;
  const fullscreen=isTravianShell();

  const root=el("div",fullscreen?"map-scene-full":"map-scene");
  const p=fullscreen?null:el("div","panel map-panel");
  const host=fullscreen?root:p;
  const travels=activeTravels();
  const expTravel=(typeof travelingExpedition==="function")?travelingExpedition():null;
  if(travels.length||activeSieges().length||expTravel){
    const banner=el("div","map-march-banner");
    if(expTravel){
      const eta=Math.max(0,Number(expTravel.eta_ticks||0)||Math.max(0,Number(expTravel.arrive_tick||0)-Number((S.status&&S.status.tick)||0)));
      const chip=el("span","march-chip march-chip-pulse expedition-march-chip",`🧭 ${t("travel.expedition")} · ${t("common.ticks",{n:eta||"?"})}`);
      chip.dataset.testid="expedition-march-chip";
      banner.appendChild(chip);
    }
    travels.slice(0,4).forEach(tr=>{
      const tfig=typeof travelTroopFigurineHtml==="function"?travelTroopFigurineHtml(tr,20):travelTroopIcon(tr);
      const chip=el("span","march-chip march-chip-pulse",`${tfig} ${escHtml(formatTravelLine(tr))}`);
      chip.dataset.testid="march-chip";
      banner.appendChild(chip);
    });
    activeSieges().slice(0,2).forEach(s=>{
      const chip=el("span","march-chip siege march-chip-pulse",`${t("map.siege")} (${s.target_x},${s.target_y})`);
      chip.dataset.testid="march-chip";
      banner.appendChild(chip);
    });
    banner.classList.add("map-march-banner");
    host.appendChild(banner);
  }
  const detailZone=fullscreen?el("div","map-grid-host-full"):el("div","map-detail-zone");
  // Round 6 P1-2 (owner: "mapa není fullscreen — dej jí celou plochu, ne panel"):
  // On desktop, rails collapse by default so map fills the width. Floating
  // toggle button restores them. Persist choice in localStorage.
  if(fullscreen){
    const shellEl=$("#gameShell");
    let collapsed=true;
    try {
      const stored=localStorage.getItem("aurion.map.railsCollapsed.v1");
      if(stored==="false") collapsed=false;
    } catch(_e){}
    if(shellEl){
      shellEl.classList.toggle("map-rails-collapsed", collapsed);
    }
    const toggleBtn=el("button","btn sm map-rails-toggle");
    toggleBtn.id="mapRailsToggle";
    toggleBtn.type="button";
    toggleBtn.dataset.testid="map-rails-toggle";
    toggleBtn.setAttribute("aria-label", t("map.railsToggle") || "Toggle map rails");
    toggleBtn.title=t("map.railsToggle") || "Toggle rails";
    toggleBtn.textContent=collapsed ? "☰" : "⊞";
    toggleBtn.onclick=()=>{
      if(!shellEl) return;
      const wasCollapsed=shellEl.classList.contains("map-rails-collapsed");
      shellEl.classList.toggle("map-rails-collapsed", !wasCollapsed);
      try { localStorage.setItem("aurion.map.railsCollapsed.v1", String(!wasCollapsed)); } catch(_e){}
      toggleBtn.textContent=!wasCollapsed ? "☰" : "⊞";
    };
    detailZone.appendChild(toggleBtn);
  }
  if(!fullscreen){
    const fid=(S.status&&S.status.faction_id)||"";
    const factionHint=fid&&typeof factionEconomyHint==="function"?factionEconomyHint(fid):"";
    const factionChip=fid?`<span class="chip" data-testid="map-faction-badge" title="${escHtml(factionHint)}" aria-label="${escHtml(factionHint)}">${escHtml(factionLabel(fid))}</span>`:"";
    detailZone.appendChild(el("div","panelhead",`<h2>${t("map.title")}</h2><span class="hint">${t("map.hint")}${factionChip?(" · "+factionChip):""}</span>`));
  }
  detailZone.appendChild(renderMapFilterBar());
  const seasonStrip=renderMapSeasonPressureStrip();
  if(seasonStrip) detailZone.appendChild(seasonStrip);
  const threatBanner=renderMapThreatBanner();
  if(threatBanner) detailZone.appendChild(threatBanner);
  const missionBanner=renderMapMissionBanner();
  if(missionBanner) detailZone.appendChild(missionBanner);
  const layout=el("div","maplayout");
  const gridWrap=el("div","map-grid-wrap");
  if(!fullscreen) gridWrap.appendChild(renderMapCoordRulers(minx,maxx,miny,maxy));
  const grid=el("div","mapgrid mapgrid-iso mapgrid-pan"); grid.style.gridTemplateColumns="repeat("+cols+",minmax(0,1fr))";
  grid.dataset.testid="map-loaded";
  for(let y=miny;y<=maxy;y++)for(let x=minx;x<=maxx;x++){
    const tile=byxy[x+","+y];
    const tileEl=el("div","tile tile-bordered map-tile-iso map-tile tile-elevate");
    if(!tile){
      tileEl.classList.add("map-cell-void");
      grid.appendChild(tileEl);
      continue;
    }
    tileEl.dataset.testid="map-tile-"+tile.x+"-"+tile.y;
    const isFog = tile && (tile.unknown || String(tile.type||"").toLowerCase()==="unknown");
    const terrKey=String(tile&&(tile.type||tile.terrain_type)||"").toLowerCase().replace(/[^a-z0-9_-]/g,"");
    if(terrKey) tileEl.classList.add("terrain-"+terrKey);
    if(tile&&!isFog){
      const bioVar=Math.abs(Number(tile.x)*17+Number(tile.y)*31)%4;
      tileEl.classList.add("biome-var-"+bioVar);
      tileEl.dataset.biome=terrKey||"plain";
      if(terrKey) tileEl.classList.add("terrain-texture-"+terrKey.replace(/[^a-z0-9_-]/g,""));
      if(terrKey==="lake"||terrKey==="water") tileEl.classList.add("water-shimmer");
    }
    const terr=isFog ? {c:"",e:""} : (TERR[tile&&(tile.type||tile.terrain_type)]||{c:"#222",e:""});
    // color only — the shorthand would wipe the CSS terrain texture (material system)
    if(!isFog) tileEl.style.backgroundColor=terr.c;
    const mine = tile && tile.occupied_by && S.sess && tile.occupied_by===S.sess.village_id;
    let icon = "";
    if(isFog){ tileEl.classList.add("fog","fog-v7","fog-kingdoms"); icon=""; }
    if(tile && isOasisTile(tile)){ tileEl.classList.add("tile-oasis"); icon=""; }
    const deckHit=tile?deckByCoord[tile.x+","+tile.y]:null;
    if(mine){
      icon="";
      tileEl.classList.add("me","village-center","home-marker");
      tileEl.dataset.testid="map-tile-home";
    } else if(tile && tile.occupied_by){
      icon="";
      tileEl.classList.add("enemy","enemy-village");
      const occId=String(tile.occupied_by||"");
      if(/npc/i.test(occId)||(deckHit&&String(deckHit.kind||"")==="npc_camp")){
        tileEl.classList.add("npc-camp");
      }
    }
    if(tile && !tileMatchesMapFilter(tile,mine)) tileEl.classList.add("map-filter-dim");
    // C6.1 — territory ownership from the map projection (owner_id / owned_by_current_player /
    // claimable), distinct from village occupancy. Owned tiles get a visible territory marker.
    if(tile && tile.owned_by_current_player && !mine){
      tileEl.classList.add("map-tile-owned");
      tileEl.dataset.testid="map-tile-owned-"+tile.x+"-"+tile.y;
    } else if(tile && tile.owner_id && !mine){
      tileEl.classList.add("map-tile-owned-other");
    } else if(tile && tile.claimable && !mine){
      tileEl.classList.add("map-tile-claimable");
    }
    if(tile && tile.poi){
      icon=poiIcon(tile.poi);
      tileEl.classList.add("map-poi-tile","map-poi-"+poiKind(tile.poi));
    }
    const isRecTile = recKey && tile && (Number(tile.x)+","+Number(tile.y))===recKey && !mine;
    if(isRecTile){
      tileEl.classList.add("tile-recommended","recommended");
      tileEl.dataset.testid="map-tile-recommended";
      if(recActKind.includes("scout")) tileEl.classList.add("tile-scout-hint");
      else if(recActKind.includes("raid")) tileEl.classList.add("tile-raid-hint");
    }
    if(deckHit && !isRecTile){
      // quiet secondary marker for other deck candidates — no gold pulse
      tileEl.classList.add("map-tile-deck");
    }
    if(claimSugg&&Number(claimSugg.x)===Number(tile.x)&&Number(claimSugg.y)===Number(tile.y)){
      tileEl.classList.add("claimable");
      const cb=el("span","map-tile-badge",t("map.claimBadge"));
      tileEl.appendChild(cb);
    }
    let extra="";
    if(tile){
      const overlay=travelOverlayForTile(tile.x,tile.y);
      const siege=siegeAtTile(tile.x,tile.y);
      if(overlay){
        tileEl.classList.add("has-march");
        if(Number(overlay.travel.to_x)===tile.x&&Number(overlay.travel.to_y)===tile.y) tileEl.classList.add("march-inbound");
        else tileEl.classList.add("march-outbound");
        const eta=typeof travelEtaTicks==="function"?travelEtaTicks(overlay.travel):null;
        const etaLbl=(eta!=null&&eta>=0)?`<span class="march-eta-badge" data-testid="march-eta">${eta}</span>`:"";
        extra=`<span class="march-badge" data-testid="march-overlay">${overlay.icon}</span>${etaLbl}`;
      } else if(siege){
        tileEl.classList.add("has-siege");
        extra=`<span class="march-badge" data-testid="march-overlay">🏰</span>`;
      }
    }
    const coordLabel=tile&&!isFog?`<span class="tile-coord" data-testid="map-tile-coord">${tile.x}|${tile.y}</span>`:"";
    let tileFooter="";
    let threatBadge="";
    if(deckHit&&!isFog){
      const risk=String(deckHit.risk_band||deckHit.risk||"");
      const travel=deckHit.travel_ticks;
      const rec=String(deckHit.recommended_action||deckHit.action_kind||"");
      const loot=deckHit.loot_estimate||deckHit.possible_reward||{};
      const lootTxt=Object.entries(loot).filter(([,v])=>Number(v)>0).slice(0,2).map(([k,v])=>k+" "+v).join(" ");
      tileFooter=`<div class="map-tile-footer" data-testid="map-tile-footer">${rec?`<span>${escHtml(rec)}</span>`:""}${travel!=null?`<span> · ${travel} ${t("map.travelTicks")}</span>`:""}${risk?`<span> · ${escHtml(risk)}</span>`:""}${lootTxt?`<span> · ${escHtml(lootTxt)}</span>`:""}</div>`;
      // Named first threat: visually distinct enemy tile with its name on the map.
      const tn=String(deckHit.threat_name||"").trim();
      if(tn){
        tileEl.classList.add("tile-named-threat");
        threatBadge=`<span class="map-threat-name" data-testid="map-threat-name">🏴 ${escHtml(tn)}</span>`;
      }
    }
    const homeGlyph = mine ? `<span class="village-cluster-mini village-cluster-home village-cluster" data-testid="map-village-cluster-home" aria-hidden="true">${villageClusterMiniSvg("home")}</span>` : "";
    const enemyShield = (tile && tile.occupied_by && !mine) ? `<span class="village-cluster-mini village-cluster-enemy village-cluster" data-testid="map-village-cluster-enemy" aria-hidden="true">${villageClusterMiniSvg("enemy")}</span>` : "";
    const oasisGlyph = (tile && isOasisTile(tile) && !(tile.poi)) ? `<span class="map-poi-glyph map-poi-oasis oasis-glyph" aria-hidden="true">${poiSilhouetteSvg({type:"oasis"})}</span>` : "";
    const poiGlyph=(icon&&tile&&tile.poi)?`<span class="map-poi-glyph" aria-hidden="true">${poiSilhouetteSvg(tile.poi)}</span>`:"";
    tileEl.innerHTML = coordLabel + homeGlyph + enemyShield + oasisGlyph + poiGlyph + extra + threatBadge + tileFooter;
    if(tile){ tileEl.title=formatMapCoords(tile.x,tile.y)+" "+terrLabel(tile.type||tile.terrain_type)+(tile.resources?` · 🪵${tile.resources.wood||0} 🧱${tile.resources.clay||0} ⛏${tile.resources.iron||0} 🌾${tile.resources.crop||tile.resources.food||0}`:"");
      tileEl.onclick=()=>selectTile(tile,tileEl,grid); }
    grid.appendChild(tileEl);
  }
  gridWrap.appendChild(grid);
  if(typeof attachMapInteract==="function") attachMapInteract(gridWrap,grid);
  const rows=(maxy-miny+1)||1;
  gridWrap.appendChild(renderMapMarchLinesSvg(tiles,minx,miny,cols,rows));
  if(!fullscreen){
    gridWrap.appendChild(renderMapMinimap(tiles,byxy,minx,maxx,miny,maxy));
  }
  // fullscreen: legend docks into a desktop rail (grid-area) instead of overlaying the grid
  (fullscreen?detailZone:gridWrap).appendChild(renderMapLegend());
  layout.appendChild(gridWrap);

  if(!fullscreen){
    const side=el("div","side"); side.id="mapSide";
    side.innerHTML = sidePanel(S.sel, guide);
    layout.appendChild(side);
  }
  detailZone.appendChild(layout);
  if(p) p.appendChild(detailZone);
  else root.appendChild(detailZone);
  if(p) root.appendChild(p);
  if(o.refreshing){
    const badge=el("div","map-refresh-badge");
    badge.dataset.testid="map-refresh-badge";
    badge.textContent=t("map.refreshing");
    root.appendChild(badge);
  }
  $("#view").innerHTML=""; $("#view").appendChild(root);
  if(typeof mountTrainingQueueOverlay==="function") mountTrainingQueueOverlay(root);
  // R17: FSM owns selection + sheet lifecycle. afterRender rehighlights the
  // selected tile and, if the sheet is SHEET_OPEN, re-projects it because
  // paintMapFromData just wiped $("#view").innerHTML above.
  if(fullscreen&&typeof MapSelectionFSM!=="undefined"){
    MapSelectionFSM.afterRender(grid);
  } else if(fullscreen&&S.sel&&!S._selClosed&&typeof openMapBottomSheet==="function"){
    // Legacy fallback (FSM missing) — kept verbatim for safety.
    const selTile=S.sel;
    const sx=Number(selTile.x), sy=Number(selTile.y);
    const selEl=grid.querySelector('[data-testid="map-tile-'+sx+"-"+sy+'"]');
    if(selEl) selEl.classList.add("sel");
    openMapBottomSheet(
      mapTileModalHtml(selTile, guide),
      t("map.selectedTile")+" · "+formatMapCoords(sx,sy)
    );
  } else if(fullscreen&&S.sel){
    const selTile=S.sel;
    const sx=Number(selTile.x), sy=Number(selTile.y);
    const selEl=grid.querySelector('[data-testid="map-tile-'+sx+"-"+sy+'"]');
    if(selEl) selEl.classList.add("sel");
  }
}
function poiKind(poi){
  const typ=String((poi&&(poi.type||poi.kind))||"").toLowerCase();
  if(typ.includes("dungeon")) return "dungeon";
  if(typ.includes("npc")||typ.includes("camp")) return "camp";
  if(typ.includes("mine")) return "mine";
  if(typ.includes("oasis")||typ.includes("bonus")) return "oasis";
  return "unknown";
}
function poiIcon(poi){
  const kind=poiKind(poi);
  if(kind==="dungeon") return "◆";
  if(kind==="camp") return "⚔";
  if(kind==="mine") return "♦";
  if(kind==="oasis") return "+";
  return "?";
}
function poiSideHint(poi){
  if(!poi) return "";
  let hint="";
  if(poi.label_key||poi.title_key) hint=resolveLabel(poi);
  if(!hint&&poi.hint_key){
    const hk=t(poi.hint_key, poi.hint_params||{});
    if(hk&&hk!==poi.hint_key) hint=hk;
  }
  if(!hint) hint=poi.hint||poi.title||poi.name||"";
  if(!hint){
    const typ=String(poi.type||poi.kind||"").toLowerCase();
    if(typ.includes("dungeon")) hint=t("map.poiHint.dungeon",{tier:poi.tier||1});
    else if(typ.includes("npc")||typ.includes("camp")) hint=t("map.poiHint.npc");
    else if(typ.includes("mine")) hint=t("map.poiHint.mine");
  }
  if(!hint) return "";
  return `<div class="map-poi-hint k" data-testid="map-poi-hint"><span>${t("map.poi")}</span><b>${escHtml(hint)}</b></div>`;
}
function mapTileModalHtml(tile, guide){
  if(!tile){
    return `<div class="map-tile-modal game-modal-section" data-testid="map-tile-modal"><div class="hint">${escHtml(t("map.clickTile"))}</div></div>`;
  }
  const terrKey=String(tile.type||tile.terrain_type||"").toLowerCase();
  const terrMeta=TERR[terrKey]||TERR[tile.type||tile.terrain_type]||{e:"🗺️"};
  const terrName=terrLabel(tile.type||tile.terrain_type);
  let h=`<div class="map-tile-modal" data-testid="map-tile-modal">`;
  h+=`<div class="game-modal-section game-modal-hero">
    <span class="game-modal-terrain-ic" aria-hidden="true">${terrMeta.e||"🗺️"}</span>
    <div class="game-modal-hero-text"><b>${escHtml(terrName)}</b> <span class="hint">${formatMapCoords(tile.x,tile.y)}</span></div>
  </div>`;
  const distTiles=mapTileDistanceTiles(tile.x,tile.y);
  if(distTiles!=null){
    const dtT=(typeof deckTargetAt==="function")?deckTargetAt(tile.x,tile.y):null;
    const marchTicks=mapTargetMarchTicks(dtT);
    h+=`<div class="game-modal-section map-distance-row" data-testid="tile-distance"><span class="hint">${escHtml(t("map.distance"))}</span> <b>${escHtml(t("map.distanceTiles",{n:distTiles}))}${marchTicks!=null?(" · "+escHtml(t("map.marchTicks",{n:marchTicks}))):""}</b></div>`;
  }
  if(tile.poi) h+=`<div class="game-modal-section">${poiSideHint(tile.poi)}</div>`;
  if(tile.resources){
    h+=`<div class="game-modal-section game-modal-resources"><div class="game-modal-res-row">
      <span title="${escHtml(resName("wood"))}">🪵 ${tile.resources.wood||0}</span>
      <span title="${escHtml(resName("clay"))}">🧱 ${tile.resources.clay||0}</span>
      <span title="${escHtml(resName("iron"))}">⛏ ${tile.resources.iron||0}</span>
      <span title="${escHtml(resName("food"))}">🌾 ${tile.resources.crop||tile.resources.food||0}</span>
    </div></div>`;
  }
  const marches=travelsAtTile(tile.x,tile.y);
  if(marches.length){
    h+=`<div class="game-modal-section"><div class="game-modal-section-title">${t("map.marches")}</div>`;
    marches.forEach(tr=>{ h+=`<div class="hint">${travelTroopIcon(tr)} ${escHtml(formatMarchSummary(tr))}</div>`; });
    h+=`</div>`;
  }
  // Target memory (Travian spine A1): the SAME read-time projection the farm
  // list already uses (farmListEnrich) — never a duplicate scan, never fake
  // "unknown" data on a target that was actually never scouted.
  const _notMine=tile.occupied_by&&S.sess&&tile.occupied_by!==S.sess.village_id;
  if((_notMine||(tile.poi&&String(tile.poi.type||tile.poi.kind||"").toLowerCase().includes("dungeon")))
     &&typeof farmListEnrich==="function"){
    const intel=farmListEnrich({x:tile.x,y:tile.y});
    const intelChips=typeof farmListChipsHtml==="function"?farmListChipsHtml(intel):"";
    if(intelChips) h+=`<div class="game-modal-section" data-testid="tile-target-intel"><div class="game-modal-section-title">${t("farmList.title")}</div><div class="farm-list-detail">${intelChips}</div></div>`;
  }
  const sg=siegeAtTile(tile.x,tile.y);
  if(sg){
    const pct=Math.min(100,Math.round(100*Number(sg.progress_ticks||0)/Math.max(1,Number(sg.required_ticks||1))));
    h+=`<div class="game-modal-section"><div class="game-modal-section-title">${t("map.siege")}</div><div class="hint">${t("map.progress")} ${pct}%</div></div>`;
  }
  const dt=deckTargetAt(tile.x,tile.y);
  if(dt&&dt.action&&typeof playerActionStackHtml==="function"){
    const deckAct=Object.assign({}, dt.action, {id:String(dt.action_kind||dt.action.id||"deck")});
    const stack=playerActionStackHtml(deckAct);
    if(stack) h+=`<div class="game-modal-section map-action-stack">${stack}</div>`;
  }
  const mine=tile.occupied_by&&S.sess&&tile.occupied_by===S.sess.village_id;
  const claim=(S.status&&S.status.claim_suggestion)||null;
  const isClaimTile=claim&&claim.tile&&Number(claim.tile.x)===Number(tile.x)&&Number(claim.tile.y)===Number(tile.y);
  const occ=tile.occupied_by&&!mine;
  const npcPoi=tile.poi&&/npc|camp/i.test(String(tile.poi.type||tile.poi.kind||""));
  const isDungeon=tile.poi&&String(tile.poi.type||tile.poi.kind||"").toLowerCase().includes("dungeon");
  // Raid CTA + "you have Y" banner must show the REAL home garrison, not the
  // leftover expedition squad selection. expeditionMilitia() returns
  // S.selectedSquad.militia when >0, so after any expedition/squad pick the
  // raid label read "Raid with 2 militia" while home had 7 and the modal
  // (prepareRaidSquad(undefined)) actually sends the full army — the label lied.
  const mil=homeTroopCount("militia");
  let primary="";
  // Round 7 P1-6 (owner: "vlastní tile→Vesnice, žádný Průzkum na vlastní vesnici"):
  // when the tile is the player's own village, the primary CTA opens the
  // Village screen — never Scout, never Raid.
  if(mine){
    primary=`<button class="btn gold" style="width:100%" data-testid="map-modal-open-village" onclick="closeGameModal();switchTab('village')">${escHtml(t("map.openVillageBtn"))}</button>`;
  } else if(isClaimTile){
    primary=`<button class="btn gold" style="width:100%" data-testid="map-modal-claim" onclick="closeGameModal();doClaimTile(${tile.x},${tile.y})">${escHtml(t("map.claimBtn"))}</button>`;
  } else if(dt&&dt.known&&String(dt.action_kind||"").toLowerCase()==="scout"&&(occ||npcPoi)){
    // Round 9 P1-7 last mile (owner P1-8 principle applied here too): a
    // scouted foreign tile whose deck action recommends "scout again"
    // (typically because outmatched vs recommended_troops) must still expose
    // a Raid primary CTA. Player-decides — don't let the deck's balance
    // hint hide the action. Round-10 R10-1: also render a prominent red
    // "Defender ~X · you have Y" banner (see outmatchedBannerHtml below).
    primary=mil>0
      ?`<button class="btn gold" style="width:100%" data-testid="map-modal-primary" onclick="closeGameModal();doAttackNpc(${tile.x},${tile.y})">${t("map.raidWith",{n:mil})}</button>`
      :`<button class="btn gold" style="width:100%" data-testid="map-modal-primary" disabled>${escHtml(t("army.needMilitiaTab"))}</button>`;
    // Round 10 R10-1: prominent outmatched banner with honest numbers
    // (owner: ANO výraznější s čísly). Defender count derived from the
    // deck's defense_estimate.known_units (sum of scouted units); if
    // unavailable, fall back to militia_needed (the ~1.5× strength target
    // the game itself uses to recommend force). Never render "?" when we
    // actually have a number.
    const kn=(dt.defense_estimate||{}).known_units||{};
    let defUnits=0;
    for(const k in kn){ const v=Number(kn[k]); if(v>0) defUnits+=v; }
    const defNeed=Number(dt.militia_needed||0);
    const defShown=defUnits>0?defUnits:(defNeed>0?defNeed:0);
    const yourMil=mil;
    primary=`<div class="tile-outmatched-banner" data-testid="tile-outmatched-banner" role="alert">⚔️ ${escHtml(t("combat.outmatchedTileBanner",{def:defShown||"?",have:yourMil}))}</div>`+primary;
  } else if(isDungeon){
    // A dungeon tile ALWAYS routes to the dungeon raid path (doRaid ->
    // openDungeonRaidModal). This branch MUST precede the deck-action branch:
    // on an aged world the guidance deck can also target the dungeon tile, and
    // the generic deck "raid" action posts /api/game/quick/raid — which fails
    // with no_village_at_coords on a POI that has no occupying village
    // ("Raid: No village found at specified coordinates").
    const tier=tile.poi.tier||1;
    // Owner (2026-07-21): the tile shows the POI's own name ("Ruins") while the
    // raid button said the generic "Dungeon · Tier 1" — they contradicted. Use
    // the POI's title so the button reads "Ruins · Tier 1", matching the tile;
    // fall back to the generic label only when the name is fogged.
    const dungeonLabel=tile.poi.title?t("map.dungeonNamed",{name:tile.poi.title,tier}):t("map.dungeon",{tier});
    primary=`<button class="btn gold" style="width:100%" data-testid="map-modal-primary" ${mil<=0?"disabled":""} onclick="closeGameModal();doRaid(${tile.x},${tile.y})">${t("map.raidWith",{n:mil})} · ${dungeonLabel}</button>`;
  } else if(dt&&typeof deckActionButtonHtml==="function"){
    primary=deckActionButtonHtml(dt,{cls:"btn gold",style:"width:100%",testid:"map-modal-primary"});
  } else if(occ||npcPoi){
    primary=mil>0
      ?`<button class="btn gold" style="width:100%" data-testid="map-modal-primary" onclick="closeGameModal();doAttackNpc(${tile.x},${tile.y})">${t("map.raidWith",{n:mil})}</button>`
      :`<button class="btn gold" style="width:100%" data-testid="map-modal-primary" disabled>${escHtml(t("army.needMilitiaTab"))}</button>`;
  } else if(!mine){
    const scoutFog=!!(tile.unknown||String(tile.type||"").toLowerCase()==="unknown");
    const scoutBlocked=dt&&String(dt.action_kind||"").toLowerCase()==="scout"&&dt.action&&dt.action.enabled===false;
    if(scoutFog||!scoutBlocked){
      primary=scoutBlocked
        ?`<button class="btn gold" style="width:100%" data-testid="map-modal-primary" disabled>${escHtml(t("map.scoutBtn"))}</button>`
        :scoutActionHtml(tile.x,tile.y,tile,occ||npcPoi);
    }
  }
  if(primary) h+=`<div class="game-modal-section game-modal-primary-cta">${primary}</div>`;
  const secondary=[];
  // Round 7 P1-6: no Travel-to on own tile (you're already home) — the
  // primary CTA IS opening the village.
  if(!mine) secondary.push(`<button class="btn sm" onclick="closeGameModal();doTravel(${tile.x},${tile.y})">${t("map.travelBtn")}</button>`);
  if(!mine&&(occ||npcPoi||isDungeon)&&typeof farmListToggle==="function"){
    const onList=typeof farmListHas==="function"&&farmListHas(tile.x,tile.y);
    const lbl=onList?t("farmList.remove"):t("farmList.add");
    secondary.push(`<button class="btn sm" data-testid="map-modal-farm-toggle" onclick="farmListToggle(${tile.x},${tile.y});reopenMapTileModal(${tile.x},${tile.y})">${escHtml(lbl)}</button>`);
  }
  const deckKind=dt?String(dt.action_kind||"").toLowerCase():"";
  const primaryIsScout=primary.includes("doScout")||primary.includes("scout-action")||primary.includes("scout-no-scouts");
  const scoutDeckBlocked=dt&&String(dt.action_kind||"").toLowerCase()==="scout"&&dt.action&&dt.action.enabled===false;
  if(!mine&&!primaryIsScout&&deckKind!=="scout"){
    if(scoutDeckBlocked){
      secondary.push(`<button class="btn sm" disabled>${escHtml(t("map.scoutBtn"))}</button>`);
    } else {
      secondary.push(`<button class="btn sm" onclick="closeGameModal();doScout(${tile.x},${tile.y})">${t("map.scoutBtn")}</button>`);
    }
  }
  // Round 12 R12-A2 (owner: Bug A, "attack allowed with warning" from R6
  // is unreachable via click). On UNSCOUTED foreign tile (occ||npcPoi + no
  // deck.known), primary CTA is Scout. Add a secondary "Zaútočit naslepo
  // (neznámé riziko)" that opens attack-modal with the R10-1 warning
  // banner — player can accept unknown risk without scout-first gate.
  const isUnscoutedForeign = !mine && (occ||npcPoi) && !isDungeon && !(dt && dt.known);
  if(isUnscoutedForeign && mil > 0){
    secondary.push(
      `<button class="btn sm attack-blind-cta" data-testid="map-modal-blind-attack" onclick="closeGameModal();doAttackNpc(${tile.x},${tile.y})">⚔️ ${escHtml(t("map.blindAttack"))}</button>`
    );
  }
  if(secondary.length){
    const moreLbl=(t("map.moreActions")!=="map.moreActions")?t("map.moreActions"):t("map.travelBtn")+"…";
    h+=`<details class="game-modal-section game-modal-more"><summary>${escHtml(moreLbl)}</summary>
      <div class="game-modal-actions-row">${secondary.join("")}</div></details>`;
  }
  const expHtml=typeof renderExpeditionSidePanelHtml==="function"?renderExpeditionSidePanelHtml(tile,guide,{secondaryOnly:!!primary}):"";
  if(expHtml){
    h+=`<details class="game-modal-section game-modal-expedition"><summary>${t("expedition.panelTitle")}</summary>${expHtml}</details>`;
  }
  if(guide&&guide.tile){
    const reasonText=resolveLabel(guide)||t("map.reason.nearest_unexplored");
    h+=`<div class="game-modal-section hint map-guide-card map-guide-compact" data-testid="map-recommended-jump" onclick="closeGameModal();centerMapOnGuide()" style="cursor:pointer">${t("map.recommended")}: (${guide.tile.x}, ${guide.tile.y})</div>`;
  }
  h+=`</div>`;
  return h;
}
// Chebyshev distance in tiles from the home village — deterministic from coords.
function mapTileDistanceTiles(x,y){
  const v=(S.status&&S.status.village)||{};
  if(v.x==null||v.y==null) return null;
  const dx=Math.abs(Number(x)-Number(v.x)), dy=Math.abs(Number(y)-Number(v.y));
  if(!Number.isFinite(dx)||!Number.isFinite(dy)) return null;
  return Math.max(dx,dy);
}
// Pre-send march time in ticks — ONLY from the backend's own travel_ticks (deck
// target). We do not recompute it (the backend formula is not distance*const).
function mapTargetMarchTicks(dt){
  const n=Number(dt&&dt.travel_ticks);
  return (Number.isFinite(n)&&n>0)?Math.round(n):null;
}
window.mapTileDistanceTiles=mapTileDistanceTiles;
window.mapTargetMarchTicks=mapTargetMarchTicks;
function sidePanel(tile, guide){
  let h="";
  const st=S.status||{};
  let keyCount=Number(st.dungeon_keys||0);
  if(!keyCount&&st.keys_owned&&typeof st.keys_owned==="object"){
    keyCount=Object.values(st.keys_owned).reduce((a,v)=>a+Math.max(0,Number(v||0)),0);
  }
  if(keyCount>0){
    h+=`<div class="map-poi-hint k" data-testid="map-dungeon-key-hint"><span>🗝️</span><b>${escHtml(t("map.dungeonKeyHint",{n:keyCount}))}</b></div>`;
  }
  h+=`<div class="card"><h3>${t("map.selectedTile")}</h3>`;
  if(!tile){ h+=`<div class="k" style="color:var(--ink3)">${t("map.clickTile")}</div>`; }
  else{
    h+=`<div class="k"><span>${t("map.coords")}</span><b>${formatMapCoords(tile.x,tile.y)}</b></div>
        <div class="k"><span>${t("map.terrain")}</span><b>${terrLabel(tile.type||tile.terrain_type)}</b></div>`;
    // Distance (computed, deterministic) + march time (backend travel_ticks only).
    const distTiles=mapTileDistanceTiles(tile.x,tile.y);
    if(distTiles!=null){
      const dtT=(typeof deckTargetAt==="function")?deckTargetAt(tile.x,tile.y):null;
      const marchTicks=mapTargetMarchTicks(dtT);
      h+=`<div class="k" data-testid="tile-distance"><span>${t("map.distance")}</span><b>${escHtml(t("map.distanceTiles",{n:distTiles}))}${marchTicks!=null?(" · "+escHtml(t("map.marchTicks",{n:marchTicks}))):""}</b></div>`;
    }
    if(tile.poi) h+=poiSideHint(tile.poi);
    if(tile.resources)h+=`<div class="k"><span>🪵 ${resName("wood")}</span><b>${tile.resources.wood||0}</b></div>
        <div class="k"><span>🧱 ${resName("clay")}</span><b>${tile.resources.clay||0}</b></div>
        <div class="k"><span>⛏ ${resName("iron")}</span><b>${tile.resources.iron||0}</b></div>
        <div class="k"><span>🌾 ${resName("food")}</span><b>${tile.resources.crop||tile.resources.food||0}</b></div>`;
    const marches=travelsAtTile(tile.x,tile.y);
    if(marches.length){
      h+=`<div class="card" style="border-color:var(--violet);margin-top:8px"><h3 style="color:var(--violet)">${t("map.marches")}</h3>`;
      marches.forEach(tr=>{
        const eta=travelEtaTicks(tr);
        h+=`<div class="k" style="font-size:11px">${travelTroopIcon(tr)} ${escHtml(formatMarchSummary(tr))}</div>`;
        if(eta<=3) h+=`<div class="k" style="font-size:10px;color:var(--gold)">${t("map.marchArriving")}</div>`;
      });
      h+=`</div>`;
    }
    const sg=siegeAtTile(tile.x,tile.y);
    if(sg){
      const pct=Math.min(100,Math.round(100*Number(sg.progress_ticks||0)/Math.max(1,Number(sg.required_ticks||1))));
      h+=`<div class="card" style="border-color:var(--bad);margin-top:8px"><h3 style="color:var(--bad)">${t("map.siege")}</h3>
        <div class="k"><span>${t("map.progress")}</span><b>${pct}%</b></div>
        ${sg.breach_ready?'<div class="k" style="color:var(--gold)">'+t("map.breachReady")+'</div>':''}</div>`;
    }
    const dt=deckTargetAt(tile.x,tile.y);
    if(dt){
      const flavor=(dt.target_flavor||{});
      const selMil=expeditionMilitia();
      const selTotal=squadSelectedTotal();
      h+=`<div class="card" style="border-color:var(--gold);margin-top:8px"><h3 style="color:var(--gold)">🎯 ${escHtml(resolveDeckHeadline(dt)||resolveLabel(dt)||t("map.target"))}</h3>`;
      const flavorHook=typeof scoutFlavorHook==="function"?scoutFlavorHook(flavor):(flavor.hook||"");
      if(flavorHook) h+=`<div class="k" style="color:var(--ink3);font-size:11px;line-height:1.4">${escHtml(flavorHook)}</div>`;
      if(dt.risk||dt.stakes) h+=`<div class="k"><span>${t("map.risk")}</span><b style="color:${riskColor(dt.risk)}">${escHtml(resolveRiskLabel(dt.risk, dt.stakes))}</b></div>`;
      const etaMarches=marches.filter(tr=>travelEtaTicks(tr)>=0);
      if(etaMarches.length){
        const soon=etaMarches.reduce((best,tr)=>Math.min(best,travelEtaTicks(tr)),9999);
        h+=`<div class="k"><span>${t("map.marchEta")}</span><b>${t("common.ticks",{n:soon})}</b></div>`;
      }
      if(selTotal>0) h+=`<div class="k"><span>${t("army.squadStrength")}</span><b>${selTotal}</b> · ${t("map.withMilitia",{n:selMil})}</div>`;
      const rec=((dt.recommended_troops||{}).militia)||0;
      if(rec&&selMil>0&&selMil<rec) h+=`<div class="k" style="color:var(--amber);font-size:11px">${t("army.squadRiskHint",{n:rec})}</div>`;
      if(typeof deckActionButtonHtml==="function") h+=deckActionButtonHtml(dt,{testid:"map-deck-action"});
      h+=`</div>`;
    }
    const exp=expeditionTroops();
    const selMil=exp.militia;
    const selTotal=squadSelectedTotal();
    h+=`<div style="margin-top:10px;display:flex;gap:7px;flex-wrap:wrap">
        <button class="btn sm" onclick="doScout(${tile.x},${tile.y})">${t("map.scoutBtn")}${selTotal>0?" · "+t("army.selectedCount",{n:selTotal}):""}</button>
        <button class="btn sm" onclick="doTravel(${tile.x},${tile.y})">${t("map.travelBtn")}</button></div>`;
  }
  h+=`</div>`;
  if(tile && tile.poi && String(tile.poi.type||tile.poi.kind||"").toLowerCase().includes("dungeon")){
    const tier=tile.poi.tier||1;
    // Same fix as the tile-modal raid CTA above: the dungeon raid CTA shows the
    // real home garrison, not the leftover expedition squad selection.
    const mil=homeTroopCount("militia");
    if(typeof renderDungeonSidePanelHtml==="function"){
      h+=renderDungeonSidePanelHtml(tile.x,tile.y,tier,mil,tile.poi.title||"");
    } else {
      const dngHdr=tile.poi.title?t("map.dungeonNamed",{name:tile.poi.title,tier}):t("map.dungeon",{tier});
      h+=`<div class="card" style="border-color:var(--violet)"><h3 style="color:var(--violet)">${dngHdr}</h3>
        <button class="btn gold sm" style="margin-top:9px;width:100%" ${mil<=0?"disabled":""} onclick="doRaid(${tile.x},${tile.y})">${t("map.raidWith",{n:mil})}</button></div>`;
    }
  }
  if(typeof renderExpeditionSidePanelHtml==="function"){
    h+=renderExpeditionSidePanelHtml(tile, guide);
  }
  const occ = tile && tile.occupied_by && !(S.sess && tile.occupied_by===S.sess.village_id);
  const npcPoi = tile && tile.poi && /npc|camp/i.test(String(tile.poi.type||tile.poi.kind||""));
  if(tile && (occ || npcPoi)){
    // Same fix as the tile-modal + dungeon raid CTAs (lines ~805/1005): the NPC /
    // enemy-village raid side-panel must show — and send — the REAL home garrison,
    // not the leftover expedition squad pick. expeditionMilitia() returns the
    // squad selection, so "your militia" read 2 (or 11) while home had a different
    // count, and renderRaidChoiceButtons then capped safe/full/greedy at that lie.
    const mil=homeTroopCount("militia");
    const dt=deckTargetAt(tile.x,tile.y);
    const flavor=(dt&&dt.target_flavor)||{};
    const rec=((dt&&dt.recommended_troops)||{}).militia||Math.max(1,Math.floor(mil*0.6));
    h+=`<div class="card" style="border-color:var(--amber)">
      <h3 style="color:var(--amber)">${t("map.raidTarget",{title:escHtml(resolveDeckHeadline(dt)||resolveLabel(dt)||t("map.target"))})}</h3>
      ${flavor.hook?`<div class="k" style="color:var(--ink3);font-size:11px;line-height:1.4">${escHtml(flavor.hook)}</div>`:""}
      ${tile.occupied_by?`<div class="k"><span>${t("map.occupied")}</span><b>${escHtml(t("map.enemyHold"))}</b></div>`:""}
      <div class="k"><span>${t("map.yourMilitia")}</span><b>${mil}</b></div>
      <div class="k" style="color:var(--ink3);font-size:11px;line-height:1.4">${t("map.raidStyleHint")}</div>
      ${dt&&typeof deckActionButtonHtml==="function"?deckActionButtonHtml(dt,{testid:"map-deck-raid-action"}):""}
      ${(!dt||!dt.action||String(dt.action_kind||"").toLowerCase()!=="raid")?renderRaidChoiceButtons(tile.x,tile.y,rec,mil):""}
    </div>`;
  }
  if(guide&&guide.tile){
    const reasonText=resolveLabel(guide)||t("map.reason.nearest_unexplored");
    const gx=guide.tile.x, gy=guide.tile.y;
    h+=`<div class="card map-guide-card clickable" data-testid="map-recommended-jump" onclick="centerMapOnGuide()"><h3>${t("map.recommended")}</h3><div class="k"><span>${t("map.goTo")}</span><b>(${gx}, ${gy})</b></div><div class="k" style="color:var(--ink3);font-size:11px">${escHtml(reasonText)}</div><div class="k" style="color:var(--gold);font-size:11px;margin-top:4px">${t("map.centerOnRecommended")}</div></div>`;
  }
  return h;
}
async function doClaimTile(x,y){
  if(!statusHasVillage()){ toast(t("common.needVillageFirst"),true); return; }
  if(busyGate()) return; S.busy=true;
  try{
    await apiPostConfirm("/api/game/command",{type:"CLAIM_TILE",payload:{x:x,y:y}});
    toast(t("map.claimQueued",{x,y}));
    await refresh(true);
    if(S.tab==="map") await renderMap();
    // CLAIM_TILE applies on a tick; re-pull the map shortly after so the owned tile shows.
    setTimeout(async()=>{ try{ if(S.tab==="map"){ await refresh(true); await renderMap(); } }catch(_e){} }, 1600);
  }catch(e){ toast(t("map.claimErr",{msg:rejectReasonLabel({reason:e.message})}),true); }
  finally{ S.busy=false; }
}
window.doClaimTile=doClaimTile;
async function doRaid(x,y){
  const tile=tileAtCoords(x,y)||S.sel;
  if(isDungeonTile(tile)){
    if(typeof openDungeonRaidModal==="function"){
      openDungeonRaidModal(x,y,(tile.poi&&tile.poi.tier)||1,(tile.poi&&tile.poi.title)||"");
      return;
    }
  }
  return doAttackNpc(x,y);
}
async function pollRaidResult(x,y,milBefore){
  for(let i=0;i<4;i++){
    await new Promise(r=>setTimeout(r,1100));
    try{
      const d=await apiGet("/api/game/dungeons/recent?limit=20");
      const run=(d.items||[]).find(it=>Number(it.x)===Number(x)&&Number(it.y)===Number(y));
      if(run){
        const win = run.winner==="attacker" || String(run.outcome||"").toLowerCase()==="win";
        await refresh();
        // CONTRACT-21 (iter-5 G1): the run is 3 rooms and the gear drops at
        // the full CLEAR — but the client never offered room 2/3, so the
        // clear (and any gear) was unreachable by clicking. A won room now
        // opens an honest result step with "Continue — room N/3".
        const st=String(run.status||"");
        if(st==="ACTIVE"&&win&&typeof openGameModal==="function"){
          const nextRoom=Math.max(2, Math.min(3, Number(run.dungeon_room||2)));
          const tier=Number(run.dungeon_tier||1)||1;
          openGameModal({
            title:t("dungeon.roomWonTitle",{done:nextRoom-1}),
            bodyHtml:`<div class="lead victory-pop">${escHtml(t("dungeon.roomWonLead"))}</div>
              <div class="game-modal-actions-row" style="margin-top:10px">
                <button type="button" class="btn gold" data-testid="dungeon-continue-room">${escHtml(t("dungeon.continueRoom",{room:nextRoom}))}</button>
                <button type="button" class="btn sm ghost-secondary" data-testid="dungeon-leave-run">${escHtml(t("dungeon.leaveRun"))}</button>
              </div>`,
            testId:"dungeon-room-won",
            onOpen:(bodyEl)=>{
              const go=bodyEl.querySelector('[data-testid="dungeon-continue-room"]');
              if(go) go.onclick=()=>{ closeGameModal(); openDungeonRaidModal(Number(x),Number(y),tier); };
              const leave=bodyEl.querySelector('[data-testid="dungeon-leave-run"]');
              if(leave) leave.onclick=()=>closeGameModal();
            }});
        } else if(st==="CLEARED"){
          // P1-1d: full clear = the payoff moment — open the victory-chrome
          // overlay (gear CTA included); toast stays the fallback when another
          // overlay is already up.
          const shown=(typeof showDungeonClearedMoment==="function")&&showDungeonClearedMoment(x,y);
          if(!shown) toast("🏆 "+t("dungeon.clearedLoot"));
        } else if(!win){
          toast("💀 "+t("dungeon.failedRetry"), true);
        } else {
          toast(t(win?"combat.dungeonRoomWonAt":"combat.dungeonRoomLostAt",{x,y}), !win);
        }
        if(S.tab==="map") await renderMap();
        return;
      }
    }catch(_e){}
  }
  await refresh();
  const milAfter=Math.floor(((S.status&&S.status.troops)||{}).militia||0);
  if(milAfter<milBefore) toast(t("combat.raidResolvedAt",{x,y}));
  else toast(t("combat.raidResolvedSeeReports"));
  if(S.tab==="map") await renderMap();
}
function reopenMapTileModal(x,y){
  // Farm-list toggle needs the tile modal to refresh its add/remove label after
  // the click — reuse the real tile lookup + selectTile path rather than a second
  // render code path for the same modal.
  const tl=(typeof tileAtCoords==="function")?tileAtCoords(x,y):null;
  if(tl&&typeof selectTile==="function") selectTile(tl,null,null);
}
window.reopenMapTileModal=reopenMapTileModal;
function selectTile(tile,tileEl,grid){
  // R17: MapSelectionFSM is the single owner of selection + sheet state.
  // Legacy S.sel / S._selClosed are still mirrored inside the FSM for
  // back-compat; this function is now the thin adapter for click handlers.
  if(typeof MapSelectionFSM!=="undefined"){
    if(grid) grid.querySelectorAll(".tile.sel").forEach(e=>e.classList.remove("sel"));
    if(tileEl) tileEl.classList.add("sel");
    MapSelectionFSM.select(tile);
    // Non-Travian legacy inspector still needs a nudge.
    if(!isTravianShell()){
      const guide=mapPrimaryGuide();
      const sd=$("#mapSide");
      if(sd){ sd.innerHTML=sidePanel(tile, guide); sd.dataset.testid="map-side-filled"; }
      if(typeof renderInspectorPanel==="function") renderInspectorPanel();
    }
    return;
  }
  // Fallback (FSM not loaded) — legacy path preserved verbatim.
  S.sel=tile;
  S._selClosed=false;
  S.selectedBuilding=null;
  if(grid) grid.querySelectorAll(".tile.sel").forEach(e=>e.classList.remove("sel"));
  if(tileEl) tileEl.classList.add("sel");
  const guide=mapPrimaryGuide();
  if(isTravianShell()&&typeof openMapBottomSheet==="function"){
    openMapBottomSheet(mapTileModalHtml(tile, guide), t("map.selectedTile")+" · "+formatMapCoords(tile.x,tile.y));
    return;
  }
  if(isTravianShell()&&typeof openGameModal==="function"){
    openGameModal({
      title:t("map.selectedTile")+" · "+formatMapCoords(tile.x,tile.y),
      bodyHtml:mapTileModalHtml(tile, guide),
      testId:"map-tile-modal"
    });
    return;
  }
  const sd=$("#mapSide");
  if(sd){ sd.innerHTML=sidePanel(tile, guide); sd.dataset.testid="map-side-filled"; }
  if(typeof renderInspectorPanel==="function") renderInspectorPanel();
}
function scoutHomeCount(){ return Math.floor(Number((((S.status&&S.status.troops)||{}).scout)||0)); }
function scoutEtaTicks(x,y){
  const v=(S.status&&S.status.village)||{};
  const d=Math.abs(Number(x)-Number(v.x||0))+Math.abs(Number(y)-Number(v.y||0));
  return Math.max(1,Math.floor((d+4)/5)); // matches the backend travel formula
}
function scoutRiskPct(tile,occupied){
  // Map the target's defense band to the backend loss curve (0/10/25/40).
  const band=String((tile&&(tile.risk_band||tile.risk))||"").toLowerCase();
  if(band==="strong"||band==="high") return 40;
  if(band==="medium") return 25;
  if(band==="weak"||band==="low") return 10;
  if(band==="none") return 0;
  // Fog: defense unknown until scouted — an occupied target gets the backend's
  // "weak" default (10%); an empty tile has no defenders (0%).
  return occupied?10:0;
}
function goTrainScouts(){
  if(typeof closeGameModal==="function") closeGameModal();
  if(typeof switchTab==="function") switchTab("village");
  if(typeof toast==="function") toast(t("scout.trainHint"));
}
function scoutActionHtml(x,y,tile,occupied){
  const have=scoutHomeCount();
  if(have<1){
    return `<div class="scout-action scout-action-none" data-testid="scout-no-scouts">
      <div class="hint scout-none-hint">${escHtml(t("scout.noScouts"))}</div>
      <button type="button" class="btn gold" style="width:100%" data-testid="scout-train-cta" onclick="goTrainScouts()">${escHtml(t("scout.trainCta"))}</button>
    </div>`;
  }
  const max=Math.min(5,have);
  const def=Math.min(3,max);
  const risk=scoutRiskPct(tile,occupied);
  const eta=scoutEtaTicks(x,y);
  return `<div class="scout-action" data-testid="scout-action" data-scout-x="${x}" data-scout-y="${y}" data-scout-count="${def}" data-scout-max="${max}">
    <div class="scout-picker">
      <button type="button" class="btn sm scout-step" data-testid="scout-dec" onclick="scoutStep(this,-1)" aria-label="−">−</button>
      <b class="scout-n" data-testid="scout-count">${def}</b>
      <button type="button" class="btn sm scout-step" data-testid="scout-inc" onclick="scoutStep(this,1)" aria-label="+">+</button>
      <span class="scout-avail hint">${escHtml(t("scout.available",{n:have}))}</span>
    </div>
    <div class="scout-meta hint" data-testid="scout-meta">${escHtml(t("scout.meta",{risk:risk,eta:eta}))}</div>
    <button type="button" class="btn gold" style="width:100%" data-testid="scout-send" onclick="sendScoutFromPanel(this)">${escHtml(t("scout.sendN",{n:def}))}</button>
  </div>`;
}
function _scoutPanel(el){ return (el&&el.closest)?el.closest('[data-testid="scout-action"]'):null; }
function scoutStep(btn,delta){
  const p=_scoutPanel(btn); if(!p) return;
  const max=Math.max(1,Math.floor(Number(p.dataset.scoutMax)||1));
  let n=Math.floor(Number(p.dataset.scoutCount)||1)+Number(delta);
  n=Math.max(1,Math.min(max,n));
  p.dataset.scoutCount=String(n);
  const nEl=p.querySelector('[data-testid="scout-count"]'); if(nEl) nEl.textContent=String(n);
  const sEl=p.querySelector('[data-testid="scout-send"]'); if(sEl) sEl.textContent=t("scout.sendN",{n:n});
}
function sendScoutFromPanel(btn){
  const p=_scoutPanel(btn); if(!p) return;
  const x=Number(p.dataset.scoutX), y=Number(p.dataset.scoutY), n=Math.floor(Number(p.dataset.scoutCount)||3);
  if(typeof closeGameModal==="function") closeGameModal();
  doScout(x,y,n);
}
// Client-side pending scouts (aurion_web only) — the Active Orders countdown.
function loadPendingScouts(){
  try{ const a=JSON.parse(localStorage.getItem("aurion.pending_scouts")||"[]"); return Array.isArray(a)?a:[]; }catch(_e){ return []; }
}
function savePendingScouts(list){ try{ localStorage.setItem("aurion.pending_scouts",JSON.stringify(list||[])); }catch(_e){} }
function recordPendingScout(x,y,count,eta){
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const list=loadPendingScouts();
  list.push({x:Number(x),y:Number(y),count:Math.floor(Number(count)||1),arrive_tick:tick+Math.max(1,Math.floor(Number(eta)||1))});
  savePendingScouts(list.slice(-12));
}
function pendingScoutsActive(){
  const tick=Math.floor(Number((S.status&&S.status.tick)||0));
  const list=loadPendingScouts().filter(p=>p&&Number(p.arrive_tick)>tick);
  savePendingScouts(list);
  return list;
}
window.scoutStep=scoutStep; window.sendScoutFromPanel=sendScoutFromPanel; window.goTrainScouts=goTrainScouts; window.pendingScoutsActive=pendingScoutsActive;
async function doScout(x,y,count){
  if(!statusHasVillage()){
    toast(t("common.needVillageFirst"), true);
    await repairMissingVillage();
    return;
  }
  const n=Math.max(1,Math.min(5,Math.floor(Number(count)||3)));
  if(scoutHomeCount()<1){ goTrainScouts(); return; }
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/quick/scout",{x:x,y:y,count:n});
    if(handleTravelPostResult(r, ()=>doScout(x,y,n), t("map.scoutSent",{x,y}))){
      recordPendingScout(x,y,n,scoutEtaTicks(x,y));
      await refresh(true);
      const deck=(S.status&&Array.isArray(S.status.target_deck))?S.status.target_deck:[];
      const top=deck.find(t=>t&&t.action_kind==="raid")||deck[0];
      if(top&&String(top.action_kind||"")==="raid") toast(t("map.scoutReadyRaid"));
      if(S.tab==="map") await renderMap();
    }
  }catch(e){ toast(t("map.scoutErr",{msg:rejectReasonLabel({reason:e.message})}),true); }
  finally{ S.busy=false; }
}
async function doTravel(x,y){
  if(!statusHasVillage()){
    toast(t("common.needVillageFirst"), true);
    await repairMissingVillage();
    return;
  }
  if(busyGate()) return; S.busy=true;
  try{
    const r=await apiPostConfirm("/api/game/command",{type:"TRAVEL_START",payload:{to_x:x,to_y:y,mode:"walk"}});
    handleTravelPostResult(r, ()=>doTravel(x,y), "🚶 ("+x+","+y+")");
  }catch(e){ toast(t("map.travelErr",{msg:rejectReasonLabel({reason:e.message})}),true); }
  finally{ S.busy=false; }
}
async function doAttackNpc(x,y,n){
  if(!statusHasVillage()){
    toast(t("common.needVillageFirst"), true);
    await repairMissingVillage();
    return;
  }
  if(typeof openAttackModal==="function"){
    openAttackModal(x,y,n);
    return;
  }
  if(busyGate()) return; S.busy=true;
  try{
    const b={x:x,y:y};
    const troops=expeditionTroops();
    const nUse=(n&&n>0)?Math.min(n,troops.militia||0):troops.militia;
    if(nUse&&nUse>0) b.militia=nUse;
    if(troops.archer>0) b.archer=troops.archer;
    const r=await apiPostConfirm("/api/game/quick/raid",b);
    if(handleTravelPostResult(r, ()=>doAttackNpc(x,y,nUse), t("map.raidSent",{x,y})+" "+((nUse&&nUse>0)?t("map.withMilitia",{n:nUse}):t("map.wholeArmy")))){
      setTimeout(async()=>{ try{ await refresh(true); if(S.tab==="map") await renderMap(); }catch(_e){} },4600);
    }
  }catch(e){
    toast(t("map.raidErr",{msg:rejectReasonLabel({reason:e.message})}),true);
  }finally{
    S.busy=false;
  }
}
