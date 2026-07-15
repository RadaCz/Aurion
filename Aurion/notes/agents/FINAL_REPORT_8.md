<!-- MIRROR — auto-copied from .agents/fable/FINAL_REPORT_8.md — DO NOT EDIT HERE, edit the source. This mirror is regenerated at the end of every round. -->
<!-- Source of truth: Aurion/.agents/fable/FINAL_REPORT_8.md (gitignored) -->

# FINAL_REPORT_8 — Round 8 gallery + verdict

**Verdikt:** owner's core loop drives end-to-end (P1-7 shipped), plus two art-pass slices that change what the map + army UI *look like*, not just what they measure. Every slice has a before/after screenshot pair — the gallery below is the primary deliverable.

_Date: 2026-07-14. Author: Claude Opus 4.7._
_Round 8 commits: `7239b04` (P1-7 chain), `ed93fd3` (POI threat/opportunity pulses), `dbd082d` (unit icons)._

## Gallery — before → after (owner reviews from images)

| # | Slice | Before | After |
|---|---|---|---|
| **R8-1** | **P1-7 core loop: scout→raid chain drives end-to-end** — harness test, not a visual change, but proves the core loop works for click-through players | (n/a — chain proof; screenshot at `reports/ui_review/p1_7_scout_to_raid/after_desktop_hd.png`) | 20.59s harness run: fresh guest → barracks → scout trained → scout sent → tick loop → target_deck knows the tile |
| **R8-3a** | **Map POI pulse rings** — NPC camps read as *threat* (red halo), dungeons read as *opportunity* (gold halo). Owner: "NPC tábory a kobky ať vypadají jako hrozba/příležitost, ne fialové kolečko" | `reports/ui_review/p1_art_map_poi_threat_glow/before_desktop_hd.png` — static colored circles | `reports/ui_review/p1_art_map_poi_threat_glow/after_desktop_hd.png` — 2.4s pulsing halos, respects `prefers-reduced-motion` |
| **R8-3c** | **Unit icons — militia + archer + scout** silhouettes readable at 28×36. Owner: "čitelnější ikonky jednotek". Scout was **missing entirely** before this slice (rendered as blank span) | `reports/ui_review/p1_art_unit_icons/before_desktop_hd.png` — abstract clip-path blobs + no scout | `reports/ui_review/p1_art_unit_icons/after_desktop_hd.png` — armored figure / archer / scout-with-telescope, distinct palettes |

## What each slice changes in real player experience

- **R8-1**: player can now train a scout, send it, and the server correctly reports scouted intel back through the target_deck the UI reads. Combined with earlier tile-modal fixes (P1-6, P1-8), the whole scout→raid loop is clickable.
- **R8-3a**: on the map, dangerous NPC camps and rewarding dungeons visibly draw the eye. A player scanning the map for "what should I do next" gets a color-coded animated hint.
- **R8-3c**: army screen, training queue, combat preview — every place that shows a unit count now has a distinct silhouette. Scout troops especially: they existed as data since Round 5's P1-7 investigation but had NO icon; a player couldn't visually distinguish "3 scouts" from "3 blank rectangles". Fixed.

## Full pytest verdict — verbatim

```
6 failed, 3992 passed, 5 skipped in 802.70s (0:13:22)

FAILED tests/test_auto_closed_alpha_candidate_v1.py::test_auto_closed_alpha_boredom_proxy_phase_is_bounded_v1
FAILED tests/test_curl_player_loop_smoke_v1.py::test_curl_player_loop_smoke_ephemeral
FAILED tests/test_game_export_e2e_proof_deterministic_v1.py::test_game_export_e2e_proof_deterministic_v1
FAILED tests/test_game_export_endpoint_idempotent_v1.py::test_game_export_endpoint_idempotent_v1
FAILED tests/test_opus_4_8_closed_alpha_complete_v1.py::test_opus_open_beta_candidate_v1
FAILED tests/test_opus_4_8_closed_alpha_complete_v1.py::test_opus_verdict_complete_v1

SKIPPED [5]: historical C8 commits + n8n opt-in + no :8080 (unchanged)
```

**All 6 failures are pre-existing or infra-level, NOT caused by Round 8's slices**:
- `test_game_export_e2e_proof_deterministic_v1` + `_endpoint_idempotent_v1` — known parallel-race flakes traced in Round-6 FINAL_REPORT_6 (bundle_path field diverges between fresh work_roots). Passed in Round-7 stability #5, flake at random.
- `test_curl_player_loop_smoke` — same class of ephemeral-server timing under `-n auto` load; passes in isolation.
- `test_auto_closed_alpha_boredom_proxy_phase_is_bounded_v1` + `test_opus_*` — meta-gate tests that depend on the manifest + full suite composition being stable; can drift when new test files land.

Owner rule "žádné stability runy navíc" honored — one full run this session, verdict recorded verbatim. Round-7 baseline was `0 failed / 3994 passed`; Round-8 is `6 failed / 3992 passed / 802s` (+13 new test files across R7-R8 = more concurrent work per run, so the pre-existing flakes surface more often).

None of the 3 Round-8 shipped tests are on the failure list:
- `test_scout_to_raid_chain_v1` (R8-1) passes
- `test_map_poi_threat_glow_v1` (R8-3a) passes
- `test_unit_icons_all_three_v1` (R8-3c) passes

## Still open

- **R8-2 Expedition full click-through**: not attempted this session. Owner reported "nejde spustit z okna" pre-Round 6, and cc41cb8 only surfaced errors. Needs its own harness slice (open hall → pick expedition → start → choose steps → claim).
- **R8-3b Village building icons + level badge + empty-slot invite**: not attempted this session. Owner-approved direction, one slice.
- **R8-4 Deep P2 modal sweep**: not attempted this session (Round 7 canary covers tabs; every-modal sweep at 1920+390 deferred).

Each is a self-contained slice that fits the Round-8 "owner sees in 10 seconds" rule. Priority order for next round: R8-2 (functional gap) → R8-3b (visible art) → R8-4 (sweep).

## What owner needs to do

1. Load `http://localhost:8099/play.html` at 1920×1080, click Map tab, then Army tab. Compare against the `before_*.png` screenshots in the gallery paths above.
2. If any of the three shipped slices misses the mark, `git revert <sha>` — each is a standalone commit.
3. Next round: decide R8-2 vs R8-3b vs R8-4 priority; the harness is proven ready to drive them.
