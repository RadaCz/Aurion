# Aurion — Friend Tester Guide

Thanks for testing Aurion! This is an early **closed alpha**. It is not a
finished game or a finished product — it is a first build we want a real person
to open and understand. Please spend ~15 minutes and tell us where you got
confused.

---

## 1. What to open

The operator starts the game with `AURION.cmd play`, then open this address in your browser (or the link the operator sent you):

```
http://127.0.0.1:8080/play.html
```

## 2. What to click

**Game (the strategy world):**
1. Go through the first-run setup (name → faction) — you get a village on a map.
2. Follow the golden task on the right (build, then train).
3. Open the **map** and click a nearby tile — scout it, then raid it.
4. Open **Reports** — every action gives a short readable report with a next hint.

**Studio (the order service):**
1. Go back to the Portal and click **Open Studio**.
2. Look at the **product catalog**.
3. Create a **demo order**.
4. Open the **receipt** — check the download buttons and the proof/hash.

## 3. What you should see

- A village with resources that change over time.
- Every action gives you a short, readable report ("what happened + next hint").
- The map reacts when you click tiles.
- The Studio gives you a receipt with a verifiable hash.

## 4. What to send back

Tell us, in plain words:
- Where did you get stuck or confused?
- Did anything not do what you expected?
- Did any screen feel empty or unclear?

You can write it however you like — plain words beat forms. The operator's
15-minute protocol lives in `reports/playtests/HUMAN_PLAYTEST_15MIN_V669.md`.

## 5. What is NOT done yet (please don't report these as bugs)

- **PvP** is a basic resolver — no live matchmaking.
- **DAO** is a basic parameter vote — no full governance screen.
- **Studio payments** are simulated — no real money, no real delivery.
- **Telegram** version exists but the web is the main client.
- **Mafia / Hero / Research** are wired but shallow (depth is in progress).
- There is **no public launch** and **no economy / token / payments**.

Thank you — your confusion is the most useful thing you can give us.
