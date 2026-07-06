from __future__ import annotations

import json
from typing import Any, Dict, Tuple
from clients.telegram_bot.intents import intent_to_result, IntentResult

def parse_text(text: str) -> IntentResult:
    t = (text or "").strip()
    if not t:
        return intent_to_result({"intent":"status"})
    if t.startswith("/start"):
        return intent_to_result({"intent":"start"})
    if t.startswith("/status"):
        return intent_to_result({"intent":"status"})
    if t.startswith("/build"):
        parts = t.split()
        b = parts[1] if len(parts)>=2 else "farm"
        return intent_to_result({"intent":"build","building":b})
    if t.startswith("/train"):
        parts = t.split()
        unit = parts[1] if len(parts)>=2 else "militia"
        try:
            count = int(parts[2]) if len(parts)>=3 else 1
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            count = 1
        return intent_to_result({"intent":"train","unit":unit,"count":count})
    if t.startswith("/send"):
        parts = t.split()
        to_vid = parts[1] if len(parts)>=2 else ""
        try:
            militia = int(parts[2]) if len(parts)>=3 else 1
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
            militia = 1
        return intent_to_result({"intent":"send","from_village_id":"", "to_village_id":to_vid, "troops":{"militia":militia}})
    if t.startswith("/replay"):
        parts = t.split()
        if len(parts) >= 2:
            arg = parts[1].strip()
            if arg.endswith(".json") or arg.startswith("battle_") or arg.startswith("season_end_"):
                return intent_to_result({"intent":"replay_show","report_id":arg})
            return intent_to_result({"intent":"replay_show","battle_id":arg})
        return intent_to_result({"intent":"replay_show"})

    if t.startswith("/quests"):
        return intent_to_result({"intent":"quests"})

    if t.startswith("/map"):
        return intent_to_result({"intent":"map"})

    if t.startswith("/claim"):
        parts=t.split()
        if len(parts)>=3:
            try:
                x=int(parts[1]); y=int(parts[2])
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
                return intent_to_result({"intent":"claim","x":"bad","y":"bad"})
            return intent_to_result({"intent":"claim","x":x,"y":y})
        return intent_to_result({"intent":"claim"})

    if t.startswith("/attacknpc") or t.startswith("/attack_npc") or t.startswith("/attack"):
        # /attack npc [count]
        parts=t.split()
        if len(parts)>=2 and parts[1].lower()=="npc":
            count=1
            if len(parts)>=3:
                try: count=int(parts[2])
                except (TypeError, ValueError):
                    count = 1
            return intent_to_result({"intent":"attack_npc","count":count})

    if t.startswith("/report") or t.startswith("/reports"):
        return intent_to_result({"intent":"reports"})
    return intent_to_result({"intent":"status"})

def parse_webapp_data(data: str) -> IntentResult:
    try:
        payload = json.loads(data)
        if not isinstance(payload, dict):
            payload = {"intent":"status"}
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, AssertionError) as e:
        payload = {"intent":"status"}
    return intent_to_result(payload)
