"""Rules for decay, clamping, actions, and mood. No web server in here."""

import pytest

from backend.game_logic import (
    DECAY_PER_SECOND,
    MAX_COINS,
    MEAL_COST,
    XP_PER_LEVEL,
    Needs,
    apply_action,
    apply_coins,
    apply_decay,
    derive_mood,
    displayed_mood,
    level_for_xp,
    present_need,
    xp_into_level,
)


def test_decay_rates_are_the_ones_we_ship():
    assert DECAY_PER_SECOND == {"hunger": 0.08, "happiness": 0.06, "energy": 0.05}


def test_one_second_of_decay_uses_those_rates():
    got = apply_decay(Needs(50, 50, 50), 1)
    assert got.hunger == pytest.approx(50 - 0.08)
    assert got.happiness == pytest.approx(50 - 0.06)
    assert got.energy == pytest.approx(50 - 0.05)


def test_zero_or_negative_elapsed_time_does_not_change_needs():
    start = Needs(10, 20, 30)
    assert apply_decay(start, 0) == start
    assert apply_decay(start, -40) == start


def test_a_long_absence_clamps_every_bar_at_zero():
    got = apply_decay(Needs(5, 0.2, 1), 10_000)
    assert got == Needs(0, 0, 0)


def test_decay_does_not_mutate_the_input():
    start = Needs(40, 50, 60)
    apply_decay(start, 25)
    assert start == Needs(40, 50, 60)


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (0, 0),
        (100, 100),
        (-10, 0),
        (140, 100),
        (68.4, 68),
        (68.5, 69),
        (0.5, 1),
    ],
)
def test_hud_rounding_is_half_up_and_clamped(value, shown):
    assert present_need(value) == shown


def test_sleepy_wins_even_if_the_pet_is_also_hungry_and_sad():
    assert derive_mood(Needs(hunger=0, happiness=0, energy=0)) == "sleepy"
    assert derive_mood(Needs(hunger=100, happiness=100, energy=24.9)) == "sleepy"


def test_energy_on_the_sleepy_line_is_not_sleepy():
    assert derive_mood(Needs(hunger=80, happiness=50, energy=25)) == "happy"


def test_hungry_wins_over_sad_and_excited():
    assert derive_mood(Needs(hunger=29.9, happiness=10, energy=25)) == "hungry"
    assert derive_mood(Needs(hunger=10, happiness=100, energy=100)) == "hungry"


def test_sad_when_happiness_is_low_and_the_body_is_otherwise_ok():
    assert derive_mood(Needs(hunger=30, happiness=34.9, energy=40)) == "sad"


def test_happy_is_the_ordinary_middle():
    assert derive_mood(Needs(hunger=30, happiness=35, energy=40)) == "happy"
    assert derive_mood(Needs(hunger=68, happiness=76, energy=72)) == "happy"


def test_the_face_uses_the_rounded_bars():
    # 54.6 is shown as 55, and 55 is enough energy to be excited.
    needs = Needs(hunger=50, happiness=80, energy=54.6)
    assert present_need(needs.energy) == 55
    assert derive_mood(needs) == "happy"
    assert displayed_mood(needs) == "excited"


def test_excited_needs_all_three_bars_in_a_good_place():
    assert derive_mood(Needs(hunger=45, happiness=80, energy=55)) == "excited"
    assert derive_mood(Needs(hunger=44, happiness=80, energy=55)) == "happy"
    assert derive_mood(Needs(hunger=45, happiness=79, energy=55)) == "happy"
    assert derive_mood(Needs(hunger=45, happiness=80, energy=54)) == "happy"


def test_meal_when_the_pet_can_afford_it():
    result = apply_action(Needs(40, 40, 40), coins=MEAL_COST, action="feed")
    assert result.note == "meal"
    assert result.coins_delta == -MEAL_COST
    assert result.xp_delta == 4
    assert result.needs == Needs(68, 46, 42)


def test_snack_when_coins_are_short():
    result = apply_action(Needs(40, 40, 40), coins=MEAL_COST - 1, action="feed")
    assert result.note == "snack"
    assert result.coins_delta == 0
    assert result.xp_delta == 2
    assert result.needs == Needs(52, 42, 40)


def test_feeding_a_full_pet_does_not_spend_coins_or_grant_xp():
    result = apply_action(Needs(100, 50, 50), coins=10, action="feed")
    assert result.note == "full"
    assert result.coins_delta == 0
    assert result.xp_delta == 0
    assert result.needs.hunger == 100


def test_feed_clamps_at_one_hundred():
    result = apply_action(Needs(90, 98, 99), coins=5, action="feed")
    assert result.needs == Needs(100, 100, 100)


def test_play_raises_happiness_spends_energy_and_pays_coins():
    result = apply_action(Needs(50, 40, 30), coins=0, action="play")
    assert result.note == "play"
    assert result.needs == Needs(42, 58, 16)
    assert result.coins_delta == 4
    assert result.xp_delta == 8


def test_play_clamps_energy_at_zero_and_happiness_at_one_hundred():
    result = apply_action(Needs(50, 95, 5), coins=0, action="play")
    assert result.needs.energy == 0
    assert result.needs.happiness == 100
    assert result.needs.hunger == 42


def test_petting_is_a_small_happiness_boost():
    result = apply_action(Needs(50, 50, 50), coins=3, action="pet")
    assert result.note == "pet"
    assert result.needs == Needs(50, 62, 48)
    assert result.coins_delta == 1
    assert result.xp_delta == 3


def test_sleep_restores_energy_and_costs_a_little_fullness():
    result = apply_action(Needs(3, 90, 80), coins=0, action="sleep")
    assert result.note == "sleep"
    assert result.needs == Needs(0, 94, 100)
    assert result.coins_delta == 0
    assert result.xp_delta == 2


def test_actions_do_not_mutate_the_input():
    start = Needs(40, 40, 40)
    apply_action(start, coins=5, action="play")
    assert start == Needs(40, 40, 40)


def test_unknown_action_is_rejected():
    with pytest.raises(ValueError, match="unknown action"):
        apply_action(Needs(1, 1, 1), coins=0, action="fly")


def test_coins_stay_inside_zero_and_the_cap():
    assert apply_coins(1, -5) == 0
    assert apply_coins(0, -1) == 0
    assert apply_coins(3, 4) == 7
    assert apply_coins(MAX_COINS, 10) == MAX_COINS
    assert apply_coins(-4, 2) == 2


@pytest.mark.parametrize(
    ("xp", "level", "into"),
    [
        (0, 1, 0),
        (19, 1, 19),
        (XP_PER_LEVEL, 2, 0),
        (XP_PER_LEVEL * 2 + 6, 3, 6),
        (-5, 1, 0),
    ],
)
def test_level_tracks_xp(xp, level, into):
    assert level_for_xp(xp) == level
    assert xp_into_level(xp) == into
