"""One-shot extractor: play.html monolith -> play.css + js modules + shell (Sprint V0)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / "aurion_web" / "play.html"
text = PLAY.read_text(encoding="utf-8")

css_m = re.search(r"<style>(.*?)</style>", text, re.DOTALL)
script_m = re.search(r'<script>\s*"use strict";(.*?)</script>', text, re.DOTALL)
if not css_m or not script_m:
    raise SystemExit("Could not parse play.html")

css = css_m.group(1).strip()
script = script_m.group(1).strip()
lines = script.splitlines()

# Line-based splits (0-indexed within script body, matching original play.html structure).
MARKERS = {
    "store_end": "function pid()",
    "api_end": "/* ---------- Session flow + presentation tempo ---------- */",
    "shell_end": "function retentionSurface()",
    "attention_end": "/* ---------------- FIRST SESSION CLARITY (plan + reward + next step) ---------------- */",
    "first_session_end": "/* ---------------- ONBOARDING COACH ---------------- */",
    "coach_end": "/* ---------------- VILLAGE ---------------- */",
    "village_end": "/* ---------------- ARMY ---------------- */",
    "army_end": "/* ---------------- MAP ---------------- */",
    "world_end": "/* ---------------- QUESTS ---------------- */",
    "quests_end": "/* ---------------- REPORTS ---------------- */",
    "reports_end": "/* ---------------- tabs ---------------- */",
}

def find_line(prefix: str) -> int:
    for i, ln in enumerate(lines):
        if ln.strip().startswith(prefix) or prefix in ln:
            return i
    raise KeyError(prefix)

idx = {k: find_line(v) for k, v in MARKERS.items()}

chunks = {
    "store.js": lines[: idx["store_end"]],
    "api.js": lines[idx["store_end"] : idx["api_end"]],
    "shell.js": lines[idx["api_end"] : idx["shell_end"]],
    "attention.js": lines[idx["shell_end"] : idx["attention_end"]],
    "first_session.js": lines[idx["attention_end"] : idx["first_session_end"]],
    "coach.js": lines[idx["first_session_end"] : idx["coach_end"]],
    "village.js": lines[idx["coach_end"] : idx["village_end"]],
    "army.js": lines[idx["village_end"] : idx["army_end"]],
    "world.js": lines[idx["army_end"] : idx["world_end"]],
    "quests.js": lines[idx["world_end"] : idx["quests_end"]],
    "reports.js": lines[idx["quests_end"] : idx["reports_end"]],
    "app.js": [],
}

# app.js: creditCombat, refresh, boot, flow action, tabs — pulled from shell tail if present
app_tail = []
for i, ln in enumerate(lines):
    if ln.strip().startswith("async function creditCombat"):
        app_tail = lines[i:idx["reports_end"]]
        break
if not app_tail:
    raise SystemExit("creditCombat not found for app.js split")

# Remove app-only parts from shell.js if they leaked in
shell_lines = chunks["shell.js"]
cut = None
for i, ln in enumerate(shell_lines):
    if ln.strip().startswith("async function creditCombat"):
        cut = i
        break
if cut is not None:
    chunks["shell.js"] = shell_lines[:cut]

chunks["app.js"] = app_tail + lines[idx["reports_end"] :]

js_dir = ROOT / "aurion_web" / "js"
js_dir.mkdir(parents=True, exist_ok=True)

header = '"use strict";\n'
for name, body in chunks.items():
    content = header + "\n".join(body).strip() + "\n"
    (js_dir / name).write_text(content, encoding="utf-8")

# Append gameShell grid to CSS (V0 layout hook, strips hidden in V1).
shell_css = """

/* ---------- Sprint V0/V1 game shell grid ---------- */
.game-shell{
  display:grid;
  grid-template-columns:minmax(200px,240px) minmax(0,1fr) minmax(220px,300px);
  gap:12px;
  align-items:start;
  min-height:calc(100vh - 120px);
}
@media(max-width:1024px){
  .game-shell{grid-template-columns:1fr;}
  .activity-rail,.attention-rail{order:2;}
  .primary-scene{order:1;}
}
.activity-rail,.attention-rail{font-size:12px;}
.primary-scene{min-width:0;}
.legacy-strips{display:none;}
.game-shell.legacy-on .legacy-strips{display:block;}
"""
(ROOT / "aurion_web" / "play.css").write_text(css + shell_css, encoding="utf-8")

html_body = re.search(r"<body>(.*?)</body>", text, re.DOTALL)
if not html_body:
    raise SystemExit("no body")

# Build shell HTML
shell = """<!doctype html>
<html lang="cs">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />
<title>AURION — Strategy</title>
<link rel="stylesheet" href="play.css" />
</head>
<body>
<div class="topbar"><div class="row" id="topRow">
  <div class="brand">AURION<small>STRATEGY</small></div>
  <div class="resbar" id="resbar"></div>
  <div class="pill" id="tickPill">⏱ <b id="tickV">—</b></div>
  <div class="pill" id="mePill">👤 <b id="meV">…</b></div>
  <a class="cta" id="studioCta" href="/studio/?utm_source=game" target="_blank">⚡ Aurion Studio</a>
</div></div>

<div class="wrap">
  <div id="gameShell" class="game-shell legacy-on">
    <aside id="activityRail" class="activity-rail panel" aria-label="Queue and movement">
      <div class="panelhead"><h2 style="font-size:14px">⏳ Fronta</h2></div>
      <div id="activityRailBody" class="lead" style="font-size:12px;margin:0">Stavba a pochody se zobrazí zde (V1).</div>
    </aside>
    <main id="primaryScene" class="primary-scene">
      <div class="legacy-strips">
        <div id="coach" class="coach" style="display:none"></div>
        <div id="flowRail" class="flow-rail" style="display:none"></div>
        <div id="situationPanel" class="situation-hero" style="display:none"><div id="flowboard"></div></div>
        <div id="retentionStrip" class="retention-strip" style="display:none"></div>
        <div id="socialStrip" class="social-strip" style="display:none"></div>
        <div id="actBadge" class="act-badge" style="display:none"></div>
        <div id="midgameStrip" class="midgame-strip" style="display:none"></div>
        <div id="seasonStrip" class="season-strip" style="display:none"></div>
        <div id="govStrip" class="gov-strip" style="display:none"></div>
        <div id="first10MinPlan" class="firstplan panel-secondary" style="display:none"></div>
        <div id="playerFirstRewardPanel" class="panel-secondary" style="display:none"></div>
        <div id="nextStepPanel" class="panel-secondary" style="display:none"></div>
      </div>
      <div class="tabs" id="tabs">
        <div class="tab on" data-tab="village"><span class="ic">🏰</span> Village</div>
        <div class="tab" data-tab="map"><span class="ic">🗺️</span> Map</div>
        <div class="tab" data-tab="army"><span class="ic">⚔️</span> Army</div>
        <div class="tab" data-tab="quests"><span class="ic">📜</span> Quests <span class="badge" id="qBadge" style="display:none">0</span></div>
        <div class="tab" data-tab="reports"><span class="ic">📈</span> Reports</div>
      </div>
      <div id="view">
        <div class="boot"><div class="spin"></div><div id="bootMsg" style="color:var(--ink2)">Founding your village…</div></div>
      </div>
    </main>
    <aside id="attentionRail" class="attention-rail panel" aria-label="Now and threats">
      <div class="panelhead"><h2 style="font-size:14px">⚡ Teď</h2></div>
      <div id="attentionRailBody" class="lead" style="font-size:12px;margin:0">Hlavní akce a hrozby (V3).</div>
    </aside>
  </div>
  <div id="victoryMoment" class="victory-overlay" style="display:none" onclick="if(event.target===this)dismissVictory()"></div>
  <div id="sessionSummaryModal" class="session-summary-overlay" style="display:none" onclick="if(event.target===this)dismissSessionSummary()"></div>
  <div id="daoVoteModal" class="dao-vote-overlay" style="display:none" onclick="if(event.target===this)dismissDaoVoteModal()"></div>
  <div class="foot">Aurion — deterministic strategy organism · <span id="vid">—</span> · API <span id="apiState">…</span></div>
</div>
<div class="toast" id="toast"></div>

<script src="js/store.js"></script>
<script src="js/api.js"></script>
<script src="js/shell.js"></script>
<script src="js/attention.js"></script>
<script src="js/first_session.js"></script>
<script src="js/coach.js"></script>
<script src="js/village.js"></script>
<script src="js/army.js"></script>
<script src="js/world.js"></script>
<script src="js/quests.js"></script>
<script src="js/reports.js"></script>
<script src="js/app.js"></script>
</body>
</html>
"""

PLAY.write_text(shell, encoding="utf-8")
print(f"Wrote play.css ({len(css)} chars), {len(chunks)} js modules, shell play.html")
