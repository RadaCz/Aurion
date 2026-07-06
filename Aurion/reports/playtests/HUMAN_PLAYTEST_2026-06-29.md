# Human + browser playtest — 2026-06-29 (v706/v708)

> Session: fresh guest · `play.html?onboard=1&v=v706` · EN  
> Automated gate: `GOLDEN_LOOP_BROWSER_PASS` (47s, temp stack)  
> Manual: Cursor browser on `:8080` (launcher exited after boot — map died mid-session)

## Verdict

| Gate | Result |
|------|--------|
| Golden loop (automated) | **PASS** |
| Travian Core Feel (human 5 min) | **NEEDS_POLISH** |
| Hand to friends | **NO** (dual CTA + HUD noise remain) |

---

## Checklist

| Step | Result | Notes |
|------|--------|-------|
| Launch / village spawn | OK | Founding village → field ring visible |
| First screen clarity | PARTIAL | Onboard STEP 1 blocks; after skip, ring + task readable |
| Build farm | OK | Quick-build via taskmaster; 6× Crop Field Lv1 +35/tick |
| Taskmaster 4-line copy | OK | Cost / Time / Result visible (v708) |
| Single primary CTA | PARTIAL | Early: gold Build + gold Claim; later: one gold Build Warehouse |
| Field cards (no art) | OK | Name + Lv + prod on ring; BUILD + cost on empty slots |
| Fields/Village toggle | OK | Compact pill bottom-center |
| Build queue truth | FAIL | Task shows "2 ticks left" but queue panel "No build in progress" |
| Map load | OK (gate) / FAIL (manual) | Gate: 389 tiles; manual: server down → "Failed to fetch" |
| Army soft-lock | OK | Gate: `locked_pre_barracks` |
| Reports / replay | NOT RUN | Session ended before raid (server exit) |
| Victory/defeat truth | NOT RUN | No combat in manual session |

---

## What feels better (v708)

- Field ring reads as **economy board** — green `+35/tick`, yellow BUILD cards
- Taskmaster is **player copy**, not audit (`Cost:` / `Time:` / `Result:`)
- Resource bar **Need: N ✓** helps affordance
- Claim reward demoted to outline on warehouse step (one gold CTA)

---

## P0 still visible

1. **Dual gold CTAs** on first task (Build Farm + Claim reward) — pick one primary
2. **HUD noise** — 💤 Keys 🔔 chips compete with task panel
3. **Build queue vs task timer** — contradictory empty queue + "2 ticks left"
4. **Onboard overlay** on `?onboard=1` — fine for tutorial, blocks first-impression test

---

## Commands used

```powershell
python -m tools.play_launcher_v1          # :8080 (exited ~11s — keep running for manual)
python -m tools.golden_loop_browser_gate_v1 --screenshot   # PASS
```

**Tip for next playtest:** keep `AURION.cmd play` running; Ctrl+F5 on play.html; skip onboard or use clean guest without `?onboard=1`.
