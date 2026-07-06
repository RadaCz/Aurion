# Aurion – Tester Onboarding (beta)

## 1) Cíl bety

- Najít chyby typu: „kliknu a nic“, „spadlo to“, „nejde pokračovat“.
- Ověřit uzavřené smyčky:
  - session/start → mapa → akce na tile → report → replay
  - village loop (build/queue) → reporty → UI
  - dungeon/expedition loop → reporty

## 2) Start

1. Otevři URL od admina.
2. Klikni **Start / Play**.
3. Přepínej taby a klikej na akce.

## 3) Co testovat

### Mapa
- Tile detail se načte.
- Nedostupná akce = tlačítko je **disabled** a má **reason**.

### Vesnice
- Build menu / queue preview funguje.
- Upgrade/build vytvoří report.

### Reports + Replay
- Report vznikne.
- Replay jde otevřít.

## 4) Jak hlásit bug

Do hlášení napiš:

1) Kroky 1..N
2) Co se stalo
3) Co jsi čekal
4) Tick (pokud je vidět)

Přilož:

- **Support bundle** (More → Support / Bug report → Download support bundle)
- **Action log** (More → Support / Bug report → Copy action log)

## 5) Kritický bug

- UI spadne (uncaught error)
- API vrátí 500
- zombie tlačítko: enabled, klik, nic se nestane, žádná chyba
- hráč se zasekne bez dalšího kroku
