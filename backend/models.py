"""Shapes of the JSON this API accepts and returns.

The browser may send an action name and nothing else. It cannot send a mood,
a coin total, or a meter. Those are computed on the server.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MoodName = Literal["happy", "sad", "sleepy", "hungry", "excited"]
ActionName = Literal["feed", "play", "pet", "sleep"]


class ActionRequest(BaseModel):
    """Body of ``POST /api/action``."""

    model_config = ConfigDict(extra="forbid")

    action: ActionName = Field(
        description="feed, play, pet, or sleep. Any other value is a 422.",
    )


class PetStateOut(BaseModel):
    """Body of ``GET /api/state`` and of a successful action.

    Meters are integers from 0 to 100. Hunger is fullness: 100 is well fed.
    ``mood`` is derived from the meters. ``last_note`` is a short rule tag
    such as ``meal`` or ``play``, not a line of dialogue.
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
    last_action: str | None = None
    last_note: str | None = None
    server_time: datetime = Field(
        description=(
            "UTC time used for decay. Day and night on screen use the browser clock."
        ),
    )
