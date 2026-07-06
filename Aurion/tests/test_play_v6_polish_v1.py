"""Static contract checks for V6 play polish (motion hooks + screenshot selectors)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "aurion_web"
CSS = (WEB / "play.css").read_text(encoding="utf-8")
JS = "\n".join(
    (WEB / rel).read_text(encoding="utf-8")
    for rel in (
        "js/shell_rails.js",
        "js/world.js",
    )
)


def test_build_queue_pulse_animation_defined():
    assert "@keyframes buildQueuePulse" in CSS
    assert ".build-queue-pulse" in CSS


def test_march_chip_pulse_animation_defined():
    assert "@keyframes marchChipPulse" in CSS
    assert ".march-chip-pulse" in CSS


def test_build_queue_screenshot_hook():
    assert 'data-testid="build-queue-item"' in JS
    assert "build-queue-item" in JS and "build-queue-pulse" in JS


def test_march_chip_screenshot_hook():
    assert 'dataset.testid="march-chip"' in JS or 'data-testid="march-chip"' in JS
    assert "march-chip-pulse" in JS
