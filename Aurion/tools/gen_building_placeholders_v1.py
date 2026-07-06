from pathlib import Path

root = Path(__file__).resolve().parents[1] / "aurion_web" / "assets" / "buildings"
root.mkdir(parents=True, exist_ok=True)
buildings = ["hq", "lumberyard", "clay_pit", "iron_mine", "crop_field", "farm", "warehouse", "barracks", "wall", "workshop"]
states = {"empty": "#334", "l1": "#6a8", "l3": "#8ac", "l5": "#fc6"}
for b in buildings:
    for st, col in states.items():
        p = root / f"{b}_{st}.svg"
        p.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            f'<rect x="8" y="20" width="48" height="36" rx="4" fill="{col}" stroke="#111"/>'
            f'<rect x="16" y="8" width="32" height="16" rx="3" fill="{col}" opacity="0.85"/></svg>',
            encoding="utf-8",
        )
print(f"wrote {len(buildings) * len(states)} svg placeholders")
