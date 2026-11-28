"""In-memory pet for this process.

Phase 2 replaces this module with SQLite. The pure rules in
:mod:`backend.game_logic` should stay put when that happens. Restarting the
server forgets the pet. That is expected in phase 1.

There is no HTTP route that resets the pet. :func:`reset_for_tests` exists
so the test suite can start from a known room.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock

from backend.config import DEFAULT_PET_NAME
from backend.game_logic import (
    START_COINS,
    START_ENERGY,
    START_HAPPINESS,
    START_HUNGER,
    START_XP,
    Needs,
    apply_action,
    apply_coins,
    apply_decay,
    clamp,
)

_lock = Lock()


@dataclass
class _Record:
    name: str
    xp: int
    coins: int
    needs: Needs
    last_tick: datetime
    last_action: str | None
    last_note: str | None


@dataclass(frozen=True)
class PetSnapshot:
    """A copy the caller can keep. Mutating it does not change the store."""

    name: str
    xp: int
    coins: int
    needs: Needs
    last_action: str | None
    last_note: str | None
    server_time: datetime


_record: _Record | None = None


def _now() -> datetime:
    return datetime.now(UTC)


def _fresh(
    now: datetime,
    *,
    hunger: float,
    happiness: float,
    energy: float,
    coins: int,
    xp: int,
) -> _Record:
    return _Record(
        name=DEFAULT_PET_NAME,
        xp=xp if xp > 0 else 0,
        coins=coins if coins > 0 else 0,
        needs=Needs(clamp(hunger), clamp(happiness), clamp(energy)),
        last_tick=now,
        last_action=None,
        last_note=None,
    )


def _advance(record: _Record, now: datetime) -> None:
    elapsed = (now - record.last_tick).total_seconds()
    if elapsed <= 0:
        return
    record.needs = apply_decay(record.needs, elapsed)
    record.last_tick = now


def _snapshot(record: _Record, now: datetime) -> PetSnapshot:
    return PetSnapshot(
        name=record.name,
        xp=record.xp,
        coins=record.coins,
        needs=record.needs,
        last_action=record.last_action,
        last_note=record.last_note,
        server_time=now,
    )


def _live(now: datetime) -> _Record:
    """Return the process pet, creating the starting one on first use."""
    global _record
    if _record is None:
        _record = _fresh(
            now,
            hunger=START_HUNGER,
            happiness=START_HAPPINESS,
            energy=START_ENERGY,
            coins=START_COINS,
            xp=START_XP,
        )
    return _record


def snapshot() -> PetSnapshot:
    """Decay up to the current moment and return the pet."""
    with _lock:
        now = _now()
        record = _live(now)
        _advance(record, now)
        return _snapshot(record, now)


def perform(action: str) -> PetSnapshot:
    """Decay first, then apply ``action``, so acting cannot skip time."""
    with _lock:
        now = _now()
        record = _live(now)
        _advance(record, now)
        result = apply_action(record.needs, record.coins, action)
        record.needs = result.needs
        record.coins = apply_coins(record.coins, result.coins_delta)
        gained = record.xp + result.xp_delta
        record.xp = gained if gained > 0 else 0
        record.last_action = action
        record.last_note = result.note
        return _snapshot(record, now)


def reset_for_tests(
    *,
    hunger: float = START_HUNGER,
    happiness: float = START_HAPPINESS,
    energy: float = START_ENERGY,
    coins: int = START_COINS,
    xp: int = START_XP,
) -> None:
    """Replace the in-memory pet. Not wired to a route."""
    global _record
    with _lock:
        _record = _fresh(
            _now(),
            hunger=hunger,
            happiness=happiness,
            energy=energy,
            coins=coins,
            xp=xp,
        )
