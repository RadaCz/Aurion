"""v701 — upgrade core village building SVGs with readable silhouettes."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "aurion_web" / "assets" / "buildings"

PALETTE = {
    "hq": ("#e0c070", "#c4a35a", "#8b7355"),
    "farm": ("#7ec96b", "#5a9e48", "#3d6b32"),
    "warehouse": ("#9c6b3f", "#7a5230", "#5c3e24"),
    "barracks": ("#d98b5a", "#b86a42", "#8f4f30"),
    "wall": ("#9aa6bf", "#7a8499", "#5c6578"),
    "workshop": ("#ffae42", "#d98b2a", "#a66a18"),
    "lumberyard": ("#9c6b3f", "#7a5230", "#5c3e24"),
    "clay_pit": ("#d98b5a", "#b86a42", "#8f4f30"),
    "iron_mine": ("#9aa6bf", "#7a8499", "#5c6578"),
    "crop_field": ("#7ec96b", "#5a9e48", "#3d6b32"),
}


def _svg(building: str, level: str, hi: str, mid: str, lo: str) -> str:
    scale = {"empty": 0.55, "l1": 0.75, "l3": 0.9, "l5": 1.0}[level]
    h = int(28 + 26 * scale)
    roof = int(14 + 10 * scale)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">
  <ellipse cx="32" cy="56" rx="{22+int(4*scale)}" ry="{5+int(2*scale)}" fill="rgba(0,0,0,.32)"/>
  <polygon points="16,{44+h//4} 32,{52+h//4} 48,{44+h//4} 32,{36+h//4}" fill="{lo}" stroke="#2a1810" stroke-width="1.2"/>
  <polygon points="22,{44} 42,{44} 42,{44-h} 22,{44-h}" fill="{mid}" stroke="#2a1810" stroke-width="1.2"/>
  <polygon points="22,{44-h} 42,{44-h} 48,{44-h-roof} 26,{44-h-roof}" fill="{hi}" stroke="#2a1810" stroke-width="1"/>
  <polygon points="24,{44-h-roof} 32,{44-h-roof-12} 40,{44-h-roof}" fill="{hi}" stroke="#2a1810" stroke-width="1.2"/>
  <rect x="29" y="{44-h//2}" width="6" height="{h//2}" fill="{lo}" opacity="0.85"/>
  <text x="32" y="14" text-anchor="middle" font-size="8" fill="#f8f0dc" font-family="sans-serif">{building[:3].upper()}</text>
</svg>
'''


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for bld, colors in PALETTE.items():
        for lvl in ("empty", "l1", "l3", "l5"):
            path = OUT / f"{bld}_{lvl}.svg"
            path.write_text(_svg(bld, lvl, *colors), encoding="utf-8")
            print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
