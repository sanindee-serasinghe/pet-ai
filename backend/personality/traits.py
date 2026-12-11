"""Trait numbers that drift from care. They never decide the meters.

Each trait is an integer from 0 to 100. The same action always moves them
by the same amount. Mood still comes from hunger, happiness, and energy.
"""

from __future__ import annotations

from dataclasses import dataclass

TRAITS = ("playful", "shy", "curious", "affectionate", "grumpy")
TRAIT_START = 40
NEGLECT_AFTER_SECONDS = 600
NEGLECT_STEPS_CAP = 3


@dataclass(frozen=True)
class TraitShift:
    traits: dict[str, int]
    note: str


def starting_traits() -> dict[str, int]:
    return {name: TRAIT_START for name in TRAITS}


def clamp_trait(value: int) -> int:
    if value < 0:
        return 0
    if value > 100:
        return 100
    return value


def _as_map(traits: dict[str, int]) -> dict[str, int]:
    safe = starting_traits()
    for name in TRAITS:
        if name in traits:
            safe[name] = clamp_trait(int(traits[name]))
    return safe


def _apply(traits: dict[str, int], **deltas: int) -> TraitShift:
    current = _as_map(traits)
    changes: list[str] = []
    for name, delta in deltas.items():
        if name not in current or delta == 0:
            continue
        updated = clamp_trait(current[name] + delta)
        moved = updated - current[name]
        current[name] = updated
        if moved:
            sign = "+" if moved > 0 else ""
            changes.append(f"{name} {sign}{moved}")
    note = ", ".join(changes) if changes else "no change"
    return TraitShift(traits=current, note=note)


def drift_for_action(
    traits: dict[str, int],
    action: str,
    note: str | None,
) -> TraitShift:
    """Move traits for one care action. Unknown actions change nothing."""
    if action == "play":
        return _apply(traits, playful=3, grumpy=-1, curious=1)
    if action == "pet":
        return _apply(traits, affectionate=2, shy=-1)
    if action == "sleep":
        return _apply(traits, grumpy=-1, shy=1)
    if action == "wake":
        return _apply(traits, curious=1)
    if action == "feed" and note == "liked":
        return _apply(traits, affectionate=2, playful=1)
    if action == "feed" and note == "disliked":
        return _apply(traits, grumpy=2)
    if action == "feed":
        return _apply(traits, affectionate=1)
    if action == "gift" and note == "liked":
        return _apply(traits, affectionate=2, playful=2)
    if action == "gift" and note == "disliked":
        return _apply(traits, grumpy=1, shy=1)
    if action == "gift":
        return _apply(traits, affectionate=1)
    return _apply(traits)


def drift_for_neglect(
    traits: dict[str, int],
    elapsed_seconds: float,
    *,
    asleep: bool,
) -> TraitShift:
    """A long awake absence nudges the pet grumpier. Sleep is not neglect."""
    if asleep or elapsed_seconds < NEGLECT_AFTER_SECONDS:
        return _apply(traits)
    steps = int(elapsed_seconds // NEGLECT_AFTER_SECONDS)
    if steps > NEGLECT_STEPS_CAP:
        steps = NEGLECT_STEPS_CAP
    return _apply(
        traits,
        grumpy=2 * steps,
        playful=-1 * steps,
        affectionate=-1 * steps,
    )


def dominant_trait(traits: dict[str, int]) -> str:
    """Highest trait. Ties keep the earlier name in ``TRAITS``."""
    safe = _as_map(traits)
    order = {name: index for index, name in enumerate(TRAITS)}
    return max(safe, key=lambda name: (safe[name], -order[name]))


def tone_line(traits: dict[str, int]) -> str:
    """One sentence for the prompt. It colours wording, not the rules."""
    safe = _as_map(traits)
    lead = dominant_trait(safe)
    parts = ", ".join(f"{name} {safe[name]}" for name in TRAITS)
    return (
        f"Tone: {lead}. Traits from 0 to 100: {parts}. "
        "Let the leading trait colour the wording. Do not change the numbers."
    )
