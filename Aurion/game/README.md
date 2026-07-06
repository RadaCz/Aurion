Aurion Game Layer

This is the **only** area where new gameplay work happens.
Core/Studio remain LOCKED.

## MVP (data-first)
- Workdir: `examples/game_workdir/`
- State files:
  - world.json
  - players.json
  - villages.json
  - commands.jsonl (append-only)
  - events.jsonl (append-only)
  - reports/ (generated)
  - dao/ (reserved)

## Run ticks
```bash
python -m game.mvp <workdir> --ticks 5
```

Or initialize:
```bash
python -m game.mvp <workdir> --init --seed 1 --ticks 1
```


## Legacy (deprecated)
The files `game/state.py`, `game/tick.py`, `game/__main__.py` are legacy scratch.
MVP truth is `game/mvp/*`.
