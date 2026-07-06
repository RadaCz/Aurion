# Play.html Golden Loop — PLAY_HTML_GOLDEN_LOOP_PASS

- [PASS] **play_html_served** — st=200 markers=True
- [PASS] **beta_start** — st=200 player=guest_00001
- [PASS] **build_accepted** — st=200
- [PASS] **build_completed** — farm_level=1
- [PASS] **train_accepted** — st=200
- [PASS] **train_credited** — militia 2 -> 5
- [PASS] **scout_accepted** — st=200 to=(1,0)
- [PASS] **raid_accepted** — st=200 npc=(5,0)
- [PASS] **reports_present** — recent=1 last_action=True
- [PASS] **player_feed_completions** — feed=4 kinds=['BUILD_FINISHED', 'RAID_RESULT', 'SCOUT_RESULT', 'TRAIN_FINISHED']
- [PASS] **player_flow_present** — phase=building_economy goal=t2_build_warehouse
- [PASS] **player_flow_results_has_train** — latest=['BUILD_FINISHED', 'RAID_RESULT', 'SCOUT_RESULT', 'TRAIN_FINISHED']
- [PASS] **player_flow_recommends_raid** — militia=4 actions=['build_barracks', 'build_warehouse', 'claim_reward']
- [PASS] **player_flow_endpoint** — st=200
