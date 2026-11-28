"""Rules for decay, clamping, actions, and mood. No web server in here."""

import pytest

from backend.catalogue import CATALOGUE, item_by_id, stance_for
from backend.game_logic import (
    DECAY_PER_SECOND,
    DISLIKE_HAPPINESS,
    LIKE_HAPPINESS_BONUS,
    LIKE_HUNGER_BONUS,
    MAX_COINS,
    PLAY_COIN_CAP,
    PLAY_SCORE_CAP,
    Needs,
    apply_action,
    apply_coins,
    apply_decay,
    apply_item,
    apply_time,
    derive_mood,
    displayed_mood,
    level_for_xp,
    present_need,
    resolve_play,
    xp_into_level,
    xp_span_for_level,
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


def test_catalogue_is_the_food_and_gift_list():
    ids = {item.id for item in CATALOGUE}
    assert ids == {"strawberry", "fish", "cake", "yarn_ball", "flower", "sock"}
    assert stance_for("strawberry") == "like"
    assert stance_for("fish") == "dislike"
    assert stance_for("cake") == "neutral"


def test_a_liked_food_adds_a_bonus_on_top_of_the_catalogue():
    item = item_by_id("strawberry")
    assert item is not None
    result = apply_item(
        Needs(40, 40, 40),
        kind=item.kind,
        hunger=item.hunger,
        happiness=item.happiness,
        energy=item.energy,
        stance="like",
    )
    assert result.note == "liked"
    assert result.needs.hunger == 40 + item.hunger + LIKE_HUNGER_BONUS
    assert result.needs.happiness == 40 + item.happiness + LIKE_HAPPINESS_BONUS
    assert result.xp_delta == 5


def test_a_disliked_food_still_feeds_but_drops_happiness():
    item = item_by_id("fish")
    assert item is not None
    result = apply_item(
        Needs(40, 40, 40),
        kind=item.kind,
        hunger=item.hunger,
        happiness=item.happiness,
        energy=item.energy,
        stance="dislike",
    )
    assert result.note == "disliked"
    assert result.needs.hunger == 40 + item.hunger
    assert result.needs.happiness == 40 + DISLIKE_HAPPINESS
    assert result.xp_delta == 1


def test_a_neutral_food_uses_the_catalogue_numbers():
    item = item_by_id("cake")
    assert item is not None
    result = apply_item(
        Needs(40, 40, 40),
        kind=item.kind,
        hunger=item.hunger,
        happiness=item.happiness,
        energy=item.energy,
        stance="neutral",
    )
    assert result.note == "neutral"
    assert result.needs == Needs(56, 52, 38)
    assert result.xp_delta == 3


def test_a_full_pet_is_not_fed():
    result = apply_item(
        Needs(100, 50, 50),
        kind="food",
        hunger=18,
        happiness=8,
        energy=1,
        stance="like",
    )
    assert result.note == "full"
    assert result.xp_delta == 0
    assert result.needs.hunger == 100


def test_food_clamps_at_one_hundred():
    result = apply_item(
        Needs(90, 98, 99),
        kind="food",
        hunger=18,
        happiness=8,
        energy=1,
        stance="like",
    )
    assert result.needs == Needs(100, 100, 100)


def test_play_reward_follows_the_score_and_then_stops():
    modest = resolve_play(Needs(50, 40, 30), 4)
    assert modest.note == "play"
    assert modest.needs == Needs(46, 56, 20)
    assert modest.coins_delta == 3
    assert modest.xp_delta == 6
    perfect = resolve_play(Needs(50, 40, 80), PLAY_SCORE_CAP)
    assert perfect.coins_delta == PLAY_COIN_CAP
    cheated = resolve_play(Needs(50, 40, 80), 5000)
    assert cheated.coins_delta == perfect.coins_delta
    assert cheated.xp_delta == perfect.xp_delta
    assert cheated.needs == perfect.needs


def test_petting_is_a_small_happiness_boost():
    result = apply_action(Needs(50, 50, 50), coins=3, action="pet")
    assert result.note == "pet"
    assert result.needs == Needs(50, 62, 48)
    assert result.coins_delta == 1
    assert result.xp_delta == 3


def test_sleep_restores_energy_and_slows_the_other_bars():
    rested = apply_time(Needs(50, 50, 40), 10, asleep=True)
    assert rested.energy == 48
    assert rested.hunger == 49.6
    assert rested.happiness == 49.8
    awake = apply_time(Needs(50, 50, 40), 10, asleep=False)
    assert awake.energy < 40


def test_sleep_clamps_energy_at_one_hundred():
    rested = apply_time(Needs(50, 50, 90), 100, asleep=True)
    assert rested.energy == 100


def test_actions_do_not_mutate_the_input():
    start = Needs(40, 40, 40)
    resolve_play(start, 3)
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
    ("xp", "level", "into", "span"),
    [
        (0, 1, 0, 20),
        (19, 1, 19, 20),
        (20, 2, 0, 30),
        (46, 2, 26, 30),
        (50, 3, 0, 40),
        (-5, 1, 0, 20),
    ],
)
def test_level_curve_gets_wider(xp, level, into, span):
    assert level_for_xp(xp) == level
    assert xp_into_level(xp) == into
    assert xp_span_for_level(xp) == span
