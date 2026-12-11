"""Shapes of the JSON this API accepts and returns.

The browser may send an action, an item id, or a mini-game score. It cannot
send a mood, a coin total, or a meter. Those are computed on the server.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MoodName = Literal["happy", "sad", "sleepy", "hungry", "excited"]
ActionName = Literal["feed", "gift", "play", "pet", "sleep", "wake"]
StanceName = Literal["like", "dislike", "neutral"]
KindName = Literal["food", "gift"]


class ActionRequest(BaseModel):
    """Body of ``POST /api/action``."""

    model_config = ConfigDict(extra="forbid")

    action: ActionName = Field(description="feed, gift, play, pet, sleep, or wake.")
    item_id: str | None = Field(default=None, max_length=40, pattern=r"^[a-z0-9_]+$")
    score: int | None = Field(default=None, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def check_fields(self) -> ActionRequest:
        if self.action in ("feed", "gift") and self.item_id is None:
            raise ValueError("item_id is required for feed and gift")
        if self.action not in ("feed", "gift") and self.item_id is not None:
            raise ValueError("item_id is only valid for feed and gift")
        if self.action == "play" and self.score is None:
            raise ValueError("score is required for play")
        if self.action != "play" and self.score is not None:
            raise ValueError("score is only valid for play")
        return self


class ShopRequest(BaseModel):
    """Body of ``POST /api/shop``."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, max_length=40, pattern=r"^[a-z0-9_]+$")


class InventoryItemOut(BaseModel):
    id: str
    name: str
    kind: KindName
    quantity: int = Field(ge=0)
    stance: StanceName


class ShopItemOut(BaseModel):
    id: str
    name: str
    kind: KindName
    price: int = Field(ge=0)
    stance: StanceName
    blurb: str


class ChatRequest(BaseModel):
    """Body of ``POST /api/chat``. The text cannot carry game numbers."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=240)
    time_of_day: Literal["day", "evening", "night"] | None = None

    @model_validator(mode="after")
    def message_has_words(self) -> ChatRequest:
        self.message = " ".join(self.message.split())
        if not self.message:
            raise ValueError("message is empty")
        return self


class TraitsOut(BaseModel):
    playful: int = Field(ge=0, le=100)
    shy: int = Field(ge=0, le=100)
    curious: int = Field(ge=0, le=100)
    affectionate: int = Field(ge=0, le=100)
    grumpy: int = Field(ge=0, le=100)


class MemoryFactOut(BaseModel):
    kind: str
    text: str


class MemoryOut(BaseModel):
    facts: list[MemoryFactOut]
    recent: list[str]


class ChatOut(BaseModel):
    """A spoken line. ``fallback`` means the provider was not used."""

    reply: str
    provider: str
    fallback: bool


class EventOut(BaseModel):
    id: int
    happened_at: datetime
    kind: str
    item_id: str | None = None
    note: str | None = None
    score: int | None = None
    summary: str


class PetStateOut(BaseModel):
    """Body of ``GET /api/state`` and of a successful action.

    Meters are integers from 0 to 100. Hunger is fullness: 100 is well fed.
    ``mood`` is sleepy while the pet is asleep, otherwise it is derived from
    the meters. ``last_note`` is a short rule tag, not a line of dialogue.
    """

    name: str
    level: int = Field(ge=1)
    xp: int = Field(ge=0)
    xp_into_level: int = Field(ge=0)
    xp_per_level: int = Field(ge=1)
    coins: int = Field(ge=0)
    hunger: int = Field(ge=0, le=100)
    happiness: int = Field(ge=0, le=100)
    energy: int = Field(ge=0, le=100)
    mood: MoodName
    asleep: bool
    last_action: str | None = None
    last_note: str | None = None
    last_item_id: str | None = None
    inventory: list[InventoryItemOut]
    traits: TraitsOut
    tone: str
    trait_note: str = ""
    server_time: datetime = Field(
        description=(
            "UTC time used for decay. Day and night on screen use the browser clock."
        ),
    )
