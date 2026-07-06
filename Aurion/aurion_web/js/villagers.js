"use strict";
/* Fáze 4 — Travian-style worker allocation (VILLAGER_ALLOCATE) */
const FIELD_RESOURCE_MAP={
  lumberyard:"wood", clay_pit:"clay", iron_mine:"iron", crop_field:"food", farm:"food"
};

function villagersEnabled(){
  const cfg=(S.status&&S.status.villagers_cfg)||{};
  return cfg.enabled===true;
}

function currentAllocPercents(){
  const vill=(S.status&&S.status.village&&S.status.village.villagers)||null;
  const am=(vill&&vill.alloc_milli)||{};
  const toPct=k=>Math.max(0,Math.min(100,Math.floor(Number(am[k]||0)/10)));
  return {wood:toPct("wood"),clay:toPct("clay"),iron:toPct("iron"),food:toPct("food")};
}

function fieldWorkerShareLabel(fieldId){
  const res=FIELD_RESOURCE_MAP[fieldId];
  if(!res||!villagersEnabled()) return "";
  const a=currentAllocPercents();
  const pct=a[res]||0;
  if(!pct) return "";
  return t("villager.fieldShare",{res:resName(res),n:pct});
}

async function submitVillagerAlloc(w,c,i,f){
  if(S.busy||!statusHasVillage()) return;
  const vid=(S.status&&S.status.village_id)||(S.sess&&S.sess.village_id);
  if(!vid) return;
  S.busy=true;
  try{
    await apiPostConfirm("/api/game/command",{
      type:"VILLAGER_ALLOCATE",
      payload:{village_id:vid,alloc:{wood:w,clay:c,iron:i,food:f}}
    });
    toast(t("villager.allocSaved"));
    setTimeout(()=>refresh(true),900);
  }catch(e){ toast(t("villager.allocErr",{msg:e.message}),true); }
  finally{ S.busy=false; }
}

function renderWorkerAllocPanel(){
  if(!villagersEnabled()) return "";
  const vill=(S.status&&S.status.village&&S.status.village.villagers)||{};
  const total=Number(vill.total||0);
  const a=currentAllocPercents();
  const rows=["wood","clay","iron","food"].map(k=>{
    const ic={wood:"🪵",clay:"🧱",iron:"⛏",food:"🌾"}[k];
    return `<div class="worker-alloc-row" data-testid="worker-row-${k}">
      <span>${ic} ${escHtml(resName(k))}</span>
      <input type="range" min="0" max="100" value="${a[k]}" data-alloc="${k}" data-testid="worker-slider-${k}"/>
      <b class="worker-val" data-for="${k}">${a[k]}%</b>
    </div>`;
  }).join("");
  return `<div class="worker-alloc-panel" data-testid="worker-alloc-panel">
    <div class="legend"><b>${t("villager.panelTitle")}</b> <span class="hint">· ${t("villager.total",{n:total})}</span></div>
    ${rows}
    <button type="button" class="btn gold sm" style="width:100%;margin-top:8px" data-testid="worker-alloc-save">${t("villager.saveAlloc")}</button>
  </div>`;
}

function wireWorkerAllocPanel(root){
  if(!root) return;
  const panel=root.querySelector('[data-testid="worker-alloc-panel"]');
  if(!panel) return;
  const read=()=>{
    const out={wood:0,clay:0,iron:0,food:0};
    panel.querySelectorAll("input[data-alloc]").forEach(inp=>{
      out[inp.dataset.alloc]=Number(inp.value)||0;
    });
    return out;
  };
  panel.querySelectorAll("input[data-alloc]").forEach(inp=>{
    inp.oninput=()=>{
      const k=inp.dataset.alloc;
      const lbl=panel.querySelector('.worker-val[data-for="'+k+'"]');
      if(lbl) lbl.textContent=(Number(inp.value)||0)+"%";
    };
  });
  const save=panel.querySelector('[data-testid="worker-alloc-save"]');
  if(save){
    save.onclick=()=>{
      const a=read();
      let sum=a.wood+a.clay+a.iron+a.food;
      if(sum!==100){
        const scale=100/Math.max(1,sum);
        a.wood=Math.round(a.wood*scale); a.clay=Math.round(a.clay*scale);
        a.iron=Math.round(a.iron*scale); a.food=100-a.wood-a.clay-a.iron;
      }
      submitVillagerAlloc(a.wood,a.clay,a.iron,a.food);
    };
  }
}

function renderRallyPointStrip(){
  const travels=typeof activeTravels==="function"?activeTravels():[];
  const exp=(typeof travelingExpedition==="function")?travelingExpedition():null;
  if(!travels.length&&!exp.length) return null;
  const wrap=el("div","village-rally-strip");
  wrap.dataset.testid="village-rally-strip";
  if(exp){
    const eta=Math.max(0,Number(exp.arrive_tick||0)-Number((S.status&&S.status.tick)||0));
    const chip=el("span","rally-chip outbound expedition-rally-chip",`🧭 ${t("expedition.heroTraveling")} · ${t("common.ticks",{n:eta})}`);
    chip.onclick=()=>switchTab("map");
    wrap.appendChild(chip);
  }
  travels.forEach(tr=>{
    const inbound=Number(tr.to_x)===Number((S.status&&S.status.village||{}).x)&&Number(tr.to_y)===Number((S.status&&S.status.village||{}).y);
    const cls="rally-chip "+(inbound?"inbound":"outbound");
    const chip=el("span",cls,`${travelTroopIcon(tr)} ${formatTravelLine(tr)}`);
    chip.onclick=()=>{ switchTab("map"); if(tr.to_x!=null) centerMapOnTile(tr.to_x,tr.to_y); };
    wrap.appendChild(chip);
  });
  return wrap;
}

window.renderWorkerAllocPanel=renderWorkerAllocPanel;
window.wireWorkerAllocPanel=wireWorkerAllocPanel;
window.renderRallyPointStrip=renderRallyPointStrip;
window.fieldWorkerShareLabel=fieldWorkerShareLabel;
window.villagersEnabled=villagersEnabled;
