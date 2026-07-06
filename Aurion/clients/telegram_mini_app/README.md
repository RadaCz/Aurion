# Telegram Mini App (MVP)

Mini app je **UI-only**. Nečte engine. Posílá intent JSON přes `Telegram.WebApp.sendData(...)`.
Bot intent přeloží a odpoví v chatu.

## Dev hosting (Windows-friendly)
Spusť lokální server:

```
RUN_MINI_APP.cmd 8088
```

Otevři v prohlížeči:
- http://127.0.0.1:8088/

### Telegram omezení (důležité)
Telegram mini app musí být na **veřejné URL** (HTTPS). Lokální `127.0.0.1` v Telegramu nepoběží.

Pro dev:
- použij tunnel (např. Cloudflare Tunnel / ngrok) a nasměruj na port 8088
- URL vlož do BotFather mini app nastavení

Kontrakt intentů je v `INTENTS.md`.
