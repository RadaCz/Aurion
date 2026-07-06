# SD / A1111 Batch Workflow (Manual, No API)

This project treats SD outputs as **auditable artifacts**. The SSOT (single source of truth) is:

- `assets/generated/manifest.json`

## 1) Inputs

- Prompt packs:
  - `tools/sd/prompts/buildings.txt`
  - `tools/sd/prompts/tiles.txt`
  - `tools/sd/prompts/events.txt`

## 2) Fixed generation settings (recommended MVP)

Use a consistent base model per category. Do **not** change these per-image unless you intentionally fork a new version.

### Buildings (512×512)
- Size: 512×512
- Steps: 28
- CFG: 6
- Sampler: DPM++ 2M Karras (or your stable default)
- Background: **transparent / none** (no shadow plate)

### Tiles (256×256)
- Size: 256×256
- Steps: 24
- CFG: 5
- Sampler: same as above
- Requirement: seamless feel (avoid strong directional shadows)

### Events/Illustrations (768×512)
- Size: 768×512
- Steps: 28
- CFG: 6
- Sampler: same as above

## 3) Naming convention (contract)

All finalized files must follow:

`<category>/<asset_key>_v<version>.png`

Examples:
- `buildings/lumberyard_v1.png`
- `tiles/forest_v1.png`
- `events/expedition_scene_001_v1.png`

The mapping from `asset_key -> file` is stored in `assets/generated/manifest.json`.

## 4) Batch generation procedure (A1111)

1. Open **Batch from text** (or equivalent).
2. Paste the prompt pack content (one prompt per line).
3. Generate a batch for the category.
4. Export raw outputs to a temporary folder (e.g. `assets/_tmp_sd_out/`).
5. Curate manually:
   - pick 1 winner per `asset_key`
   - if nothing is acceptable, regenerate and bump only the candidates (not the whole pack)

## 5) Export + manifest update

1. Move curated winners into:
   - `assets/generated/buildings/`
   - `assets/generated/tiles/`
   - `assets/generated/events/`

2. Update `assets/generated/manifest.json`:
   - set the `file` path for each key you exported
   - bump the `_vN` suffix when you replace an asset

## 6) Sanity checklist

Before committing assets:
- Files are in the correct category folder
- Filenames follow the contract exactly
- Manifest points to the correct relative paths
- No duplicates with different content under the same name

