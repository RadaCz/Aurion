# V20 Synthetic Player Lab

Purpose: add a deterministic pre-human player-friction gate before inviting a real tester.

The lab does not prove that Aurion is fun. It proves that a new player can see a public CTA, a first-ten-minutes plan, visible reward/next-step surfaces, report/replay/proof discovery, and no dominant developer/debug dump on the primary game surface.

Run static mode:

```powershell
python -m tools.synthetic_player_lab_v1 --report-dir reports/synthetic_player_lab
```

Run tunnel mode after local proxy/ngrok is up:

```powershell
python -m tools.synthetic_player_lab_v1 --base-url https://YOUR-NGROK.ngrok-free.dev --report-dir reports/synthetic_player_lab_tunnel
```

Expected pass verdict:

```text
SYNTHETIC_PLAYER_READY
```

Interpretation:

- `SYNTHETIC_PLAYER_READY`: safe to run one honest human playtest packet.
- `SYNTHETIC_PLAYER_NEEDS_P1_POLISH`: fix listed P1 friction before inviting someone else.
- `SYNTHETIC_PLAYER_BLOCKED`: do not invite testers; fix P0 first.

Guardrail: this gate is advisory for player friction. It must not mutate Core, service.py, tick_runner.py, or truth state.

## V20 reward hook hardening

The initial lab found the concrete P1 friction `reward_panel_visible`: `#playerFirstRewardPanel` existed in HTML, but the UI core did not expose a reward helper.

V20 fixes this with:

- `betaPlayerSetReward(title, msg, next)`
- `betaPlayerFirstGoalStarted()`

The helper is UI-only. It does not mutate Core, does not call a game command endpoint, and does not change truth state. It only projects a first reward/next-step message after a successful web guest session.
