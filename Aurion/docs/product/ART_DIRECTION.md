# Aurion — Art Direction (Travian-readable strategy)

> **Linked from:** [ROADMAP.md](ROADMAP.md) · **Palette source:** `aurion_web/play.css` `:root`

Aurion should read at first glance like a **warm, readable browser strategy game** — village fields, illustrated resource slots, map on one screen — in the same league as Travian / Travian Kingdoms. Aurion identity is not “dark admin panel”; it is **tactics, expeditions, and combat replay** on top of a familiar strategy surface.

---

## Visual thesis

| Principle | Application |
|-----------|-------------|
| **Travian-readable** | Default view is **Village/Fields**: landscape backdrop, illustrated field ring, building silhouettes — not a wireframe dashboard |
| **One scene = one world** | Map, village, and army each own the canvas; rails stay thin; events open as modals (replay, expedition) |
| **Warm landscape** | Fields and horizon carry color and illustration; UI chrome stays secondary to the playfield |
| **Aurion signature** | Tactical picker, text expeditions, dungeon keys, animated replay tokens — visible, not buried in reports |
| **1280px legibility** | Building sprites and map tiles must read in ~2s at 1280×720 without hover |

---

## Palette (from `play.css`)

| Token | Hex | Use |
|-------|-----|-----|
| `--bg0` / `--bg1` | `#07070f` / `#0f1020` | Page depth, map fog |
| `--panel` / `--line` | `#171a33` / `#2a2f55` | Rails, tile borders |
| `--ink` / `--ink2` | `#e8ecff` / `#9aa3c7` | Primary / secondary text |
| `--gold` / `--amber` | `#ffce5c` / `#ffae42` | Home tile, primary CTA, field highlights |
| `--good` / `--bad` / `--blue` | `#56d98a` / `#ff6b6b` / `#6fb7ff` | Success, threat, selection |
| `--wood` / `--clay` / `--iron` / `--food` | `#9c6b3f` / `#d98b5a` / `#9aa6bf` / `#7ec96b` | Resources + building families |

Accent rule: **one warm highlight per building family** (gold HQ, food green farm, wood brown warehouse, clay-red barracks, iron gray wall, amber workshop).

---

## Field & village presentation

- **Fields view:** illustrated SVG slots (`fieldIllustrationSvg`), landscape backdrop, 18-slot ring — primary session view after login.
- **Village view:** isometric building board; empty plots show build affordance, not bare circles.
- **Hero HUD:** portrait states (dormant → marching → expedition → returned) with color ring, not a stats panel.

---

## Scene layout (1280px+)

- Side rails ≤ ~30% viewport width combined; **primary scene flex-grows** (target 75%+ height for village/map).
- Default tab: **Village/Fields** — not Reports, not quest admin.
- One quest strip (First day / player_flow) — no duplicate VS checklist in player mode.
- Season summary: **header pill only** — not repeated in rails and identity strip.

---

## Signature loops (must feel great)

| Loop | UI expectation |
|------|----------------|
| **Combat** | Tactic modal → march → **replay modal** with token grid + step list |
| **Expedition** | Fullscreen parchment modal, text choices, key badge on return |
| **Dungeon** | Key gate → same tactic picker as raids → same replay viewer |

---

## Copy tone

UI strings: scout, expedition, tactic, season pressure — **short, in-world, player-facing**. Avoid “admin dashboard”, “surface wiring”, or internal gate names in player UI.

---

## Do / Don't

**Do:** illustrated fields, event modals, one primary scene, Travian-familiar navigation (village / map / army).

**Don't:** triple trackers (first day + VS widget + quest rail), reports feed as default post-combat destination, DAO/mafia/research chrome in Vertical Slice play mode.
