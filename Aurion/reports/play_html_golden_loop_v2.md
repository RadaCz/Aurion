# Play.html Golden Loop v2 (player_flow-driven) — PLAY_HTML_GOLDEN_LOOP_V2_PASS

- [PASS] **play_html_served** — st=200 markers=True
- [PASS] **beta_start** — st=200 player=guest_00001
- [PASS] **build_accepted** — st=200
- [PASS] **build_completed** — farm_level=1
- [PASS] **train_accepted** — st=200
- [PASS] **train_credited** — militia 2 -> 5
- [PASS] **scout_accepted** — st=200 to=(1,0)
- [PASS] **raid_accepted** — st=200 npc=(5,0)
- [PASS] **reports_present** — recent=0 last_action=True
- [PASS] **player_feed_completions** — feed=4 kinds=['BUILD_FINISHED', 'RAID_RESULT', 'SCOUT_RESULT', 'TRAIN_FINISHED']
- [PASS] **player_flow_present** — phase=training_army goal=train_army
- [PASS] **player_flow_results_has_train** — latest=['BUILD_FINISHED', 'RAID_RESULT', 'SCOUT_RESULT', 'TRAIN_FINISHED']
- [PASS] **player_flow_recommends_raid** — militia=0 actions=['build_barracks', 'target_scout', 'train_militia_3']
- [PASS] **player_flow_endpoint** — st=200
