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

// Round 11 R11-0 (owner playtest 15.7.: "tile nejde vybrat, nebo vybereš,
// ale nejde poslat scout ani raid" — screenshot shows selected tile with
// no modal). Root cause was that openMapBottomSheet's defensive close
// set S._selClosed=true, so a background renderMap (~6s) that wiped
// $('#view').innerHTML — including .map-scene-full's child sheet — was
// blocked from restoring the sheet via world.js's auto-reopen guard.
// Fix: split sheet-DOM detach from the "user-closed" intent flag so
// openMapBottomSheet can cleanly recycle the sheet without flipping the
// flag; only USER-triggered closeMapBottomSheet touches _selClosed.
function _detachMapBottomSheetDOM(){
  document.querySelectorAll(".map-bottom-sheet.open").forEach(s=>{
    s.classList.remove("open");
  });
  document.body.classList.remove("map-detail-open");
}

function openMapBottomSheet(bodyHtml, title){
  _detachMapBottomSheetDOM();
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
  // Explicitly mark "not user-closed" so any follow-up renderMap will
  // restore the sheet if a wipe destroys the DOM element.
  if(typeof S!=="undefined") S._selClosed=false;
}

function closeMapBottomSheet(){
  _detachMapBottomSheetDOM();
  // Round 7 P1-4 legacy: keep the flag mirror for any residual reader.
  if(typeof S!=="undefined"){
    S._selClosed=true;
  }
  // R17: FSM is the source of truth for "sheet open vs closed" — closing
  // here transitions SHEET_OPEN → IDLE so afterRender won't re-project.
  // Guard against re-entry: MapSelectionFSM.close() calls
  // _detachMapBottomSheetDOM() which is idempotent, but let's still avoid
  // the recursion if we were already invoked FROM the FSM.
  if(typeof MapSelectionFSM!=="undefined" && MapSelectionFSM.state!=="IDLE"){
    MapSelectionFSM.close();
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
