# Mini App Intent Contract (MVP)

Mini app nikdy přímo nevolá engine. Posílá **intent JSON** přes `Telegram.WebApp.sendData(...)`.
Bot intent přeloží na engine command (nebo read-only odpověď).

## Identita (jedna pravda)
- `player_id = "tg_<telegram_user_id>"`
- `client_request_id = "tgmsg_<chat_id>_<message_id>"`

## Intents (MVP)

### 0) start (idempotent)
```json
{"intent":"start","village_name":"Alpha"}
```
Bot provede onboarding:
- ensure player exists
- pokud hráč nemá vesnici, zapíše engine command `FOUND_VILLAGE`
- pokud už vesnici má, je to `noop`


### 1) status (read-only)
```json
{"intent":"status"}
```
Bot odpoví v chatu textovým statusem (tick, vesnice, zdroje, fronty).

### 2) build
```json
{"intent":"build","building":"hq"}
```
Mapuje na engine command `BUILD` (payload obsahuje building).

### 3) train
```json
{"intent":"train","unit":"militia","count":5}
```
Mapuje na `TRAIN`.

### 4) send
```json
{"intent":"send","from_village_id":"v1","to_village_id":"v2","troops":{"militia":5}}
```
Mapuje na `ATTACK`.

### 5) reports (read-only)
```json
{"intent":"reports"}
```
Bot vypíše list reportů relevantních pro hráče.

### 6) report_show (read-only)
```json
{"intent":"report_show","report_id":"battle_...json"}
```
Bot vypíše detail reportu.

## Error handling (MVP)
- nevalidní JSON / neznámý intent → bot odpoví chybou
- chybějící pole → bot odpoví chybou
