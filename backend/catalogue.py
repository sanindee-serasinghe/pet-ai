"""The item list and Mochi's seeded tastes.

This is data, not a chain of special cases. The first time a database is
created, these rows are copied into the ``item`` table and onto the pet
profile. Effects are then read back from the database, so the stored
catalogue is what the shop and the inventory use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ItemKind = Literal["food", "gift"]
Stance = Literal["like", "dislike", "neutral"]


@dataclass(frozen=True)
class ItemDef:
    id: str
    name: str
    kind: ItemKind
    price: int
    hunger: float
    happiness: float
    energy: float
    blurb: str


CATALOGUE: tuple[ItemDef, ...] = (
    ItemDef(
        "strawberry",
        "Strawberry",
        "food",
        4,
        18,
        8,
        1,
        "A sweet little fruit.",
    ),
    ItemDef("fish", "Fish", "food", 6, 24, 6, 3, "A flaky bite."),
    ItemDef("cake", "Cake", "food", 8, 16, 12, -2, "A small slice."),
    ItemDef(
        "yarn_ball",
        "Yarn ball",
        "gift",
        5,
        0,
        12,
        -1,
        "Something to bat around.",
    ),
    ItemDef("flower", "Flower", "gift", 4, 0, 10, 0, "A single stem."),
    ItemDef("sock", "Sock", "gift", 3, 0, 8, 0, "A lost sock."),
)

# Seeded onto the pet row. Not rolled at random, so a new game is the same pet.
LIKES = frozenset({"strawberry", "yarn_ball", "flower"})
DISLIKES = frozenset({"fish", "sock"})

# What a brand-new pet is holding, so the first minute can show both tastes.
STARTER_PACK: tuple[tuple[str, int], ...] = (
    ("strawberry", 1),
    ("fish", 1),
    ("sock", 1),
)


def item_by_id(item_id: str) -> ItemDef | None:
    for item in CATALOGUE:
        if item.id == item_id:
            return item
    return None


def stance_for(item_id: str) -> Stance:
    if item_id in LIKES:
        return "like"
    if item_id in DISLIKES:
        return "dislike"
    return "neutral"
