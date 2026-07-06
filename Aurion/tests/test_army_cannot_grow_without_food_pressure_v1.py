from __future__ import annotations

import json
import tempfile
from pathlib import Path

from game.client_writer import write_command
from game.mvp.demo_seed import seed_demo
from game.mvp.tick_runner import init_workdir, run_tick


def test_army_cannot_grow_without_food_pressure_v1() -> None:
    with tempfile.TemporaryDirectory() as td:
        init_workdir(td, seed=7, season_length_ticks=10)
        seed_demo(td)

        villages_p = Path(td, "villages.json")
        villages = json.loads(villages_p.read_text(encoding="utf-8"))
        vmap = villages.get("villages") if isinstance(villages.get("villages"), dict) else {}
        vids = sorted(vmap.keys())
        assert vids
        vid = ""
        for k in vids:
            v = vmap.get(k)
            if isinstance(v, dict) and str(v.get("owner_id") or "") == "tg_1":
                vid = str(k)
                break
        assert vid
        v1 = vmap[vid]
        # Create a food deficit situation: existing troops but food at 0.
        v1.setdefault("troops", {})
        v1["troops"]["militia"] = 5
        v1.setdefault("resources", {})
        v1["resources"]["food"] = 0
        villages_p.write_text(json.dumps(villages, sort_keys=True) + "\n", encoding="utf-8")

        res = write_command(
            td,
            player_id="tg_1",
            command_type="TRAIN",
            payload={"village_id": vid, "unit": "militia", "count": 1},
            client_request_id="train_food_deficit",
        )
        assert res.get("status") == "ok"

        run_tick(td, "")

        events = Path(td, "events.jsonl").read_text(encoding="utf-8").splitlines()
        found = False
        for ln in events[::-1]:
            if not ln.strip():
                continue
            ev = json.loads(ln)
            if str(ev.get("type") or "") == "COMMAND_REJECTED":
                payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
                if str(payload.get("command_type") or "") == "TRAIN" and str(payload.get("reason") or "") == "food_deficit":
                    found = True
                    break
        assert found is True
