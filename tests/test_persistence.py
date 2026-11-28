"""The file is the pet. Closing it and opening it again keeps the story."""

import sqlite3
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from backend import state
from backend.config import database_path
from backend.main import app


def test_restart_catches_decay_up_from_the_saved_timestamp(monkeypatch):
    start = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests()
    with TestClient(app) as client:
        first = client.get("/api/state").json()
        assert first["hunger"] == 68
    path = database_path()
    assert path.is_file()
    clock["now"] = start + timedelta(seconds=100)
    with TestClient(app) as client:
        second = client.get("/api/state").json()
    assert second["hunger"] == 60
    assert second["happiness"] == 70
    assert second["energy"] == 67
    assert second["coins"] == first["coins"]


def test_a_nap_survives_a_restart_and_keeps_restoring(monkeypatch):
    start = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests(energy=40)
    with TestClient(app) as client:
        asleep = client.post("/api/action", json={"action": "sleep"}).json()
        assert asleep["asleep"] is True
        assert asleep["energy"] == 40
    clock["now"] = start + timedelta(seconds=25)
    with TestClient(app) as client:
        later = client.get("/api/state").json()
    assert later["asleep"] is True
    assert later["energy"] == 60


def test_likes_come_from_the_saved_profile(monkeypatch):
    moment = datetime(2026, 6, 1, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(happiness=40)
    path = database_path()
    conn = sqlite3.connect(path)
    try:
        conn.execute("UPDATE pet SET likes = '', dislikes = 'strawberry'")
        conn.commit()
    finally:
        conn.close()
    with TestClient(app) as client:
        body = client.post(
            "/api/action",
            json={"action": "feed", "item_id": "strawberry"},
        ).json()
    assert body["last_note"] == "disliked"
    assert body["happiness"] == 34
