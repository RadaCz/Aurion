# Windows Dev Loop (jedna pravda)

Tři okna. Každé okno nech běžet (nezavírat).

## Okno 1: Ticker (svět se hýbe sám)
```
RUN_GAME_TICKER.cmd .\examples\game_workdir 10
```

## Okno 2: Telegram Bot (překladač příkazů → commands.jsonl)
Nejdřív nastav token:
```
set TELEGRAM_BOT_TOKEN=...
RUN_TELEGRAM_BOT.cmd .\examples\game_workdir
```

## Okno 3: Mini App dev hosting (lokální)
```
RUN_MINI_APP.cmd 8088
```

Poznámky:
- Bot **nikdy** netickuje svět.
- Ticker **nikdy** neřeší Telegram.
- Mini app je UI; posílá intent → bot; odpovědi chodí do chatu (MVP).
