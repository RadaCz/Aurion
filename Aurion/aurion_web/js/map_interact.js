"use strict";
/* v706 — persist map pan/zoom across re-renders */

function attachMapInteract(gridWrap, grid){
  if(typeof isTravianShell!=="function"||!isTravianShell()||!gridWrap||!grid) return;
  if(gridWrap.dataset.mapInteract==="1") return;
  gridWrap.dataset.mapInteract="1";
  gridWrap.classList.add("map-interact-host");
  let scale=Number(S._mapScale)||1;
  let panX=Number(S._mapPanX)||0;
  let panY=Number(S._mapPanY)||0;
  // Round 6 P1-3 (owner 2026-07-14: "P1-3 pan/drag mapy"): pan/drag existed
  // but was gated by `if(e.target.closest('.tile') && !e.altKey) return` —
  // tiles cover the whole map so pan never fired for a normal click. Fix:
  // always start pointer-tracking on pointerdown; disambiguate at pointermove
  // via PAN_THRESHOLD. If moved past threshold before pointerup, treat as
  // pan and suppress the tile's click. Guarded by test_map_pan_from_tile_v1.
  const PAN_THRESHOLD = 5;  // pixels
  let dragging=false, panStarted=false, ptrId=null, startX=0, startY=0, basePanX=0, basePanY=0;
  const clamp=(v,min,max)=>Math.min(max,Math.max(min,v));
  const sync=()=>{
    S._mapScale=scale;
    S._mapPanX=panX;
    S._mapPanY=panY;
  };
  const apply=()=>{
    grid.style.transform=`translate(${panX}px,${panY}px) scale(${scale})`;
    gridWrap.dataset.mapScale=String(scale.toFixed(2));
    sync();
  };
  apply();
  gridWrap.addEventListener("wheel",(e)=>{
    e.preventDefault();
    const delta=e.deltaY>0?-0.08:0.08;
    scale=clamp(scale+delta,0.75,1.85);
    apply();
  },{passive:false});
  // Without eager pointer capture (see below), a mousedown+move over a tile
  // image would start a NATIVE HTML5 drag, which cancels the pointermove
  // stream and freezes the pan. Kill native drag/selection at the source.
  gridWrap.addEventListener("dragstart",(e)=>{ e.preventDefault(); });
  gridWrap.addEventListener("selectstart",(e)=>{ e.preventDefault(); });
  gridWrap.addEventListener("pointerdown",(e)=>{
    // Don't hijack control-clicks (reset button, bottom sheet). Otherwise
    // ALWAYS start pointer-tracking — we decide pan-vs-click at pointermove.
    if(e.target.closest(".map-reset-view")) return;
    if(e.target.closest(".map-bottom-sheet")) return;
    dragging=true;
    panStarted=false;
    ptrId=e.pointerId;
    startX=e.clientX;
    startY=e.clientY;
    basePanX=panX;
    basePanY=panY;
    // CONTRACT art.3 (audit 2026-07-16 finding 1, owner-reported 5x):
    // do NOT setPointerCapture here. With capture active from pointerdown,
    // the browser retargets pointerup/mouseup to gridWrap, and Chrome then
    // computes the `click` target as the common ancestor of the down/up
    // targets — gridWrap, never the tile — so tileEl.onclick NEVER fired
    // for a physical mouse click (synthetic el.click() bypasses pointers,
    // which is why tests stayed green while the owner's mouse was dead).
    // Capture is taken only once PAN_THRESHOLD is crossed in pointermove.
  });
  gridWrap.addEventListener("pointermove",(e)=>{
    if(!dragging||e.pointerId!==ptrId) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if(!panStarted){
      if(Math.hypot(dx, dy) < PAN_THRESHOLD) return;
      panStarted = true;
      gridWrap.classList.add("map-dragging");
      // Capture only now that this gesture is definitely a pan — keeps
      // tracking smooth outside the grid without killing plain clicks.
      try{ gridWrap.setPointerCapture(e.pointerId); }catch(_e){}
    }
    panX=basePanX+dx;
    panY=basePanY+dy;
    apply();
  });
  const endDrag=(e)=>{
    if(e.pointerId!==ptrId) return;
    const wasPan = panStarted;
    dragging=false;
    panStarted=false;
    ptrId=null;
    gridWrap.classList.remove("map-dragging");
    try{ gridWrap.releasePointerCapture(e.pointerId); }catch(_e){}
    if(Math.abs(panX)+Math.abs(panY)>6) S._mapUserPanned=true;
    sync();
    // If we panned, suppress the click event that follows pointerup so the
    // tile below doesn't get selected as a side effect of the drag.
    if(wasPan){
      const suppress=(ev)=>{ ev.stopPropagation(); ev.preventDefault(); gridWrap.removeEventListener("click", suppress, true); };
      gridWrap.addEventListener("click", suppress, true);
    }
  };
  gridWrap.addEventListener("pointerup",endDrag);
  gridWrap.addEventListener("pointercancel",endDrag);
  const resetBtn=el("button","map-reset-view");
  resetBtn.type="button";
  resetBtn.dataset.testid="map-reset-view";
  resetBtn.title=t("map.resetView");
  resetBtn.textContent="⌂";
  resetBtn.onclick=(ev)=>{
    ev.stopPropagation();
    scale=1; panX=0; panY=0;
    S._mapUserPanned=false;
    apply();
  };
  gridWrap.appendChild(resetBtn);
}

window.attachMapInteract=attachMapInteract;
