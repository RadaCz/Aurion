"""Stage C8.2.1 fixup blobs preserving parent CRLF where possible."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def hash_and_stage(path: str, text: str) -> None:
    h = subprocess.check_output(
        ["git", "hash-object", "-w", "--stdin"],
        input=text.encode("utf-8"),
        cwd=ROOT,
    ).decode().strip()
    subprocess.check_call(
        ["git", "update-index", "--add", "--cacheinfo", f"100644,{h},{path}"],
        cwd=ROOT,
    )


def head_text(path: str) -> str:
    return subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=ROOT).decode("utf-8")


def stage_defense_decision() -> None:
    blob = head_text("aurion_web/js/defense_decision.js")
    old = (
        'function openDefenseDecision() {\r\n'
        '  if (S.busy && S._defensePending) return;\r\n'
        '  DEFENSE_UI.open = true;'
    )
    new = (
        'function openDefenseDecision() {\r\n'
        '  if (S.busy && S._defensePending) return;\r\n'
        '  if (typeof suspendOnboardPlay === "function") suspendOnboardPlay("defense");\r\n'
        '  DEFENSE_UI.open = true;'
    )
    blob = blob.replace(old, new, 1)
    blob = blob.replace(
        '    onOpen: () => {\r\n      const box = $("#gameModalRoot .game-modal-box");',
        '    onOpen: () => {\r\n      document.body.classList.add("defense-decision-open");\r\n'
        '      const box = $("#gameModalRoot .game-modal-box");',
        1,
    )
    blob = blob.replace(
        '    onClose: () => {\r\n      const box = $("#gameModalRoot .game-modal-box");',
        '    onClose: () => {\r\n      document.body.classList.remove("defense-decision-open");\r\n'
        '      const box = $("#gameModalRoot .game-modal-box");',
        1,
    )
    blob = blob.replace(
        '      DEFENSE_UI.open = false;\r\n    },',
        '      DEFENSE_UI.open = false;\r\n'
        '      if (typeof resumeOnboardPlay === "function") resumeOnboardPlay("defense");\r\n'
        '    },',
        1,
    )
    hash_and_stage("aurion_web/js/defense_decision.js", blob)


def stage_onboard_play() -> None:
    blob = head_text("aurion_web/js/onboard_play.js")
    insert = (
        '\r\nfunction isOnboardPlaySuspended(){\r\n'
        '  return !!(S._onboardSuspended && Object.keys(S._onboardSuspended).length);\r\n'
        '}\r\n'
        '\r\nfunction suspendOnboardPlay(reason){\r\n'
        '  const key = String(reason || "default");\r\n'
        '  S._onboardSuspended = S._onboardSuspended || {};\r\n'
        '  if(!S._onboardSuspended[key]){\r\n'
        '    S._onboardSuspended[key] = true;\r\n'
        '    if(isOnboardPlayActive()){\r\n'
        '      S._onboardWasActiveBeforeSuspend = true;\r\n'
        '    }\r\n'
        '    hideOnboardOverlay();\r\n'
        '  }\r\n'
        '}\r\n'
        '\r\nfunction resumeOnboardPlay(reason){\r\n'
        '  const key = String(reason || "default");\r\n'
        '  if(!S._onboardSuspended || !S._onboardSuspended[key]) return;\r\n'
        '  delete S._onboardSuspended[key];\r\n'
        '  if(Object.keys(S._onboardSuspended).length) return;\r\n'
        '  if(S._onboardWasActiveBeforeSuspend && onboardShouldRun()){\r\n'
        '    S._onboardWasActiveBeforeSuspend = false;\r\n'
        '    renderOnboardPlay();\r\n'
        '  } else {\r\n'
        '    S._onboardWasActiveBeforeSuspend = false;\r\n'
        '  }\r\n'
        '}\r\n'
    )
    anchor = '\r\nfunction onboardStepCopy(step){'
    assert anchor in blob
    blob = blob.replace(anchor, insert + anchor, 1)
    blob = blob.replace(
        'function renderOnboardPlay(){\r\n  if(!onboardShouldRun())',
        'function renderOnboardPlay(){\r\n  if(isOnboardPlaySuspended()){ hideOnboardOverlay(); return; }\r\n'
        '  if(!onboardShouldRun())',
        1,
    )
    blob = blob.replace(
        'window.isOnboardPlayActive = isOnboardPlayActive;\r\nwindow.onboardSetStep = onboardSetStep;',
        'window.isOnboardPlayActive = isOnboardPlayActive;\r\n'
        'window.isOnboardPlaySuspended = isOnboardPlaySuspended;\r\n'
        'window.suspendOnboardPlay = suspendOnboardPlay;\r\n'
        'window.resumeOnboardPlay = resumeOnboardPlay;\r\n'
        'window.onboardSetStep = onboardSetStep;',
        1,
    )
    hash_and_stage("aurion_web/js/onboard_play.js", blob)


def stage_play_defense_css() -> None:
    blob = head_text("aurion_web/play-defense.css")
    block = (
        '#gameModalRoot.open[data-testid="defense-decision-modal"]{z-index:9000}\r\n'
        'body.defense-decision-open .onboard-overlay{display:none!important;pointer-events:none!important}\r\n'
        'body.defense-decision-open .onboard-play-highlight{\r\n'
        '  position:relative!important;z-index:auto!important;pointer-events:none!important;\r\n'
        '  box-shadow:none!important;\r\n'
        '}\r\n'
        'body.defense-decision-open #onboardRing,\r\n'
        'body.defense-decision-open #onboardCard,\r\n'
        'body.defense-decision-open #onboardBackdrop{display:none!important}\r\n'
        '\r\n'
    )
    blob = blob.replace(
        '/* C8.2 — retaliation defense decision surface */\r\n\r\n#defenseWarningHost',
        '/* C8.2 — retaliation defense decision surface */\r\n\r\n' + block + '#defenseWarningHost',
        1,
    )
    hash_and_stage("aurion_web/play-defense.css", blob)


def stage_lf_file(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    hash_and_stage(path, text)


def main() -> None:
    stage_defense_decision()
    stage_onboard_play()
    stage_play_defense_css()
    for rel in (
        "tools/c8_2_defense_browser_gate_v1.py",
        "tests/test_c8_2_gate_safety_v1.py",
        "tests/test_defense_decision_ui_c8_2_v1.py",
    ):
        stage_lf_file(rel)


if __name__ == "__main__":
    main()
