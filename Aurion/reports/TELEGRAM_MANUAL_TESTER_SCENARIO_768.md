# Telegram Manual Tester Scenario (Patch 768)

For a tester on a phone. Play the Telegram mini app for ~10 minutes and tell us
if the mobile experience holds up.

## Before you start
- Telegram mini app served (see `clients/telegram_mini_app/serve.py`).
- Open the mini app from the Telegram bot (or the served URL in a mobile browser).

## Do this, in order
1. Start / bootstrap a player.
2. Open your **profile** and **village**. Can you read your resources on a phone
   screen without zooming?
3. Open the **map**. Tap a tile. Is the tile info readable?
4. Do one **action** (build / research / expedition).
5. Open the **Last Action Report**. Does it explain what happened?
6. Open **Export Proof**.
7. Try the **Portal** and **Studio** links — do they take you somewhere real?

## Tell us
- Did anything feel broken or cramped on mobile?
- Were the texts too long or full of jargon?
- Did an error ever show a raw code instead of a sentence?

## Do NOT report these (intentionally not finished)
Same limits as the web build — PvP/DAO depth, stubbed Studio payments, shallow
Hero/Mafia/Research. Full list: `reports/KNOWN_LIMITATIONS_ALPHA.md`.

## How to file it
Drop a JSON file into `reports/alpha_feedback/` with `area: "telegram"`.
