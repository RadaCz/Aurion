"use strict";
/* Travian Shell v2 — scene chrome only (no rail collapse) */
function enableGamePlayMode(){
  document.body.classList.add("game-play");
}

function applySceneChrome(tab){
  document.body.classList.toggle("game-scene-village", tab==="village");
  document.body.classList.toggle("game-scene-map", tab==="map");
  document.body.classList.toggle("game-scene-army", tab==="army");
  document.body.classList.toggle("game-scene-reports", tab==="reports");
}

window.enableGamePlayMode=enableGamePlayMode;
window.applySceneChrome=applySceneChrome;
