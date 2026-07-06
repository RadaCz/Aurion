# V27 Next Steps

Recommended v28: `MANUAL_BROWSER_CONSOLE_CAPTURE_TRIAGE`.

Now the known public `/game/` asset path 404 causes are guarded statically. The next useful truth is a short manual browser run with DevTools open.

## Run order

1. Start local truth or tunnel truth:
   - `RUN_LOCAL_ONLINE_TRUTH.cmd`
   - or `RUN_TUNNEL_TRUTH.cmd "https://<real-ngrok-url>" hold`
2. Open `/game/` in a private browser window.
3. Open DevTools Console + Network.
4. Hard refresh.
5. Click through Village / Map / Quests / Reports / More.
6. Record any remaining red console rows.
7. Classify:
   - P0: blocks play or breaks a main scene.
   - P1: real console error or missing player feedback.
   - P2: noise/cosmetic warning.

## Do not do in v28

- token
- NFT
- DAO treasury
- payment
- new combat
- new Guardian
- n8n
- big service.py rewrite
- tick_runner.py rewrite
- new daemon

Fix only real P0/P1 browser-truth issues.
