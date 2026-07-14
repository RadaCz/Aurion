"use strict";
/* Travian Shell v2 — universal center modal + training queue overlay */

function isTravianShell(){
  return document.body.classList.contains("game-play")&&!S.useLegacyStrips;
}
window.isTravianShell=isTravianShell;

function ensureGameModalRoot(){
  let root=$("#gameModalRoot");
  if(root) return root;
  root=el("div");
  root.id="gameModalRoot";
  root.dataset.testid="game-modal-root";
  root.innerHTML=`<div class="game-modal-backdrop" data-testid="game-modal-backdrop"></div>
    <div class="game-modal-box" role="dialog" aria-modal="true">
      <div class="game-modal-head">
        <h2 id="gameModalTitle"></h2>
        <button type="button" class="game-modal-close" data-testid="game-modal-close" aria-label="Close">×</button>
      </div>
      <div class="game-modal-body" id="gameModalBody" data-testid="game-modal-body"></div>
    </div>`;
  document.body.appendChild(root);
  root.querySelector(".game-modal-backdrop").onclick=closeGameModal;
  root.querySelector(".game-modal-close").onclick=closeGameModal;
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"&&root.classList.contains("open")) closeGameModal();
  });
  return root;
}

function openGameModal(opts){
  const o=opts||{};
  const root=ensureGameModalRoot();
  const titleEl=$("#gameModalTitle");
  const bodyEl=$("#gameModalBody");
  if(titleEl) titleEl.textContent=o.title||"";
  if(bodyEl) bodyEl.innerHTML=o.bodyHtml||"";
  if(o.testId) root.dataset.testid=o.testId;
  else root.dataset.testid="game-modal-root";
  const box=root.querySelector(".game-modal-box");
  if(box){
    box.classList.toggle("game-modal-wide", !!o.wide);
    box.classList.toggle("game-modal-tall", !!o.tall);
  }
  S._gameModalOnClose=typeof o.onClose==="function"?o.onClose:null;
  root.classList.add("open");
  if(typeof o.onOpen==="function") o.onOpen(bodyEl);
  return root;
}

function closeGameModal(){
  const root=$("#gameModalRoot");
  if(root) root.classList.remove("open");
  if(typeof closeMapBottomSheet==="function") closeMapBottomSheet();
  if(S._gameModalOnClose){
    const fn=S._gameModalOnClose;
    S._gameModalOnClose=null;
    fn();
  }
  if(typeof renderTaskmasterDock==="function") renderTaskmasterDock();
  if(typeof renderNextActionChip==="function") renderNextActionChip();
}

function openMapBottomSheet(bodyHtml, title){
  closeMapBottomSheet();
  const scene=document.querySelector(".map-scene-full");
  if(!scene){
    openGameModal({title:title||"", bodyHtml:bodyHtml||"", testId:"map-tile-modal"});
    return;
  }
  let sheet=scene.querySelector(".map-bottom-sheet");
  if(!sheet){
    sheet=el("div","map-bottom-sheet");
    scene.appendChild(sheet);
  }
  sheet.dataset.testid="map-tile-modal";
  sheet.innerHTML=`<div class="map-bottom-sheet-head">
    <h3>${escHtml(title||t("map.selectedTile"))}</h3>
    <button type="button" class="game-modal-close" aria-label="Close" onclick="closeMapBottomSheet()">×</button>
  </div><div class="map-bottom-sheet-body">${bodyHtml||""}</div>`;
  sheet.classList.add("open");
  document.body.classList.add("map-detail-open");
}

function closeMapBottomSheet(){
  document.querySelectorAll(".map-bottom-sheet.open").forEach(s=>{
    s.classList.remove("open");
  });
  document.body.classList.remove("map-detail-open");
  // Round 7 P1-4 (owner: "klik na tile skáče zpět na předchozí výběr"):
  // world.js renderMap auto-reopens the modal for S.sel on every re-render
  // (background refresh every ~6s). Without a "user closed" signal it fires
  // forever. Setting S._selClosed and clearing S.sel breaks the auto-loop;
  // user re-clicking a tile resets both via selectTile().
  if(typeof S!=="undefined"){
    S._selClosed=true;
    // Keep S.sel around so any active view that still reads it doesn't
    // crash mid-render, but the flag gates the auto-open.
  }
}

function renderTrainingQueueOverlay(){
  if(!isTravianShell()) return null;
  const buildQ=(((S.status&&S.status.queues)||{}).build)||[];
  const trainQ=(((S.status&&S.status.queues)||{}).train)||[];
  if(!buildQ.length&&!trainQ.length) return null;
  const wrap=el("div","training-queue-overlay");
  wrap.dataset.testid="training-queue-overlay";
  buildQ.slice(0,3).forEach(it=>{
    const bid=it.building_id||it.building||"?";
    const chip=el("span","build-queue-chip");
    chip.innerHTML=`🛠️ ${escHtml(bldName(bid)||bid)}`;
    wrap.appendChild(chip);
  });
  trainQ.slice(0,4).forEach(it=>{
    const unit=String(it.unit||it.unit_id||"militia");
    const n=Math.floor(Number(it.count||it.n||1));
    const chip=el("span","train-queue-chip");
    chip.innerHTML=`<span class="unit-sil unit-sil-${unit}"></span> ${n} ${escHtml(t({militia:"army.militia",archer:"army.archer",scout:"army.scout"}[unit]||"army.militia"))}`;
    wrap.appendChild(chip);
  });
  return wrap;
}

function mountTrainingQueueOverlay(parent){
  if(!parent) return;
  parent.querySelectorAll(".training-queue-overlay").forEach(e=>e.remove());
  const o=renderTrainingQueueOverlay();
  if(o) parent.appendChild(o);
}

window.openGameModal=openGameModal;
window.closeGameModal=closeGameModal;
window.openMapBottomSheet=openMapBottomSheet;
window.closeMapBottomSheet=closeMapBottomSheet;
window.renderTrainingQueueOverlay=renderTrainingQueueOverlay;
window.mountTrainingQueueOverlay=mountTrainingQueueOverlay;
