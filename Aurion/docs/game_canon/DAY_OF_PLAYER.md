# NOTE: This file is legacy. The authoritative MVP scope is in `docs/MVP.md`.

# Day of Player (Onboarding MVP loop)

This is the minimal **playable loop** from zero to the first battle.

## 1) Open Mini App
- Player opens the Telegram Mini App.
- The app shows:
  - current tick
  - resources
  - buildings
  - queues

## 2) Click Start
- Mini app sends `intent: "start"` (or bot command `/start`)
- Engine-side rule:
  - ensure player exists
  - ensure village exists
  - idempotent: clicking Start again must **not** create a second village

## 3) Build Farm (or HQ upgrade)
- Player chooses a building and submits BUILD.
- Response must show:
  - queued = true
  - applies_at_tick = X
  - completion_tick = Y

## 4) Train Militia
- Player submits TRAIN (unit=militia, count=N)
- Response must show:
  - queued + completion_tick

## 5) Send Attack
- Player submits ATTACK:
  - from_village_id
  - to_village_id (MVP: a second village created by a second test user OR a predefined dummy target)
  - troops (militia=N)
- Response shows travel/resolve tick.

## 6) Report
- Player requests REPORTS (list) and reads the battle report.
- The report is the truth:
  - outcome
  - losses
  - loot
  - state changes

## Rhythm rule
The player should learn:
- “do actions now”
- “wait for tick(s)”
- “come back after completion_tick”
