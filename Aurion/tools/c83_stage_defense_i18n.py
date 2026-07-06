"""Stage defense-only i18n delta onto c17c8e8 base for commit."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "c17c8e8"

BLOCKS = {
    "en": """
  "defense.close": "Close",
  "defense.state.accepted": "Defense order confirmed — waiting to finish.",
  "defense.state.completedAction": "Defense finished — counts toward impact.",
  "defense.accepted.title": "Committed defense",
  "defense.accepted.queuePosition": "Queue position",
  "defense.accepted.startTick": "Starts",
  "defense.accepted.completionTick": "Completes",
  "defense.accepted.arriveTick": "Raid arrives",
  "defense.accepted.beforeImpact": "Finishes before impact",
  "defense.accepted.afterImpact": "Will not finish before impact",
  "defense.accepted.projectedDelta": "Projected defense bonus",
  "defense.accepted.viewQueue": "View queue",
  "defense.accepted.backToWarning": "Back to warning",
  "defense.outcome.victory": "Victory — raiders repelled.",
  "defense.outcome.defeat": "Defeat — raiders broke through.",
  "defense.outcome.losses": "Defender losses",
  "defense.outcome.loot": "Stolen resources",
  "defense.outcome.nextAction": "Next step",
  "defense.outcome.battle": "The raid has landed — battle report available.",
""",
    "cs": """
  "defense.close": "Zavřít",
  "defense.state.accepted": "Obranný rozkaz potvrzen — čeká se na dokončení.",
  "defense.state.completedAction": "Obrana dokončena — počítá se do dopadu.",
  "defense.accepted.title": "Potvrzená obrana",
  "defense.accepted.queuePosition": "Pozice ve frontě",
  "defense.accepted.startTick": "Start",
  "defense.accepted.completionTick": "Dokončení",
  "defense.accepted.arriveTick": "Dopad nájezdu",
  "defense.accepted.beforeImpact": "Stihne před dopadem",
  "defense.accepted.afterImpact": "Nedokončí se před dopadem",
  "defense.accepted.projectedDelta": "Očekávaný bonus obrany",
  "defense.accepted.viewQueue": "Zobrazit frontu",
  "defense.accepted.backToWarning": "Zpět na varování",
  "defense.outcome.victory": "Vítězství — nájezdníci odraženi.",
  "defense.outcome.defeat": "Porážka — nájezdníci prorazili obranu.",
  "defense.outcome.losses": "Ztráty obránců",
  "defense.outcome.loot": "Ukradené suroviny",
  "defense.outcome.nextAction": "Další krok",
  "defense.outcome.battle": "Nájezd dopadl — bitevní report je k dispozici.",
""",
}


def staged_content(lang: str) -> str:
    rel = f"aurion_web/i18n/{lang}.js"
    base = subprocess.check_output(["git", "show", f"{BASE}:{rel}"], cwd=ROOT).decode("utf-8")
    lines = base.splitlines()
    out: list[str] = []
    inserted = False
    for line in lines:
        out.append(line)
        if line.strip().startswith('"defense.travelLabel"') and not inserted:
            out.append(BLOCKS[lang].rstrip("\n"))
            inserted = True
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    for lang in ("en", "cs"):
        path = ROOT / f".c83_stage_{lang}.js"
        path.write_text(staged_content(lang), encoding="utf-8", newline="\n")
        print(path)
