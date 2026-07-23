"""Training an army must take time proportional to its size.

Bug: unit_train_duration discarded `amount` (`_ = max(1, int(amount))`) and returned the
flat base duration, so 100 militia trained in the same 2 ticks as 1 — a fresh village could
field hundreds of troops in seconds, making mass-raid spam the dominant, thoughtless strategy
(the audit's #1 snowball path once raids actually pay loot). Duration now scales in waves of
5 (the Army UI's batch size): small trains stay one base wave so onboarding tempo is
unchanged, while a mass army costs proportional time.
"""

from __future__ import annotations

from game.mvp.unit_economy import unit_train_duration


def test_small_batches_stay_one_base_wave():
    # A wave (<=5) stays base duration — early army-building tempo is preserved, and the
    # amount=1 train-catalog/+1-button contract does not move.
    assert unit_train_duration("militia", amount=1) == 2
    assert unit_train_duration("militia", amount=5) == 2
    assert unit_train_duration("archer", amount=1) == 3


def test_duration_scales_in_waves_of_five():
    base = unit_train_duration("militia", amount=1)          # 2
    six = unit_train_duration("militia", amount=6)           # ceil(6/5)=2 waves
    hundred = unit_train_duration("militia", amount=100)     # 20 waves
    assert six == base * 2, f"6 militia is a second wave: {six} vs base {base}"
    assert hundred == base * 20, f"100 militia must cost 20 waves, got {hundred}"
    assert hundred > six > base, "duration must grow with batch size"


def test_train_speed_mult_still_scales_the_batch():
    slow = unit_train_duration("militia", amount=100, train_speed_mult=1.0)
    fast = unit_train_duration("militia", amount=100, train_speed_mult=2.0)
    assert fast < slow, "a faster barracks must still cut batch time"
    assert fast >= 1
