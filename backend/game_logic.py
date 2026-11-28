"""Pure rules for the pet.

Nothing here reads the clock, the network, or a database. Callers pass the
current numbers and how many seconds have passed. The functions return the
next numbers. That split is what keeps the game testable, and it is what
stops a future language model from quietly changing the rules.

Meters are satisfaction scores from 0 to 100. A high hunger bar means the
pet is well fed, not that it is desperate. All three bars fall as real time
passes, and actions push them back up or spend them. Mood is a label derived
from those bars by the rules in :func:`derive_mood`. First match wins.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

NeedName = Literal["hunger", "happiness", "energy"]
Mood = Literal["happy", "sad", "sleepy", "hungry", "excited"]
ActionName = Literal["feed", "gift", "play", "pet", "sleep", "wake"]

MIN_NEED = 0.0
MAX_NEED = 100.0
MAX_COINS = 9999
MAX_STACK = 99

# Level 1 needs 20 xp. Each later level needs 10 more than the one before.
LEVEL_BASE_XP = 20
LEVEL_XP_STEP = 10

# A catch game can claim at most this many catches, and pay at most this many coins.
PLAY_SCORE_CAP = 10
PLAY_COIN_CAP = 6

# While asleep, energy comes back and the other bars fall more slowly.
SLEEP_ENERGY_PER_SECOND = 0.8
SLEEP_HUNGER_PER_SECOND = 0.04
SLEEP_HAPPINESS_PER_SECOND = 0.02

LIKE_HAPPINESS_BONUS = 10
LIKE_HUNGER_BONUS = 4
DISLIKE_HAPPINESS = -6.0

# Points lost per real second. Tuned so a reviewer can see the bars drift
# during a sitting, without the pet collapsing in the first minute.
DECAY_PER_SECOND: dict[NeedName, float] = {
    "hunger": 0.08,
    "happiness": 0.06,
    "energy": 0.05,
}

# The pet you meet when the process starts. Not a rule, just a starting point.
START_HUNGER = 68.0
START_HAPPINESS = 76.0
START_ENERGY = 72.0
START_COINS = 18
START_XP = 0

# Mood thresholds. Compared in the order written in derive_mood.
SLEEPY_BELOW = 25.0
HUNGRY_BELOW = 30.0
SAD_BELOW = 35.0
EXCITED_HAPPINESS = 80.0
EXCITED_ENERGY = 55.0
EXCITED_HUNGER = 45.0


@dataclass(frozen=True)
class Needs:
    """The three bars. Floats so slow decay can add up between polls."""

    hunger: float
    happiness: float
    energy: float


@dataclass(frozen=True)
class ActionResult:
    """What one action did. ``note`` is a rule tag, not a sentence to show."""

    needs: Needs
    coins_delta: int
    xp_delta: int
    note: str


def clamp(value: float, low: float = MIN_NEED, high: float = MAX_NEED) -> float:
    """Keep a need inside the bar. Values outside the range stick to the edge."""
    if value < low:
        return low
    if value > high:
        return high
    return value


def _stable(value: float) -> float:
    """Clamp, then keep four decimal places so tiny float noise does not drift."""
    return round(clamp(value), 4)


def _settled(needs: Needs) -> Needs:
    return Needs(_stable(needs.hunger), _stable(needs.happiness), _stable(needs.energy))


def present_need(value: float) -> int:
    """Whole number for the HUD. Halves round up, then the result is clamped."""
    shown = math.floor(_stable(value) + 0.5)
    if shown < 0:
        return 0
    if shown > 100:
        return 100
    return int(shown)


def apply_decay(needs: Needs, elapsed_seconds: float) -> Needs:
    """Lower every bar by the published per-second rate.

    Zero, negative, or non-finite elapsed time changes nothing. A long
    absence lands on zero rather than going negative.
    """
    elapsed = elapsed_seconds if elapsed_seconds > 0 else 0.0
    if elapsed == 0.0:
        return _settled(needs)
    return Needs(
        hunger=_stable(needs.hunger - DECAY_PER_SECOND["hunger"] * elapsed),
        happiness=_stable(needs.happiness - DECAY_PER_SECOND["happiness"] * elapsed),
        energy=_stable(needs.energy - DECAY_PER_SECOND["energy"] * elapsed),
    )


def displayed_mood(needs: Needs) -> Mood:
    """Mood for the integers the HUD shows.

    The store keeps decimals so slow decay can add up. The face uses the
    rounded bars, so a meter that reads 55 is treated as 55.
    """
    return derive_mood(
        Needs(
            float(present_need(needs.hunger)),
            float(present_need(needs.happiness)),
            float(present_need(needs.energy)),
        )
    )


def derive_mood(needs: Needs) -> Mood:
    """Pick one expression. The first matching rule wins.

    1. Sleepy when energy is under 25, even if the pet is also hungry or sad.
    2. Hungry when fullness is under 30.
    3. Sad when happiness is under 35.
    4. Excited only when all three bars are in a good place.
    5. Happy otherwise.
    """
    if needs.energy < SLEEPY_BELOW:
        return "sleepy"
    if needs.hunger < HUNGRY_BELOW:
        return "hungry"
    if needs.happiness < SAD_BELOW:
        return "sad"
    if (
        needs.happiness >= EXCITED_HAPPINESS
        and needs.energy >= EXCITED_ENERGY
        and needs.hunger >= EXCITED_HUNGER
    ):
        return "excited"
    return "happy"


def level_width(level: int) -> int:
    """XP required to finish ``level``. Level 1 is 20, then each level adds 10."""
    safe = level if level > 0 else 1
    return LEVEL_BASE_XP + (safe - 1) * LEVEL_XP_STEP


def level_progress(xp: int) -> tuple[int, int, int]:
    """Return ``(level, xp into this level, width of this level)``."""
    safe = xp if xp > 0 else 0
    level = 1
    cursor = 0
    while level < 99:
        width = level_width(level)
        if safe < cursor + width:
            return level, safe - cursor, width
        cursor += width
        level += 1
    width = level_width(level)
    return level, max(0, safe - cursor), width


def level_for_xp(xp: int) -> int:
    """Level 1 at 0 xp. Later levels ask for a wider band of xp."""
    level, _, _ = level_progress(xp)
    return level


def xp_into_level(xp: int) -> int:
    """How far the pet is into the current level, for the small HUD counter."""
    _, into, _ = level_progress(xp)
    return into


def xp_span_for_level(xp: int) -> int:
    """How much xp the current level takes, so the HUD can show ``6/30``."""
    _, _, width = level_progress(xp)
    return width


def apply_coins(coins: int, delta: int) -> int:
    """Coins never go below zero or above ``MAX_COINS``."""
    safe = coins if coins > 0 else 0
    updated = safe + delta
    if updated < 0:
        return 0
    if updated > MAX_COINS:
        return MAX_COINS
    return updated


def apply_time(needs: Needs, elapsed_seconds: float, *, asleep: bool) -> Needs:
    """Move the bars for elapsed real time.

    Awake, every bar decays. Asleep, energy is restored and the other two
    bars fall more slowly. The whole interval uses one mode. If a nap fills
    the energy bar, the caller wakes the pet at the end of the tick, and the
    next tick decays as usual.
    """
    if not asleep:
        return apply_decay(needs, elapsed_seconds)
    elapsed = elapsed_seconds if elapsed_seconds > 0 else 0.0
    if elapsed == 0.0:
        return _settled(needs)
    return Needs(
        hunger=_stable(needs.hunger - SLEEP_HUNGER_PER_SECOND * elapsed),
        happiness=_stable(needs.happiness - SLEEP_HAPPINESS_PER_SECOND * elapsed),
        energy=_stable(needs.energy + SLEEP_ENERGY_PER_SECOND * elapsed),
    )


def apply_action(needs: Needs, coins: int, action: str) -> ActionResult:
    """Apply a care action that does not consume an item.

    Feed, gifts, and play have their own functions. They need an item or a
    score, and hiding that behind this function made the old coin-meal rule.
    """
    if action == "pet":
        return _shift(
            needs,
            hunger=0,
            happiness=12,
            energy=-2,
            coins_delta=1,
            xp_delta=3,
            note="pet",
        )
    raise ValueError(f"unknown action: {action}")


def resolve_play(needs: Needs, score: int) -> ActionResult:
    """Turn a catch-game score into a reward.

    The score is clamped to ``PLAY_SCORE_CAP`` before any payout, and the
    coin payout is clamped again to ``PLAY_COIN_CAP``. A client that sends
    a huge score still gets the same reward as a perfect round.
    """
    caught = score if score > 0 else 0
    if caught > PLAY_SCORE_CAP:
        caught = PLAY_SCORE_CAP
    coins = 1 + caught // 2
    if coins > PLAY_COIN_CAP:
        coins = PLAY_COIN_CAP
    return _shift(
        needs,
        hunger=-4,
        happiness=8 + caught * 2,
        energy=-(6 + caught),
        coins_delta=coins,
        xp_delta=2 + caught,
        note="play",
    )


def apply_item(
    needs: Needs,
    *,
    kind: str,
    hunger: float,
    happiness: float,
    energy: float,
    stance: str,
) -> ActionResult:
    """Apply one food or gift, then clamp.

    A liked item adds a fixed bonus. A disliked item keeps the physical
    effect (food still feeds) but replaces the happiness change with a
    small loss. A full pet is not fed: the caller should keep the item.
    """
    if kind == "food" and needs.hunger >= MAX_NEED:
        return ActionResult(
            needs=_settled(needs),
            coins_delta=0,
            xp_delta=0,
            note="full",
        )
    bonus_hunger = 0.0
    joy = happiness
    xp = 3 if kind == "food" else 2
    note = "neutral"
    if stance == "like":
        bonus_hunger = LIKE_HUNGER_BONUS if kind == "food" else 0.0
        joy = happiness + LIKE_HAPPINESS_BONUS
        xp += 2
        note = "liked"
    elif stance == "dislike":
        joy = DISLIKE_HAPPINESS
        xp = 1
        note = "disliked"
    return _shift(
        needs,
        hunger=hunger + bonus_hunger,
        happiness=joy,
        energy=energy,
        coins_delta=0,
        xp_delta=xp,
        note=note,
    )


def describe_event(
    *,
    kind: str,
    note: str | None,
    item_name: str | None,
    score: int | None,
) -> str:
    """One factual sentence for the event log.

    Phase 4 can read these back. They are written by this function, not by
    a language model. ``item_name`` is a catalogue name.
    """
    name = item_name or "something"
    if kind == "feed" and note == "liked":
        return f"Fed {name}. Mochi liked it."
    if kind == "feed" and note == "disliked":
        return f"Fed {name}. Mochi did not like it."
    if kind == "feed" and note == "full":
        return f"Offered {name}, but Mochi was already full."
    if kind == "feed":
        return f"Fed {name}."
    if kind == "gift" and note == "liked":
        return f"Gave {name}. Mochi liked it."
    if kind == "gift" and note == "disliked":
        return f"Gave {name}. Mochi did not like it."
    if kind == "gift":
        return f"Gave {name}."
    if kind == "play":
        caught = score if score is not None and score > 0 else 0
        if caught > PLAY_SCORE_CAP:
            caught = PLAY_SCORE_CAP
        return f"Played catch and caught {caught}."
    if kind == "pet":
        return "Petted Mochi."
    if kind == "sleep":
        return "Mochi went to sleep."
    if kind == "wake":
        return "Mochi woke up."
    if kind == "shop":
        return f"Bought {name}."
    return "Something happened."


def _shift(
    needs: Needs,
    *,
    hunger: float,
    happiness: float,
    energy: float,
    coins_delta: int,
    xp_delta: int,
    note: str,
) -> ActionResult:
    return ActionResult(
        needs=Needs(
            hunger=_stable(needs.hunger + hunger),
            happiness=_stable(needs.happiness + happiness),
            energy=_stable(needs.energy + energy),
        ),
        coins_delta=coins_delta,
        xp_delta=xp_delta,
        note=note,
    )
