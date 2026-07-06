# Concept Glossary (Aurion)

One page for newcomers: what words mean **in this repo**, not in general English.

| Term | Meaning here | Not the same as |
|------|----------------|-----------------|
| **truth** | State mutated only by `tick_runner.apply_command` + tick closure; persisted in workdir JSON/JSONL (`world.json`, `villages.json`, `commands.jsonl`, …). | UI display, reports, gates, or `status_cli` projections. |
| **canonical** | Deterministic JSON serialization (`aurion_core.canonical_json`) used for hashes, manifests, and proof bundles. | “Official” or “recommended” in product sense. |
| **proof** | Exportable artifact that replays or attests a run (`export_proof`, receipt bundles, golden baselines). | A pytest assertion or a gate verdict string. |
| **gate** | Automated verdict tool (`tools/*_gate_v1.py`) that runs a scripted checklist and returns PASS/FAIL for release readiness. | HTTP middleware or auth gate. |
| **legacy** | Pre-v666 paths kept for compatibility (`web_ui/`, duplicate API routes on allowlist, old `.cmd` launchers). | Broken or deprecated without replacement. |
| **play** | Shipped first-session client: `aurion_web/play.html` + `/api/game/status` player_flow. | `clients/game_api/web_ui` (dev/telegram twin). |
| **studio** | Order/receipt product surface under `studio/` (demo orders, receipt HTML). | In-game village builder. |
| **alpha** | Optional modules under `game/alpha/` (expeditions, heroes extras) — may be flag-gated. | Production-ready label. |
| **mvp** | Core Travian-like loop under `game/mvp/` (`tick_runner`, economy, combat, quests). | Minimal prototype only; this is the main engine. |
| **commands** | Typed entries in `game/mvp/commands.py` `COMMAND_SET`; applied in `tick_runner.apply_command`. | HTTP POST bodies or quick-action URLs (those *emit* commands). |
| **reports** | Human-readable outcomes (`reports/`, `player_feed`, LAR) derived after commands complete. | Source of truth for mutations. |
| **runtime artifact** | Generated under workdir (`ops/`, `tmp/`, `game_work_world_v1/`, gate JSON outputs). Safe to delete for clean rerun. | Source code. |
| **read model** | `status_cli`, `player_flow_v1`, `*_surface_v1` — compose UI/API responses without writing truth. | tick_runner. |
| **API adapter** | `clients/game_api/service.py` (+ extracted `*_route.py`) — HTTP → commands/status reads. | Game rules. |

## Quick decision tree

1. **Change game rules?** → `commands.py` + `tick_runner` (+ golden plan if truth path).
2. **Change what player should do next?** → `player_flow_v1.py` / `*_surface_v1.py`.
3. **Change HTTP shape?** → extract route module; 1–2 line hook in `service.py` ([SERVICE_PY_RULES.md](SERVICE_PY_RULES.md)).
4. **Change first-session UI?** → `aurion_web/play.html`.
5. **Ship check?** → relevant `tools/*_gate_v1.py` + `AURION.cmd verify`.
