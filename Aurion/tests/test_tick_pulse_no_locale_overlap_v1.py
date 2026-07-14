"""P1-10 guard: `.tick-pulse` chip must not underlap the fixed locale switcher.

Owner reported (Round 5, 2026-07-14): "Tick counter není vidět celý — překrývá
ho en/cs přepínač". Repro in browser at 8099: `#localeSwitch` is
`position:fixed; right:12px; z:60`; `#tickPulse` is `position:static` inline in
`#topRow`. On desktop widths, tickPulse extends right up to viewport-edge, which
puts EN+CS buttons visually over the tick text.

Fix requires `.tick-pulse` to reserve horizontal space for the fixed switcher
(margin-right or padding-right). This guard reads aurion-shell.css and asserts
the invariant so a future edit that removes the reservation fails at commit
time — not in the next playtest.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = ROOT / "aurion_web" / "aurion-shell.css"


def _rule_body(css_text: str, selector: str) -> str:
    """Return the {...} body for the LAST occurrence of `selector` in css_text.
    Naive parser — assumes selector text appears verbatim and rules use `{...}`."""
    # Find every `selector{...}` block; return the last (cascade winner).
    pat = re.compile(re.escape(selector) + r"\s*\{([^{}]*)\}", re.MULTILINE)
    matches = pat.findall(css_text)
    return matches[-1].strip() if matches else ""


def test_locale_switch_still_fixed_top_right_v1() -> None:
    """Pre-check: this guard's assumption is that `#localeSwitch` is fixed on
    the right. If the design changes and it flows inline, the guard is moot and
    should be revisited."""
    css = CSS.read_text(encoding="utf-8")
    body = _rule_body(css, ".aurion-hud #localeSwitch")
    assert "position:fixed" in body.replace(" ", ""), (
        f".aurion-hud #localeSwitch no longer position:fixed — this guard's premise "
        f"(tick-pulse must reserve space for fixed switcher) is stale. Body: {body!r}"
    )
    assert "right:" in body, f".aurion-hud #localeSwitch has no right offset: {body!r}"


def test_tick_pulse_reserves_space_for_locale_switch_v1() -> None:
    """The core assertion. `.tick-pulse` must have right-margin or right-padding
    large enough for the fixed locale switcher (~90px + 12px right offset)."""
    css = CSS.read_text(encoding="utf-8")
    body = _rule_body(css, ".tick-pulse")
    assert body, f".tick-pulse rule not found in {CSS}"

    # Find margin-right or padding-right (allow whitespace variance).
    def _px(prop: str) -> int:
        m = re.search(prop + r"\s*:\s*(-?\d+)px", body)
        return int(m.group(1)) if m else 0

    mr = _px("margin-right")
    pr = _px("padding-right")
    reserved = max(mr, pr)

    # Threshold: locale switcher is ~90px wide + 12px right offset = ~102px total.
    # Any tick-pulse right edge extending past viewport-102 will underlap.
    # We assert ≥100px reserved — small buffer for the pill's own padding.
    assert reserved >= 100, (
        f".tick-pulse must reserve ≥100px on the right for the fixed #localeSwitch "
        f"(EN/CS buttons). Currently margin-right={mr}px padding-right={pr}px. "
        f"Owner repro (2026-07-14): en/cs visually covered the tick text. "
        f"Fix: add `margin-right: 108px;` to `.tick-pulse` in aurion-shell.css."
    )
