"""One-shot EN copy migration for v705 (run from Aurion root)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _apply(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"updated {path.relative_to(ROOT)}")


def player_flow() -> None:
    pf = ROOT / "game/mvp/player_flow_v1.py"
    pairs = [
        ("Založ vesnici", "Found your village"),
        ("Tvoje vesnice se právě tvoří.", "Your village is being founded."),
        ("Postav ", "Build "),
        ("Nejdřív postav ekonomiku (produkci a sklad), pak armádu.", "Build economy first (production and storage), then your army."),
        ("Pošli první nájezd na NPC", "Send your first raid on an NPC camp"),
        ("Máš {mil} militia — dost na slabý cíl. Loot tě nastartuje.", "You have {mil} militia — enough for a weak target. Loot will kick-start you."),
        ("Ekonomika má úzké hrdlo.", "Economy has a bottleneck."),
        ("Natrénuj milici (máš {mil}, na první nájezd chceš ~{_RAID_READY_MILITIA})", "Train militia (you have {mil}, aim for ~{_RAID_READY_MILITIA} for first raid)"),
        ("Slabá armáda u NPC prohraje — ztráty jsou reálné.", "A weak army loses to NPCs — casualties are real."),
        ("Natrénuj 3 militia", "Train 3 militia"),
        ("⚔️ Nájezd na ({tx},{ty}) celou armádou ({mil})", "⚔️ Raid ({tx},{ty}) with full army ({mil})"),
        ("🔭 Scout na ({tx},{ty}) — zjisti obranu", "🔭 Scout ({tx},{ty}) — reveal defenses"),
        ("🔭 Scoutni okolí a najdi cíl", "🔭 Scout the area and find a target"),
        ("Postav budovu, kterou žádá quest (řetězec).", "Build the building your quest chain requires."),
        ("Natrénuj 5 militia", "Train 5 militia"),
        ("Potřebuješ armádu na první nájezd.", "You need an army for your first raid."),
        ("⚔️ Nájezd ({tx},{ty})", "⚔️ Raid ({tx},{ty})"),
        ("🔭 Scout ({tx},{ty})", "🔭 Scout ({tx},{ty})"),
        ("Pošli první nájezd", "Send your first raid"),
        ("Máš {mil} militia — cíl ({tx},{ty}) je prozkoumaný, udeř.", "You have {mil} militia — target ({tx},{ty}) is scouted, strike now."),
        ("Nejdřív zjisti obranu NPC tábora — pak bezpečný nájezd.", "Scout the NPC camp first — then a safer raid."),
        ("🚩 Zaber pole ({tx},{ty}) — rozšiř území", "🚩 Claim tile ({tx},{ty}) — expand territory"),
        ("Zaber pole", "Claim a tile"),
        ("Rozšiř území — zaber sousední pole (víc cílů, růst).", "Expand territory — claim a neighboring tile."),
        ("🛒 Vystav nabídku:", "🛒 Post offer:"),
        ("Vytvoř tržní nabídku", "Create a market offer"),
        ("Vyměň přebytek dřeva za hlínu u obchodníka.", "Trade surplus wood for clay at the trader."),
        ("🛒 Koupit u NPC: dej", "🛒 Buy from NPC: give"),
        ("Přijmi NPC obchod", "Accept NPC trade"),
        ("NPC obchodník vymění suroviny — jedno kliknutí.", "The NPC trader swaps resources — one click."),
        ("🏰 Vstoupit do dungeon", "🏰 Enter dungeon"),
        ("Dungeon výprava", "Dungeon expedition"),
        ("Pošli družinu do ruin — loot a report.", "Send a party into the ruins — loot and a report."),
        ("Rozlož loot", "Salvage loot"),
        ("Rozlož gear", "Salvage gear"),
        ("Loot z dungeonu → střepy pro crafting.", "Dungeon loot → shards for crafting."),
        ("Vykovat ze střepů", "Craft from shards"),
        ("Použij střepy z rozloženého lootu.", "Use shards from salvaged loot."),
        ("Pokračuj v questovém řetězci — odemkni další systém.", "Continue the quest chain — unlock the next system."),
        ("🎁 Vyzvedni odměnu:", "🎁 Claim reward:"),
        ("Dokončený quest má odměnu — posbírej ji a posuň se v řetězci dál.", "This quest is complete — claim the reward and advance."),
        ("Stavba probíhá — počkej na dokončení (sleduj Reports).", "Build in progress — wait for completion (watch Reports)."),
        ("Trénink probíhá — počkej na dokončení.", "Training in progress — wait to finish."),
        ("Počkej na další tick a posbírej suroviny.", "Wait for the next tick and gather resources."),
        ("⏳ Počkej na další tick", "⏳ Wait for next tick"),
        ('or \'akce\'} zamítnuta:', 'or \'action\'} rejected:'),
        ("🏰 Otevři Dungeon a spusť výpravu", "🏰 Open Dungeon and start a run"),
        ("Další systém: Dungeon", "Next system: Dungeon"),
        ("🛒 Otevři Trh a vytvoř/přijmi nabídku", "🛒 Open Market and create/accept an offer"),
        ("Další systém: Trh", "Next system: Market"),
        ("📈 Otevři Season a splň další quest", "📈 Open Season and complete the next quest"),
        ("⋯ Otevři More — odemkni další systém", "⋯ Open More — unlock the next system"),
        ("🎒 Otevři Inventář (hrdina/střepy)", "🎒 Open Inventory (hero/shards)"),
        ("📜 Otevři Questy", "📜 Open Quests"),
        ("🗺️ Otevři Mapu", "🗺️ Open Map"),
        ("Další krok v questovém řetězci", "Next step in the quest chain"),
        ("🏚️ Ruiny poblíž", "🏚️ Ruins nearby"),
        ("Po prvním vítězství odemkneš dungeon výpravu.", "After your first victory you unlock dungeon runs."),
        ("Nájezd → shard → salvage → craft → silnější velitel.", "Raid → shard → salvage → craft → stronger commander."),
        ("První výhra dá XP — probuď velitele v Army.", "First win grants XP — wake your commander in Army."),
        ("První NPC win = bonus loot + hero XP.", "First NPC win = bonus loot + hero XP."),
    ]
    text = pf.read_text(encoding="utf-8")
    # claim label with curly quotes
    text = text.replace("🎁 Vyzvedni odměnu za „", '🎁 Claim reward for "')
    text = text.replace('"„', '"')
    for old, new in pairs:
        text = text.replace(old, new)
    pf.write_text(text, encoding="utf-8")
    print("player_flow done")


def player_feed() -> None:
    pf = ROOT / "game/mvp/player_feed_v1.py"
    text = pf.read_text(encoding="utf-8")
    text = text.replace("_REJECT_CZ", "_REJECT_EN")
    pairs = [
        ("málo jídla — postav Farmu/Pole 🌾", "not enough food — build a Farm 🌾"),
        ("málo surovin", "not enough resources"),
        ("nemáš dost jednotek", "not enough troops"),
        ("akce se ještě nabíjí", "action on cooldown"),
        ("cíl má ochranu nováčka", "target has newbie protection"),
        ("chybí potřebná budova", "missing required building"),
        ("už něco stavíš", "already building something"),
        ('or "cíl"', 'or "target"'),
        ("ubránili se u {target}", "defenders held at {target}"),
        ("Ztráty:", "Losses:"),
        ("Přežilo:", "Survived:"),
        ("Scoutni silnější tábor nebo investuj loot do kasáren.", "Scout a stronger camp or invest loot in barracks."),
        ("Natrénuj víc jednotek nebo zkus slabší cíl.", "Train more units or try a weaker target."),
        ("✅ Stavba ", "✅ Built "),
        (" dokončena.", " completed."),
        ("Postav další budovu nebo natrénuj jednotky.", "Build another building or train units."),
        ("✅ Trénink hotov:", "✅ Training complete:"),
        ("jednotky", "units"),
        ("Pošli jednotky na scout nebo nájezd.", "Send units to scout or raid."),
        ("🎁 Odměna za úkol ", "🎁 Quest reward claimed: "),
        (" vyzvednuta.", "."),
        ("Pokračuj dalším úkolem z úkolníku.", "Continue with the next quest."),
        ("neznámý terén", "unknown terrain"),
        ("🔭 Scout dorazil na ", "🔭 Scout reached "),
        (", prázdné", ", empty"),
        (", obsazeno ", ", occupied by "),
        ("Cíl je obsazený — zvaž nájezd.", "Target is occupied — consider a raid."),
        ("Prázdné — zkus jiný cíl nebo expanduj.", "Empty — try another target or expand."),
        ("🏚️ Průzkumníci slýchají o ruinách poblíž — po prvním vítězství odemkneš dungeon výpravu.", "🏚️ Scouts hear ruins nearby — after your first victory you unlock dungeon runs."),
        ("⛔ ", "⛔ "),
        (" zamítnuto:", " rejected:"),
        ("neznámý důvod", "unknown reason"),
        ("Akce", "Action"),
        ("Oprav příčinu a zkus akci znovu.", "Fix the issue and try again."),
        ("✅ výhra", "✅ victory"),
        ("❌ prohra (ubránili se)", "❌ defeat (defenders held)"),
        ("výsledek:", "result:"),
        ("vyřešeno", "resolved"),
        ("⚔️ Nájezd ", "⚔️ Raid "),
        (", ztráty ", ", losses "),
        (" · přežilo ", " · survived "),
        ("Zkus silnější cíl s větší armádou.", "Try a stronger target with a bigger army."),
        ("Natrénuj víc jednotek a zkus to znovu (nebo slabší cíl).", "Train more units and try again (or a weaker target)."),
        ("🐉 Dungeon room vyřešen — detail v Reports.", "🐉 Dungeon room cleared — see Reports."),
        ("Natrénuj víc jednotek a zkus silnější cíl.", "Train more units and try a stronger target."),
    ]
    for old, new in pairs:
        text = text.replace(old, new)
    pf.write_text(text, encoding="utf-8")
    print("player_feed done")


def session_flow() -> None:
    sf = ROOT / "game/mvp/session_flow_v1.py"
    pairs = [
        ("Velitelstvo je aktivní", "Command post online"),
        ("Okolí hučí neklidem — postav základnu a připrav první úder.", "The frontier is restless — build your base and prepare the first strike."),
        ("Pošli průzkumníka", "Send a scout"),
        ("Zjisti sílu cíle dřív, než pošleš armádu. Scout odhalí loot i riziko.", "Learn the target's strength before you march. Scouting reveals loot and risk."),
        ("Cíl odhalen — čas udeřit", "Target revealed — time to strike"),
        ("Safe raid chrání armádu, full pošle vše, greedy šetří jednotky na další krok.", "Hold Line protects your army; aggressive pushes hit harder."),
        ("První krev!", "First blood!"),
        ("Kořist je tvoje — velitel sbírá XP. Barracks odemkne větší nájezdy na silnější tábory.", "Loot is yours — your commander gains XP. Barracks unlock bigger raids on stronger camps."),
        ("Rozšiř hranice", "Expand your borders"),
        (" silnější tábor, dungeon a craft čekají v hloubce.", " — stronger camps, dungeons, and crafting await."),
        ("Máš ", "You have "),
        ("🏚️ Ruiny poblíž", "🏚️ Ruins nearby"),
        ("Po prvním vítězství odemkneš dungeon výpravu", "After your first victory you unlock dungeon runs"),
        ("Nájezd → shard → salvage → craft → silnější velitel.", "Raid → shard → salvage → craft → stronger commander."),
        ("První NPC win = bonus loot + hero XP (po tréninku armády).", "First NPC win = bonus loot + hero XP (after training)."),
    ]
    _apply(sf, pairs)
    text = sf.read_text(encoding="utf-8")
    if "headline_key" not in text:
        text = text.replace(
            '    headline, subhead = _phase_copy(phase, mil=mil, raid_ready=raid_ready)\n',
            '    headline, subhead = _phase_copy(phase, mil=mil, raid_ready=raid_ready)\n'
            '    headline_key = f"session.{phase}.headline"\n'
            '    subhead_key = f"session.{phase}.subhead"\n',
        )
        text = text.replace(
            '        "headline": headline,\n        "subhead": subhead,\n',
            '        "headline": headline,\n        "subhead": subhead,\n'
            '        "headline_key": headline_key,\n        "subhead_key": subhead_key,\n',
        )
        sf.write_text(text, encoding="utf-8")
    print("session_flow done")


def scout_intel() -> None:
    si = ROOT / "game/mvp/scout_intel_v1.py"
    _apply(si, [("Neznámá vesnice", "Unknown village")])


if __name__ == "__main__":
    player_flow()
    player_feed()
    session_flow()
    scout_intel()
