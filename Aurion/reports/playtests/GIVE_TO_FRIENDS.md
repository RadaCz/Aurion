# Give Aurion to Friends — 5 testers × 15 minutes

**Send them this page.** You run the server; they only need a browser.

---

## For you (facilitator) — 2 minutes setup

```powershell
cd Aurion
AURION.cmd play
```

This starts the game on your PC and opens:

**http://127.0.0.1:8080/play.html?onboard=1**

Share that URL on the **same Wi‑Fi/LAN** (replace `127.0.0.1` with your machine IP if remote) **or** have them sit at your machine.

Optional: `AURION.cmd verify` first if you changed code today.

### Public tunnel (friends not on your LAN)

```powershell
AURION.cmd play
# In another terminal:
RUN_TUNNEL_TRUTH.cmd
```

Share the **https** URL from the tunnel output. Testers open `/play.html?onboard=1` on that URL.

Before sharing publicly, run:

```powershell
python -m tools.public_game_prefix_asset_gate_v1
```

---

## For your friend (tester)

You are playing an **early alpha** strategy game inspired by Travian. Things will look rough — we want honest feedback, not politeness.

### Before you start

- Use **Chrome or Edge**, normal window (not required: incognito).
- Language: **EN | CS** toggle top-right.
- A **5-step tour** appears — follow it or click **Skip tour**.

### 15-minute script

| Min | Do this | You should see |
|-----|---------|----------------|
| 0–2 | Read the tour; watch resources tick | Gold resource bar, Village tab |
| 2–5 | **Build a Farm** (Village → Fields, or gold **Now** button right) | Build queue left rail |
| 5–8 | **Army** tab → train militia → pick squad | Train queue chip |
| 8–11 | **Map** → scout a nearby tile → raid NPC camp | March chip; battle report |
| 11–15 | **Quests** → claim reward; **Reports** → read last fight | Reward toast; report text |

### Screenshot us (3 images)

1. Village **Fields** view (full screen)
2. **Map** with a tile selected (coords visible)
3. **Reports** or victory overlay after first raid

### Feedback checklist (copy into chat)

- [ ] I always knew what to click next (Y/N)
- [ ] The village looked like a game, not a spreadsheet (1–5)
- [ ] Map coordinates made sense (Y/N)
- [ ] First fight felt fair (Y/N)
- [ ] I found quest rewards without help (Y/N)
- [ ] Stuck with no enabled action? (Y/N — **say where**)
- [ ] Fun rating 1–5
- [ ] One sentence: what felt worst?

---

## Known limitations (honest)

- **Guest only** — no real account yet; progress is local to this browser session.
- **Art** — illustrated SVG placeholders, not Travian-level sprites.
- **Alliance / mafia / DAO** — partial UI; ignore if confusing.
- **Mobile** — works but desktop is better.
- **No sound required** — optional browser beeps only.

---

## If something breaks

- Red toast = server rejected action (tell us the exact text).
- **502 / blank screen** — facilitator: close game, run `AURION.cmd play` again.
- Reset tour: open `play.html?onboard=reset`

---

## After all 5 sessions

Facilitator runs:

```powershell
python -m tools.human_playtest_triage_v1 --answers reports/manual_playtest_packet/manual_playtest_answers_v706.json
```

Checklist: [HUMAN_PLAYTEST_v706_TCF8_EN.md](HUMAN_PLAYTEST_v706_TCF8_EN.md)

Fix **P0 only** before the next wave.
