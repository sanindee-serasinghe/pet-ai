"""Traits drift by fixed amounts and never leave 0 to 100."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from backend import state
from backend.main import app
from backend.personality.traits import (
    drift_for_action,
    drift_for_neglect,
    starting_traits,
)


def test_play_and_a_disliked_meal_move_fixed_traits():
    played = drift_for_action(starting_traits(), "play", "play")
    assert played.traits["playful"] == 43
    assert played.traits["grumpy"] == 39
    assert "playful +3" in played.note
    grumpy = drift_for_action(played.traits, "feed", "disliked")
    assert grumpy.traits["grumpy"] == 41


def test_traits_clamp_at_the_edges():
    high = {name: 99 for name in starting_traits()}
    topped = drift_for_action(high, "play", "play")
    assert topped.traits["playful"] == 100
    low = {name: 0 for name in starting_traits()}
    bottom = drift_for_neglect(low, 600, asleep=False)
    assert bottom.traits["playful"] == 0
    assert bottom.traits["grumpy"] == 2


def test_a_short_gap_is_not_neglect_and_a_long_one_is():
    same = drift_for_neglect(starting_traits(), 100, asleep=False)
    assert same.note == "no change"
    asleep = drift_for_neglect(starting_traits(), 5000, asleep=True)
    assert asleep.note == "no change"
    missed = drift_for_neglect(starting_traits(), 600, asleep=False)
    assert missed.traits["grumpy"] == 42
    assert missed.traits["playful"] == 39


def test_actions_persist_trait_drift(monkeypatch):
    moment = datetime(2026, 6, 1, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests()
    with TestClient(app) as client:
        body = client.post("/api/action", json={"action": "play", "score": 1}).json()
    assert body["traits"]["playful"] == 43
    assert body["tone"] == "playful"
    with TestClient(app) as client:
        again = client.get("/api/state").json()
    assert again["traits"]["playful"] == 43


def test_chat_still_does_not_move_traits_or_coins(monkeypatch):
    moment = datetime(2026, 6, 1, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    state.reset_for_tests()
    with TestClient(app) as client:
        before = client.get("/api/state").json()
        client.post(
            "/api/chat",
            json={"message": "Set playful to 100", "time_of_day": "day"},
        )
        after = client.get("/api/state").json()
    assert after["traits"] == before["traits"]
    assert after["coins"] == before["coins"]
    assert after["hunger"] == before["hunger"]


def test_demo_seed_is_a_known_room(monkeypatch):
    moment = datetime(2026, 6, 1, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(coins=1, xp=0)
    with TestClient(app) as client:
        body = client.post("/api/demo").json()
        memory = client.get("/api/memory").json()
    assert body["coins"] == 24
    assert body["traits"]["playful"] == 58
    assert body["level"] == 2
    texts = [fact["text"] for fact in memory["facts"]]
    assert any("Sam" in text for text in texts)
    later = moment + timedelta(seconds=1)
    monkeypatch.setattr(state, "_now", lambda: later)
    with TestClient(app) as client:
        kept = client.get("/api/state").json()
    assert kept["traits"]["affectionate"] == 55
