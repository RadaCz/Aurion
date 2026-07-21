"""Completion report bodies show a humanized detail, never a raw id or the title again.

Owner playtest: a quest-reward card read "Quest reward — Quest reward claimed:
t2_found_village" — the body restated the title AND leaked the raw quest id, and
"Training complete — Training complete: +5 Militia" / "Built Barracks Lv2 completed"
were the same card shape. Two guards keep it fixed:
  1. feedLocalizeParams humanizes the `quest` param (id -> its quest title), like it
     already does for building/unit/terrain.
  2. the feed summary i18n strings carry only the detail — they do not re-open with
     the completion verb that the card title already states.
Static contracts.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.product]

WEB = Path(__file__).resolve().parents[1] / "aurion_web"


def test_feed_localize_params_humanizes_quest():
    src = (WEB / "js" / "reports.js").read_text(encoding="utf-8")
    fn = src.split("function feedLocalizeParams", 1)[1]
    fn = fn[: fn.index("\nfunction ")]
    assert 'resolve("quest"' in fn or "resolve('quest'" in fn, (
        "feedLocalizeParams must humanize the quest param (id -> title), or the raw "
        "quest id leaks into the report body"
    )


@pytest.mark.parametrize("rel", ["i18n/en.js", "i18n/cs.js"])
def test_completion_summaries_do_not_restate_the_title(rel: str):
    src = (WEB / rel).read_text(encoding="utf-8")

    def _val(key: str) -> str:
        line = next(l for l in src.splitlines() if l.strip().startswith(f'"{key}"'))
        return line.split(":", 1)[1].strip().strip(",").strip('"')

    # the card title already says "Quest reward" / "Training complete" /
    # "Construction complete"; the body must not repeat it.
    banned = ("Quest reward", "Training complete", "Built ", "Odměna za úkol",
              "Výcvik dokončen", "Dokončena stavba")
    for key in ("feed.questRewardClaimed", "feed.trainComplete",
                "feed.buildFinished", "feed.buildFinishedNoLvl"):
        val = _val(key)
        assert not any(b in val for b in banned), (
            f"{rel}:{key} restates the card title ({val!r}); the body should carry only the detail"
        )
