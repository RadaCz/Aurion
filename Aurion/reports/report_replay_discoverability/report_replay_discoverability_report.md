# Aurion Report / Replay / Proof Discoverability v1

Verdict: `REPORT_REPLAY_DISCOVERABILITY_PASS`
Discoverability score: `100` / 100
Proof surface score: `100` / 100

## Player route summary

- What happened: A new player started a village session, built, advanced ticks, traveled on the map, received reports, and exported proof.
- Why it matters: The game exposes a readable evidence chain from player action to report/replay/proof artifacts.
- What next: Open the map and explore a nearby tile while your build queue runs.

## Steps

- `PASS` **progression_proof_passes** — progression verdict=PROGRESSION_30MIN_PLAYABLE (+10)
  - Player meaning: The longer robot session is playable before checking report/replay surfaces.
- `PASS` **latest_action_report_discoverable** — latest action report path=reports\last_action_guest_00001.json (+10)
  - Player meaning: The player can read the latest meaningful action feedback.
- `PASS` **build_start_report_discoverable** — build start=reports\build_start_v_001_progression_build_farm_001.json (+10)
  - Player meaning: The first build has a concrete start report.
- `PASS` **build_finish_report_discoverable** — build finish=reports\build_finished_build_job_e62cfc33e948.json (+10)
  - Player meaning: The build completion/progress evidence is visible as a report artifact.
- `PASS` **travel_report_discoverable** — travel started=reports\travel_started_c80791a90bb5bb0b.json arrived=reports\travel_arrived_c80791a90bb5bb0b.json (+10)
  - Player meaning: Map travel creates started/arrived report artifacts.
- `PASS` **export_bundle_discoverable** — bundle=exports/game_mvp_v1.zip sha=ade813b3dd8e (+10)
  - Player meaning: The proof export bundle is discoverable and hash-addressed.
- `PASS` **artifact_index_discoverable** — artifact index items=6 (+10)
  - Player meaning: The export artifact index explains where evidence files are located.
- `PASS` **replay_artifact_discoverable** — replays=2 payload=game\out\artifacts\battle_replays.json (+10)
  - Player meaning: Replay evidence is present in the export/report surface.
- `PASS` **html_evidence_discoverable** — html=progression_source\progression_30min_report.html (+10)
  - Player meaning: A non-programmer can open a readable HTML evidence report.
- `PASS` **player_route_summary_present** — what happened / why it matters / what next summary is present (+10)
  - Player meaning: The report explains what happened, why it matters, and what the player should do next.

## Discoverable surfaces

- `artifact_index`: `reports\game_artifact_index.json`
- `build_finish_report`: `reports\build_finished_build_job_e62cfc33e948.json`
- `build_start_report`: `reports\build_start_v_001_progression_build_farm_001.json`
- `export_bundle_file`: `exports\game_mvp_v1.zip`
- `export_bundle_report`: `reports\game_export_bundle.json`
- `latest_action_report`: `reports\last_action_guest_00001.json`
- `progression_html`: `progression_source\progression_30min_report.html`
- `replay_payload`: `game\out\artifacts\battle_replays.json`
- `replay_report`: `reports\game_battle_replays.json`
- `travel_arrived_report`: `reports\travel_arrived_c80791a90bb5bb0b.json`
- `travel_started_report`: `reports\travel_started_c80791a90bb5bb0b.json`
