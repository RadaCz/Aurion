# External playtest protocol (v2 — 2026-07-12)

> v1 of this protocol described the legacy flow (Aurion_PUBLIC_DEMO.zip, RUN_BETA.cmd,
> "Auto 60s" and "SUPPORT BUNDLE" buttons). Those surfaces live only in the legacy twin
> client and are unreachable from the canonical `play.html` product — following v1 today
> would strand every tester. This v2 matches the verified tester-packet flow.

## Sequence (gate A2)

1. **Wave 1 — 3 quiet playtests.** One person at a time, no coaching. Fix only hard
   blockers during the wave; log everything else so later testers see the same product.
2. After wave 1: fix at most the **top 3 repeated problems**.
3. **Wave 2 — 3 to 5 new people.** Then decide about a closed alpha.

## What to send a tester

Generate a fresh packet (verified working 2026-07-11):

```powershell
python -m tools.tester_packet_export_v1 --tester-id <name> --tick 0 --out-dir out
```

The zip already contains everything the tester needs: `README_QUICKSTART.txt`,
`FRIEND_TESTER_GUIDE.md`, `docs/10_MIN_PLAYTEST.md`, the product scope lock and a
feedback JSON template.

## What the tester does

1. Unzip, follow `README_QUICKSTART.txt` (launch → `play.html`, Start as guest).
2. Play ~10 minutes along `docs/10_MIN_PLAYTEST.md`.
3. Fill the feedback template and send it back.

## What you watch for (one row per tester)

| Signal | Evidence |
|--------|----------|
| Orientation | Names their first task unprompted |
| Decision | Understands cost and time before clicking |
| Conflict | Can say why they scout or attack |
| Consequence | Explains a battle report in their own words |
| Motivation | Picks a next action without instruction |
| Return | Comes back, or gives a concrete reason why not |

Also note the exact moment anyone stalls for more than 60 seconds — that place is a
bug in the funnel even if nothing crashed.
