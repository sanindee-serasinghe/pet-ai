"""HTTP API. The clock is frozen so decay does not flake between asserts."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend import state
from backend.main import app


@pytest.fixture
def client(monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests()
    with TestClient(app) as test_client:
        yield test_client


def test_initial_state_is_a_content_happy_pet(client):
    body = client.get("/api/state").json()
    assert body["name"] == "Mochi"
    assert body["level"] == 1
    assert body["xp"] == 0
    assert body["xp_into_level"] == 0
    assert body["xp_per_level"] == 20
    assert body["coins"] == 12
    assert body["hunger"] == 68
    assert body["happiness"] == 76
    assert body["energy"] == 72
    assert body["mood"] == "happy"
    assert body["last_action"] is None
    assert body["last_note"] is None
    assert body["server_time"].startswith("2026-06-01T12:00:00")


def test_feed_buys_a_meal_and_can_tip_the_mood_to_excited(client):
    body = client.post("/api/action", json={"action": "feed"}).json()
    assert body["hunger"] == 96
    assert body["happiness"] == 82
    assert body["energy"] == 74
    assert body["coins"] == 10
    assert body["xp"] == 4
    assert body["mood"] == "excited"
    assert body["last_action"] == "feed"
    assert body["last_note"] == "meal"


def test_play_spends_energy_and_pays_out(client):
    body = client.post("/api/action", json={"action": "play"}).json()
    assert body["hunger"] == 60
    assert body["happiness"] == 94
    assert body["energy"] == 58
    assert body["coins"] == 16
    assert body["xp"] == 8
    assert body["mood"] == "excited"
    assert body["last_note"] == "play"


def test_pet_and_sleep_from_the_start_of_a_visit(client):
    patted = client.post("/api/action", json={"action": "pet"}).json()
    assert patted["happiness"] == 88
    assert patted["energy"] == 70
    assert patted["hunger"] == 68
    assert patted["coins"] == 13
    assert patted["mood"] == "excited"

    state.reset_for_tests()
    slept = client.post("/api/action", json={"action": "sleep"}).json()
    assert slept["energy"] == 100
    assert slept["hunger"] == 62
    assert slept["happiness"] == 80
    assert slept["coins"] == 12
    assert slept["mood"] == "excited"
    assert slept["last_note"] == "sleep"


def test_two_pats_at_the_same_moment_do_not_decay_in_between(client):
    first = client.post("/api/action", json={"action": "pet"}).json()
    second = client.post("/api/action", json={"action": "pet"}).json()
    assert first["happiness"] == 88
    assert second["happiness"] == 100
    assert second["energy"] == 68
    assert second["coins"] == 14


def test_a_broke_pet_gets_a_snack(monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(hunger=40, happiness=40, energy=40, coins=1)
    with TestClient(app) as test_client:
        body = test_client.post("/api/action", json={"action": "feed"}).json()
    assert body["last_note"] == "snack"
    assert body["coins"] == 1
    assert body["hunger"] == 52
    assert body["happiness"] == 42
    assert body["energy"] == 40


def test_a_full_pet_is_not_charged_for_another_meal(monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(hunger=100, happiness=50, energy=50, coins=8)
    with TestClient(app) as test_client:
        body = test_client.post("/api/action", json={"action": "feed"}).json()
    assert body["last_note"] == "full"
    assert body["coins"] == 8
    assert body["hunger"] == 100
    assert body["xp"] == 0


def test_xp_crosses_into_the_next_level(monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(xp=18)
    with TestClient(app) as test_client:
        body = test_client.post("/api/action", json={"action": "play"}).json()
    assert body["xp"] == 26
    assert body["level"] == 2
    assert body["xp_into_level"] == 6


def test_mood_follows_the_rounded_meters(monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(hunger=50, happiness=80, energy=54.6)
    with TestClient(app) as test_client:
        body = test_client.get("/api/state").json()
    assert body["energy"] == 55
    assert body["happiness"] == 80
    assert body["hunger"] == 50
    assert body["mood"] == "excited"


def test_elapsed_time_decays_needs_and_leaves_coins_alone(monkeypatch):
    start = datetime(2026, 6, 1, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests()
    with TestClient(app) as test_client:
        before = test_client.get("/api/state").json()
        clock["now"] = start + timedelta(seconds=100)
        after = test_client.get("/api/state").json()
    assert before["hunger"] == 68
    assert after["hunger"] == 60
    assert after["happiness"] == 70
    assert after["energy"] == 67
    assert after["coins"] == before["coins"]
    assert after["xp"] == before["xp"]
    assert after["mood"] == "happy"


def test_decay_is_applied_before_the_action(monkeypatch):
    start = datetime(2026, 6, 1, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests()
    with TestClient(app) as test_client:
        test_client.get("/api/state")
        clock["now"] = start + timedelta(seconds=100)
        body = test_client.post("/api/action", json={"action": "play"}).json()
    # 100 seconds of decay, then play: hunger 60-8, happiness 70+18, energy 67-14.
    assert body["hunger"] == 52
    assert body["happiness"] == 88
    assert body["energy"] == 53
    assert body["mood"] == "happy"


def test_a_long_absence_bottoms_out_and_reads_as_sleepy(monkeypatch):
    start = datetime(2026, 6, 1, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests()
    with TestClient(app) as test_client:
        test_client.get("/api/state")
        clock["now"] = start + timedelta(days=3)
        body = test_client.get("/api/state").json()
    assert body["hunger"] == 0
    assert body["happiness"] == 0
    assert body["energy"] == 0
    assert body["mood"] == "sleepy"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"action": "steal"},
        {"action": "feed", "mood": "excited"},
        {"action": "feed", "coins": 999},
        {"action": 1},
    ],
)
def test_bad_actions_are_rejected_without_changing_state(client, payload):
    before = client.get("/api/state").json()
    response = client.post("/api/action", json=payload)
    assert response.status_code == 422
    after = client.get("/api/state").json()
    assert after["hunger"] == before["hunger"]
    assert after["happiness"] == before["happiness"]
    assert after["energy"] == before["energy"]
    assert after["coins"] == before["coins"]
    assert after["last_action"] is None


def test_action_route_is_post_only(client):
    assert client.get("/api/action").status_code == 405


def test_homepage_and_static_files_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert "Mochi" in page.text
    assert "Feed" in page.text
    assert "Inventory" in page.text

    script = client.get("/static/game.js")
    assert script.status_code == 200
    assert "textContent" in script.text or "postAction" in script.text

    style = client.get("/static/style.css")
    assert style.status_code == 200
    assert "time-night" in style.text


def test_security_headers(client):
    api = client.get("/api/state")
    page = client.get("/")
    for response in (api, page):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["x-frame-options"] == "DENY"
    assert api.headers["cache-control"] == "no-store"


def test_openapi_lists_the_game_routes(client):
    spec = client.get("/openapi.json").json()
    assert "/api/state" in spec["paths"]
    assert "/api/action" in spec["paths"]
    schema = spec["components"]["schemas"]["ActionRequest"]
    assert schema["properties"]["action"]["enum"] == ["feed", "play", "pet", "sleep"]
