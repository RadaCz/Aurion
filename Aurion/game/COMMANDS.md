# Aurion Game — Command Contract (MVP)
## Telegram identity mapping (canonical)

- **player_id** is derived from Telegram user id:

  `player_id = "tg_<telegram_user_id>"`

This is the single source of truth for Telegram clients.

## client_request_id (idempotency)

- For Telegram bot messages:

  `client_request_id = "tgmsg_<chat_id>_<message_id>"`

- For other clients (mini-app/web): a client-side monotonic sequence or UUID is allowed, but must be stable under retries.



Clients (Telegram/web) **only write commands** into `commands.jsonl` (append-only).
The engine validates and applies them deterministically.

## Common fields

Each command is a JSON object:

- `schema`: `"command_v0"`
- `id`: string (unique)
- `tick`: int (tick when the command is applied)
- `player_id`: string
- `type`: `FOUND_VILLAGE` | `BUILD` | `TRAIN` | `ATTACK`
- `client_request_id`: optional string (idempotency key per player)
- `payload`: object

Ordering invariant: commands are appended in non-decreasing `tick` order. If a writer violates this, the tick runner fails.

## Idempotency

If `client_request_id` repeats for the same `player_id`, the engine performs **NOOP** and returns the stored original result.

## Commands

### FOUND_VILLAGE
Payload:
- `x` (int), `y` (int)
- `name` (string)

Example:
```json
{"schema":"command_v0","id":"cmd1","tick":0,"player_id":"p1","type":"FOUND_VILLAGE","client_request_id":"req-1","payload":{"x":10,"y":10,"name":"Home"}}
```

### BUILD
Payload:
- `village_id` (string)
- `building` (string)
- `level` (int)

Example:
```json
{"schema":"command_v0","id":"cmd2","tick":0,"player_id":"p1","type":"BUILD","client_request_id":"req-2","payload":{"village_id":"v_000001","building":"farm","level":1}}
```

### TRAIN
Payload:
- `village_id` (string)
- `unit` (string)
- `count` (int)

Example:
```json
{"schema":"command_v0","id":"cmd3","tick":1,"player_id":"p1","type":"TRAIN","client_request_id":"req-3","payload":{"village_id":"v_000001","unit":"militia","count":5}}
```

### ATTACK
Payload:
- `from_village_id` (string)
- `to_village_id` (string)
- `squad` (object unit->count)

Example:
```json
{"schema":"command_v0","id":"cmd4","tick":2,"player_id":"p1","type":"ATTACK","client_request_id":"req-4","payload":{"from_village_id":"v_000001","to_village_id":"v_000002","squad":{"militia":5}}}
```

## Errors

Machine-readable errors are raised as `GameError(code, message)`; codes live in `game/errors.json`.