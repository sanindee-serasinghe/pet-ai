"""Short-term chat for this process. It is not the pet's saved life."""

from __future__ import annotations

from threading import Lock

from backend.memory.extract import ChatTurn, clip_untrusted

TURN_CAP = 6

_lock = Lock()
_sessions: dict[str, list[ChatTurn]] = {}


def reset_sessions() -> None:
    with _lock:
        _sessions.clear()


def recent_turns(client_key: str) -> list[ChatTurn]:
    with _lock:
        return list(_sessions.get(client_key, []))


def remember_exchange(client_key: str, player: str, mochi: str) -> None:
    """Keep the last few lines. Older ones fall off the end."""
    with _lock:
        turns = _sessions.setdefault(client_key, [])
        turns.append(ChatTurn("player", clip_untrusted(player)))
        turns.append(ChatTurn("mochi", clip_untrusted(mochi)))
        extra = len(turns) - TURN_CAP
        if extra > 0:
            del turns[:extra]


def clear_client(client_key: str) -> None:
    with _lock:
        _sessions.pop(client_key, None)
