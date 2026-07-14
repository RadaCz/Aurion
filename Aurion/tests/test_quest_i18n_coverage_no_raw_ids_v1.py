"""Round-6 P1-jazyk: every shipped quest ID must have a `quest.<id>` entry in
both `aurion_web/i18n/en.js` (SSOT) and `aurion_web/i18n/cs.js` (mirror).

Owner Round-6 report: "žádný raw ID v player copy (t2_hold_the_line!)".
Root cause: `resolveLabel()` in aurion_web/js/i18n.js falls back to raw
`item.title`/`item.id` when neither `label_key`/`title_key`/`headline_key` is
set AND no `quest.<raw>` key exists. If a quest ships in game/content/quests/
without its i18n counterpart, the player sees the raw ID.

This guard enumerates every `"id": "..."` in the quest content JSONs and
asserts the corresponding i18n key exists in BOTH locales. A new quest ID
without an i18n entry fails at commit time instead of at the next playtest.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTS_DIR = ROOT / "game" / "content" / "quests"
EN_JS = ROOT / "aurion_web" / "i18n" / "en.js"
CS_JS = ROOT / "aurion_web" / "i18n" / "cs.js"


def _shipped_quest_ids() -> set[str]:
    """Collect every id in every questline JSON under game/content/quests/."""
    ids: set[str] = set()
    for p in sorted(QUESTS_DIR.rglob("*.json")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        # Formats: {questlines:{name:{quests:[{id:...}]}}} OR direct quests list
        for line in (doc.get("questlines") or {}).values() if isinstance(doc.get("questlines"), dict) else []:
            for q in (line.get("quests") or []) if isinstance(line, dict) else []:
                if isinstance(q, dict) and q.get("id"):
                    ids.add(str(q["id"]))
        for q in doc.get("quests") or []:
            if isinstance(q, dict) and q.get("id"):
                ids.add(str(q["id"]))
    return ids


def _i18n_keys(path: Path) -> set[str]:
    """Extract every `"quest.<id>"` key present in an i18n JS file."""
    text = path.read_text(encoding="utf-8")
    return {m.group(1) for m in re.finditer(r'"(quest\.[a-zA-Z0-9_]+)"\s*:', text)}


def test_every_shipped_quest_has_en_i18n_key_v1() -> None:
    shipped = _shipped_quest_ids()
    assert shipped, "no quests found under game/content/quests/ — content drop?"

    en_keys = _i18n_keys(EN_JS)
    missing = sorted(qid for qid in shipped if f"quest.{qid}" not in en_keys)
    assert not missing, (
        f"{len(missing)} quest ID(s) ship in game/content/quests/ without a "
        f"quest.<id> entry in aurion_web/i18n/en.js — resolveLabel() will "
        f"leak raw IDs (e.g. 't2_hold_the_line') into player copy.\n"
        f"Add these keys:\n  " + "\n  ".join(f'"quest.{q}": "…",' for q in missing)
    )


def test_every_shipped_quest_has_cs_i18n_key_v1() -> None:
    shipped = _shipped_quest_ids()
    cs_keys = _i18n_keys(CS_JS)
    missing = sorted(qid for qid in shipped if f"quest.{qid}" not in cs_keys)
    assert not missing, (
        f"{len(missing)} quest ID(s) missing from aurion_web/i18n/cs.js — "
        f"cs locale would show raw IDs. Mirror the en.js additions to cs.js.\n"
        f"Missing: " + ", ".join(missing)
    )


def test_no_raw_quest_id_hardcoded_in_ui_strings_v1() -> None:
    """Scan the JS UI modules for hardcoded raw quest IDs used as literal
    strings (not as keys or dict lookups). If a developer writes
    `if(active.id === "t2_hold_the_line")` that's fine (comparison), but
    `<b>t2_hold_the_line</b>` in a template string is the bug shape."""
    js_dir = ROOT / "aurion_web" / "js"
    offenders: list[str] = []
    # A raw ID is offensive when it appears inside a template that becomes
    # DOM (backtick strings that reach innerHTML). Cheap approximation:
    # look for `>t2_...<` or `+t2_...+` inside .js files.
    pattern = re.compile(r'[>+]\s*[\'"`]?(t2_[a-z_0-9]+|q[0-9B][a-z_0-9]+)[\'"`]?\s*[<+]')
    for p in sorted(js_dir.glob("*.js")):
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in pattern.finditer(text):
            snippet = text[max(0, m.start() - 30) : m.end() + 30].replace("\n", " ")
            offenders.append(f"{p.name}: ...{snippet}...")
    assert not offenders, (
        "raw quest IDs appearing inside HTML-template positions in JS — likely "
        "leaked into player copy. Wrap with `t('quest.'+id)` or `resolveLabel()`:\n  "
        + "\n  ".join(offenders[:10])
    )
