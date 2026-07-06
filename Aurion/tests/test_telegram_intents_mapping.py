from clients.telegram_bot.intents import intent_to_result
from clients.telegram_bot.mapping import parse_text


def test_intent_status():
    r = intent_to_result({"intent": "status"})
    assert r.kind == "status"


def test_intent_build():
    r = intent_to_result({"intent": "build", "building": "hq"})
    assert r.kind == "command"
    assert r.command["type"] == "VILLAGE_BUILD_START"
    assert r.command["payload"]["building"] == "hq"


def test_intent_train():
    r = intent_to_result({"intent": "train", "unit": "militia", "count": 5})
    assert r.kind == "command"
    assert r.command["type"] == "TRAIN"
    assert r.command["payload"]["count"] == 5


def test_intent_send():
    r = intent_to_result({"intent": "send", "from_village_id": "v1", "to_village_id": "v2", "troops": {"militia": 5}})
    assert r.kind == "command"
    assert r.command["type"] == "ATTACK"
    assert r.command["payload"]["troops"]["militia"] == 5


def test_intent_reports():
    r = intent_to_result({"intent": "reports"})
    assert r.kind == "report_list"


def test_intent_report_show():
    r = intent_to_result({"intent": "report_show", "report_id": "battle_1.json"})
    assert r.kind == "report_show"
    assert r.report_id == "battle_1.json"


def test_intent_start():
    r = intent_to_result({"intent": "start", "village_name": "Alpha"})
    assert r.kind == "start"


def test_parse_start():
    p = parse_text("/start")
    assert p.kind == "start"
