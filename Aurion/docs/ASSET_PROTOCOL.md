# Asset Protocol (SD / A1111)

Goal: generate assets in a **repeatable, auditable** way.

## Categories

### BUILDING
- Size: **512×512**
- Style: top-down / slight isometric, medieval, clean readable silhouettes
- Background: **transparent / no background**
- Output: PNG
- Naming: `<key>_v1.png` (e.g., `lumberyard_v1.png`)

### TILE
- Size: **128×128** (or 256×256 for higher fidelity)
- Style: seamless / tileable, readable at small scale
- Background: none (tile is the background)
- Output: PNG
- Naming: `<terrain>_v1.png` (e.g., `forest_v1.png`)

### EVENT / REPORT ILLUSTRATION
- Size: **768×512**
- Style: illustrated scene, readable action, no text baked in
- Output: PNG
- Naming: `<event>_<variant>_v1.png` (e.g., `expedition_success_v1.png`)

## Global prompt rules
- Do not include UI text in the image
- Keep edges clean (avoid noisy backgrounds)
- Keep consistent lighting / palette across a pack

## Output directories
- `assets/generated/buildings/`
- `assets/generated/tiles/`
- `assets/generated/events/`
