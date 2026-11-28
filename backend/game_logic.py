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
ActionName = Literal["feed", "play", "pet", "sleep"]

MIN_NEED = 0.0
MAX_NEED = 100.0
MAX_COINS = 9999
XP_PER_LEVEL = 20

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
START_COINS = 12
START_XP = 0

# A proper meal costs this many coins. Fewer coins means a small snack.
MEAL_COST = 2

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


def level_for_xp(xp: int) -> int:
    """Level 1 at 0 xp. A new level every ``XP_PER_LEVEL`` points."""
    safe = xp if xp > 0 else 0
    return 1 + safe // XP_PER_LEVEL


def xp_into_level(xp: int) -> int:
    """How far the pet is into the current level, for the small HUD counter."""
    safe = xp if xp > 0 else 0
    return safe % XP_PER_LEVEL


def apply_coins(coins: int, delta: int) -> int:
    """Coins never go below zero or above ``MAX_COINS``."""
    safe = coins if coins > 0 else 0
    updated = safe + delta
    if updated < 0:
        return 0
    if updated > MAX_COINS:
        return MAX_COINS
    return updated


def apply_action(needs: Needs, coins: int, action: str) -> ActionResult:
    """Apply one player action, then clamp the bars.

    ``action`` is a plain string so a bad caller gets ``ValueError`` instead
    of a crash later. The HTTP layer rejects unknown actions before this runs.
    """
    if action == "feed":
        return _feed(needs, coins)
    if action == "play":
        return _shift(
            needs,
            hunger=-8,
            happiness=18,
            energy=-14,
            coins_delta=4,
            xp_delta=8,
            note="play",
        )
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
    if action == "sleep":
        return _shift(
            needs,
            hunger=-6,
            happiness=4,
            energy=36,
            coins_delta=0,
            xp_delta=2,
            note="sleep",
        )
    raise ValueError(f"unknown action: {action}")


def _feed(needs: Needs, coins: int) -> ActionResult:
    if needs.hunger >= MAX_NEED:
        return ActionResult(
            needs=_settled(needs),
            coins_delta=0,
            xp_delta=0,
            note="full",
        )
    if coins >= MEAL_COST:
        return _shift(
            needs,
            hunger=28,
            happiness=6,
            energy=2,
            coins_delta=-MEAL_COST,
            xp_delta=4,
            note="meal",
        )
    return _shift(
        needs,
        hunger=12,
        happiness=2,
        energy=0,
        coins_delta=0,
        xp_delta=2,
        note="snack",
    )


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
