"""One chat turn: read the pet, ask a provider to speak, write nothing back.

A turn may tick the same clock as ``GET /api/state``. It never applies an
action, and the model's text is not parsed into coins, meters, or items.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict
from dataclasses import dataclass
from threading import Lock

from backend.config import selected_llm_provider
from backend.game_logic import displayed_mood, level_for_xp, present_need
from backend.llm.prompt import VoiceFacts, build_system_prompt, fallback_line
from backend.llm.providers import ProviderError, build_provider
from backend.state import snapshot

MAX_REPLY_CHARS = 280
RATE_LIMIT = 6
RATE_WINDOW_SECONDS = 60.0

_lock = Lock()
_hits: dict[str, list[float]] = defaultdict(list)


class RateLimited(Exception):
    """This client has talked enough for the moment."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True)
class ChatTurn:
    reply: str
    provider: str
    fallback: bool


def reset_rate_limit() -> None:
    """Forget the in-memory counters. Tests use this. It is not a route."""
    with _lock:
        _hits.clear()


def allow_message(client_key: str, now: float | None = None) -> bool:
    """True when this client is still inside the recent-message cap."""
    moment = time.monotonic() if now is None else now
    with _lock:
        recent = [
            stamp for stamp in _hits[client_key] if moment - stamp < RATE_WINDOW_SECONDS
        ]
        if len(recent) >= RATE_LIMIT:
            _hits[client_key] = recent
            return False
        recent.append(moment)
        _hits[client_key] = recent
        return True


def clean_reply(text: str) -> str:
    """Keep a reply short and free of control characters."""
    cleaned = "".join(ch if ch.isprintable() else " " for ch in text)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > MAX_REPLY_CHARS:
        cleaned = cleaned[: MAX_REPLY_CHARS - 3].rstrip() + "..."
    return cleaned


def _facts(time_of_day: str) -> VoiceFacts:
    snap = snapshot()
    mood = "sleepy" if snap.asleep else displayed_mood(snap.needs)
    return VoiceFacts(
        name=snap.name,
        mood=mood,
        hunger=present_need(snap.needs.hunger),
        happiness=present_need(snap.needs.happiness),
        energy=present_need(snap.needs.energy),
        level=level_for_xp(snap.xp),
        asleep=snap.asleep,
        likes=snap.likes,
        dislikes=snap.dislikes,
        time_of_day=time_of_day,
    )


def reply_to_player(message: str, time_of_day: str, client_key: str) -> ChatTurn:
    """Speak the current pet. Provider failures become a fixed line."""
    if not allow_message(client_key):
        raise RateLimited("I've chattered enough for a minute. Sit with me?")
    facts = _facts(time_of_day)
    system = build_system_prompt(facts)
    provider_name = selected_llm_provider()
    try:
        provider = build_provider(provider_name, dict(os.environ))
        text = clean_reply(provider.complete(system, message))
        if not text:
            raise ProviderError("empty reply")
    except (ProviderError, OSError, TimeoutError):
        return ChatTurn(
            reply=fallback_line(facts.mood),
            provider=provider_name,
            fallback=True,
        )
    return ChatTurn(reply=text, provider=provider_name, fallback=False)
