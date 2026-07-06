// UI Demo 60s Module: one-click onboarding script execution
// Executes demo flow steps automatically

// Helper functions (if not available globally)
if (typeof escapeHtml === 'undefined') {
  window.escapeHtml = function escapeHtml(s) {
    if (typeof s !== 'string') s = String(s || '');
    const div = document.createElement('div');
    div.textContent = s;
    return div.innerHTML;
  };
}

// State
let demoRunning = false;
let demoCancelRequested = false;
let demoSteps = [];
let demoCurrentStep = -1;

// Main render function
window.__ui_demo_60s_render = async function renderDemo60s(containerId) {
  const container = containerId ? document.getElementById(containerId) : window.__AURION_$("demo60sOut");
  if (!container) return;
  
  const pid = typeof uiGetPlayerId === 'function' ? uiGetPlayerId() : playerId();
  
  let html = '<div style="display:flex; flex-direction:column; gap:12px;">';
  
  html += '<div style="padding:12px; border:1px solid rgba(126,231,135,0.3); border-radius:8px; background:rgba(126,231,135,0.1);">';
  html += '<div style="font-weight:600; color:#7ee787; margin-bottom:8px;">🚀 Demo 60s Flow</div>';
  
  if (demoRunning) {
    html += '<div class="small" style="margin-bottom:8px; color:#fa0;">Running...</div>';
    html += `<button data-action="cancel_demo" style="font-size:12px; padding:6px 12px; background:#f00; color:#fff; border:none; border-radius:4px; cursor:pointer;">Cancel</button>`;
    
    // Progress list
    if (demoSteps.length > 0) {
      html += '<div style="margin-top:12px;"><div style="font-weight:600; margin-bottom:4px;">Progress:</div>';
      html += '<div style="display:flex; flex-direction:column; gap:4px;">';
      for (let i = 0; i < demoSteps.length; i++) {
        const step = demoSteps[i];
        const isCurrent = i === demoCurrentStep;
        const status = step.status || (isCurrent ? 'running' : i < demoCurrentStep ? 'ok' : 'pending');
        let statusIcon = '';
        let statusColor = '';
        if (status === 'ok') {
          statusIcon = '✓';
          statusColor = '#7ee787';
        } else if (status === 'fail') {
          statusIcon = '✗';
          statusColor = '#f00';
        } else if (status === 'running') {
          statusIcon = '⟳';
          statusColor = '#fa0';
        } else {
          statusIcon = '○';
          statusColor = '#888';
        }
        const stepTitle = step.title ? String(step.title) : 'Step ' + String(i + 1);
        html += `<div class="small" style="color:${statusColor};">${statusIcon} ${escapeHtml(stepTitle)}</div>`;
        if (step.error) {
          html += `<div class="small" style="opacity:.7; margin-left:16px;">Error: ${escapeHtml(String(step.error))}</div>`;
        }
      }
      html += '</div></div>';
    }
  } else {
    html += '<div class="small" style="margin-bottom:8px; opacity:.9;">Run a complete onboarding demo in 60 seconds</div>';
    html += `<button data-action="run_demo" data-player-id="${escapeHtml(pid)}" style="font-size:12px; padding:6px 12px; background:#7ee787; color:#000; border:none; border-radius:4px; cursor:pointer;">Run Demo 60s</button>`;
  }
  
  html += '</div>';
  
  // Last response
  html += '<div style="padding:12px; border:1px solid rgba(200,200,200,0.3); border-radius:8px; background:rgba(200,200,200,0.1);">';
  html += '<div style="font-weight:600; margin-bottom:8px;">Last Response:</div>';
  html += '<div id="demo60sResponse" class="small" style="font-family:monospace; white-space:pre-wrap; max-height:200px; overflow-y:auto; opacity:.8;"></div>';
  html += '</div>';
  
  html += '</div>';
  container.innerHTML = html;
  
  // Bind events
  if (typeof window.__ui_demo_60s_bind === 'function') {
    window.__ui_demo_60s_bind(container);
  }
};

// Bind click actions
window.__ui_demo_60s_bind = function bindDemo60s(rootEl) {
  const root = rootEl || window.__AURION_$("demo60sOut");
  if (!root || root.__demo60sBound) return;
  root.__demo60sBound = true;
  root.addEventListener('click', async (ev) => {
    const btn = ev.target && ev.target.closest ? ev.target.closest('button') : null;
    if (!btn) return;
    const act = btn.getAttribute('data-action');
    if (!act) return;
    
    if (act === 'run_demo') {
      const pid = String(btn.getAttribute('data-player-id') || '').trim();
      if (pid && typeof window.__ui_demo_60s_run === 'function') {
        await window.__ui_demo_60s_run(pid);
      }
      return;
    }
    
    if (act === 'cancel_demo') {
      if (typeof window.__ui_demo_60s_cancel === 'function') {
        window.__ui_demo_60s_cancel();
      }
      return;
    }
  });
};

// Run demo flow
window.__ui_demo_60s_run = async function runDemo60s(playerId) {
  if (demoRunning) {
    if (typeof uiShowBanner === 'function') uiShowBanner('info', 'Demo already running');
    return;
  }
  
  demoRunning = true;
  demoCancelRequested = false;
  demoSteps = [];
  demoCurrentStep = -1;
  
  try {
    // Fetch demo plan
    const planRes = await apiGet(`/api/game/demo/new_player_60s?player_id=${encodeURIComponent(playerId)}`);
    if (!planRes || planRes.status !== 200 || !planRes.data || !planRes.data.ok) {
      throw new Error('Failed to load demo plan: ' + (planRes?.data?.error || 'unknown'));
    }
    
    const plan = planRes.data;
    demoSteps = (plan.steps || []).map(s => ({ ...s, status: 'pending' }));
    
    // Update UI
    await window.__ui_demo_60s_render();
    const responseEl = window.__AURION_$('demo60sResponse');
    if (responseEl) responseEl.textContent = JSON.stringify(plan, null, 2);
    
    // Execute steps
    for (let i = 0; i < demoSteps.length; i++) {
      if (demoCancelRequested) {
        demoSteps[i].status = 'cancelled';
        break;
      }
      
      demoCurrentStep = i;
      demoSteps[i].status = 'running';
      await window.__ui_demo_60s_render();
      
      try {
        const step = demoSteps[i];
        
        if (step.kind === 'command') {
          // Submit command via /api/game/command
          const cmd = step.command;
          const cmdRes = await apiPost('/api/game/command', {
            type: cmd.type,
            player_id: cmd.player_id,
            payload: cmd.payload || {},
            client_request_id: cmd.client_request_id || `demo_${playerId}_${i}`,
          });
          
          if (cmdRes && cmdRes.status === 200) {
            demoSteps[i].status = 'ok';
          } else {
            demoSteps[i].status = 'fail';
            demoSteps[i].error = cmdRes?.data?.error || 'Command failed';
          }
          
          // Wait for tick to process
          await _waitForTick(playerId);
          
        } else if (step.kind === 'wait_ticks') {
          // Wait for specified ticks
          const ticks = Number(step.ticks || 1);
          for (let t = 0; t < ticks; t++) {
            if (demoCancelRequested) break;
            await _waitForTick(playerId);
          }
          demoSteps[i].status = 'ok';
          
        } else if (step.kind === 'fetch') {
          // Fetch URL
          const url = step.url || '';
          const method = (step.method || 'GET').toUpperCase();
          const body = step.body || {};
          
          let fetchRes;
          if (method === 'POST') {
            fetchRes = await apiPost(url, body);
          } else {
            fetchRes = await apiGet(url);
          }
          
          if (fetchRes && fetchRes.status === 200) {
            demoSteps[i].status = 'ok';
            demoSteps[i].result = fetchRes.data;
          } else {
            demoSteps[i].status = 'fail';
            demoSteps[i].error = fetchRes?.data?.error || 'Fetch failed';
          }
          
        } else if (step.kind === 'note') {
          // Just a note, skip
          demoSteps[i].status = 'ok';
        }
        
      } catch (e) {
        demoSteps[i].status = 'fail';
        demoSteps[i].error = String(e);
      }
      
      await window.__ui_demo_60s_render();
      
      // Small delay between steps
      await new Promise(resolve => setTimeout(resolve, 500));
    }
    
  } catch (e) {
    if (typeof uiShowBanner === 'function') uiShowBanner('error', 'Demo failed: ' + String(e));
    const responseEl = window.__AURION_$('demo60sResponse');
    if (responseEl) responseEl.textContent = 'Error: ' + String(e);
  } finally {
    demoRunning = false;
    demoCancelRequested = false;
    await window.__ui_demo_60s_render();
  }
};

// Cancel demo
window.__ui_demo_60s_cancel = function cancelDemo60s() {
  demoCancelRequested = true;
  if (typeof uiShowBanner === 'function') uiShowBanner('info', 'Demo cancellation requested');
};

// Helper: wait for tick to advance
async function _waitForTick(playerId) {
  // Poll /api/game/status to wait for tick advance
  const maxWait = 10000; // 10 seconds max
  const startTime = Date.now();
  let lastTick = null;
  
  while (Date.now() - startTime < maxWait) {
    if (demoCancelRequested) break;
    
    try {
      const statusRes = await apiGet(`/api/game/status?player_id=${encodeURIComponent(playerId)}`);
      if (statusRes && statusRes.status === 200 && statusRes.data) {
        const currentTick = Number(statusRes.data.tick || 0);
        if (lastTick !== null && currentTick > lastTick) {
          return; // Tick advanced
        }
        lastTick = currentTick;
      }
    } catch (e) {
      // Ignore errors, just wait
    }
    
    await new Promise(resolve => setTimeout(resolve, 500));
  }
}
