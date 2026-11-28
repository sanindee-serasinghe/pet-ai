"""HTTP API. The clock is frozen so decay does not flake between asserts."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend import state
from backend.game_logic import START_COINS
from backend.main import app


@pytest.fixture
def client(monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests()
    with TestClient(app) as test_client:
        yield test_client


def _qty(body: dict, item_id: str) -> int:
    for item in body["inventory"]:
        if item["id"] == item_id:
            return item["quantity"]
    return 0


def test_initial_state_is_a_content_happy_pet(client):
    body = client.get("/api/state").json()
    assert body["name"] == "Mochi"
    assert body["level"] == 1
    assert body["xp"] == 0
    assert body["xp_into_level"] == 0
    assert body["xp_per_level"] == 20
    assert body["coins"] == START_COINS
    assert body["hunger"] == 68
    assert body["happiness"] == 76
    assert body["energy"] == 72
    assert body["mood"] == "happy"
    assert body["asleep"] is False
    assert body["last_action"] is None
    assert body["last_note"] is None
    assert _qty(body, "strawberry") == 1
    assert _qty(body, "fish") == 1
    assert _qty(body, "sock") == 1
    assert body["server_time"].startswith("2026-06-01T12:00:00")


def test_a_liked_food_is_eaten_from_the_inventory(client):
    body = client.post(
        "/api/action",
        json={"action": "feed", "item_id": "strawberry"},
    ).json()
    assert body["hunger"] == 90
    assert body["happiness"] == 94
    assert body["energy"] == 73
    assert body["coins"] == START_COINS
    assert body["xp"] == 5
    assert body["level"] == 1
    assert body["mood"] == "excited"
    assert body["last_action"] == "feed"
    assert body["last_note"] == "liked"
    assert body["last_item_id"] == "strawberry"
    assert _qty(body, "strawberry") == 0


def test_a_disliked_food_feeds_without_the_smile(client):
    body = client.post("/api/action", json={"action": "feed", "item_id": "fish"}).json()
    assert body["hunger"] == 92
    assert body["happiness"] == 70
    assert body["energy"] == 75
    assert body["last_note"] == "disliked"
    assert _qty(body, "fish") == 0
    assert body["mood"] == "happy"


def test_a_disliked_gift_is_accepted_and_consumed(client):
    body = client.post("/api/action", json={"action": "gift", "item_id": "sock"}).json()
    assert body["happiness"] == 70
    assert body["hunger"] == 68
    assert body["last_note"] == "disliked"
    assert _qty(body, "sock") == 0


def test_missing_item_is_not_consumed_or_invented(client):
    before = client.get("/api/state").json()
    response = client.post("/api/action", json={"action": "feed", "item_id": "cake"})
    assert response.status_code == 409
    after = client.get("/api/state").json()
    assert after["hunger"] == before["hunger"]
    assert after["coins"] == before["coins"]
    assert _qty(after, "cake") == 0


def test_a_full_pet_keeps_the_food(client, monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(hunger=100, happiness=50, energy=50)
    with TestClient(app) as test_client:
        body = test_client.post(
            "/api/action",
            json={"action": "feed", "item_id": "strawberry"},
        ).json()
    assert body["last_note"] == "full"
    assert body["hunger"] == 100
    assert body["xp"] == 0
    assert _qty(body, "strawberry") == 1


def test_shop_purchase_spends_coins_and_stocks_the_item(client):
    bought = client.post("/api/shop", json={"item_id": "yarn_ball"}).json()
    assert bought["coins"] == START_COINS - 5
    assert _qty(bought, "yarn_ball") == 1
    assert bought["last_note"] == "bought"
    gift = client.post(
        "/api/action",
        json={"action": "gift", "item_id": "yarn_ball"},
    ).json()
    assert gift["last_note"] == "liked"
    assert gift["happiness"] == 98
    assert _qty(gift, "yarn_ball") == 0


def test_shop_refuses_a_purchase_the_pet_cannot_afford(client, monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(coins=2)
    with TestClient(app) as test_client:
        response = test_client.post("/api/shop", json={"item_id": "cake"})
        assert response.status_code == 409
        body = test_client.get("/api/state").json()
    assert body["coins"] == 2
    assert _qty(body, "cake") == 0


def test_play_score_is_capped_before_it_pays(client):
    modest = client.post("/api/action", json={"action": "play", "score": 4}).json()
    assert modest["coins"] == START_COINS + 3
    assert modest["xp"] == 6
    assert modest["happiness"] == 92
    assert modest["energy"] == 62
    assert modest["hunger"] == 64
    state.reset_for_tests()
    cheated = client.post("/api/action", json={"action": "play", "score": 5000}).json()
    perfect = 6
    assert cheated["coins"] == START_COINS + perfect
    assert cheated["xp"] == 12
    assert cheated["last_note"] == "play"


def test_play_crosses_into_the_next_level(client, monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(xp=18)
    with TestClient(app) as test_client:
        body = test_client.post(
            "/api/action",
            json={"action": "play", "score": 4},
        ).json()
    assert body["xp"] == 24
    assert body["level"] == 2
    assert body["xp_into_level"] == 4
    assert body["xp_per_level"] == 30


def test_pet_still_gives_a_small_boost(client):
    first = client.post("/api/action", json={"action": "pet"}).json()
    second = client.post("/api/action", json={"action": "pet"}).json()
    assert first["happiness"] == 88
    assert second["happiness"] == 100
    assert second["energy"] == 68
    assert second["coins"] == START_COINS + 2


def test_sleep_blocks_care_until_they_wake(client):
    asleep = client.post("/api/action", json={"action": "sleep"}).json()
    assert asleep["asleep"] is True
    assert asleep["mood"] == "sleepy"
    assert asleep["energy"] == 72
    refused = client.post(
        "/api/action",
        json={"action": "feed", "item_id": "strawberry"},
    )
    assert refused.status_code == 409
    still = client.get("/api/state").json()
    assert _qty(still, "strawberry") == 1
    play = client.post("/api/action", json={"action": "play", "score": 3})
    assert play.status_code == 409
    awake = client.post("/api/action", json={"action": "wake"}).json()
    assert awake["asleep"] is False
    assert awake["mood"] == "happy"


def test_sleep_restores_energy_as_time_passes(client, monkeypatch):
    start = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests()
    with TestClient(app) as test_client:
        test_client.post("/api/action", json={"action": "sleep"})
        clock["now"] = start + timedelta(seconds=10)
        body = test_client.get("/api/state").json()
    assert body["asleep"] is True
    assert body["energy"] == 80
    assert body["hunger"] == 68
    assert body["mood"] == "sleepy"


def test_a_long_nap_fills_energy_and_wakes_them(client, monkeypatch):
    start = datetime(2026, 6, 1, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests(energy=20)
    with TestClient(app) as test_client:
        test_client.post("/api/action", json={"action": "sleep"})
        clock["now"] = start + timedelta(seconds=200)
        body = test_client.get("/api/state").json()
    assert body["energy"] == 100
    assert body["asleep"] is False


def test_elapsed_time_decays_needs_and_leaves_coins_alone(client, monkeypatch):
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


def test_decay_is_applied_before_the_action(client, monkeypatch):
    start = datetime(2026, 6, 1, tzinfo=UTC)
    clock = {"now": start}
    monkeypatch.setattr(state, "_now", lambda: clock["now"])
    state.reset_for_tests()
    with TestClient(app) as test_client:
        test_client.get("/api/state")
        clock["now"] = start + timedelta(seconds=100)
        body = test_client.post(
            "/api/action",
            json={"action": "play", "score": 0},
        ).json()
    assert body["hunger"] == 56
    assert body["happiness"] == 78
    assert body["energy"] == 61


def test_a_long_absence_bottoms_out_and_reads_as_sleepy(client, monkeypatch):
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


def test_mood_follows_the_rounded_meters(client, monkeypatch):
    moment = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(state, "_now", lambda: moment)
    state.reset_for_tests(hunger=50, happiness=80, energy=54.6)
    with TestClient(app) as test_client:
        body = test_client.get("/api/state").json()
    assert body["energy"] == 55
    assert body["mood"] == "excited"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"action": "steal"},
        {"action": "feed", "mood": "excited"},
        {"action": "feed", "coins": 999},
        {"action": "feed"},
        {"action": "play"},
        {"action": "play", "score": -1},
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


def test_events_record_the_care_for_later_memory(client):
    client.post("/api/action", json={"action": "feed", "item_id": "strawberry"})
    events = client.get("/api/events").json()
    assert events[0]["kind"] == "feed"
    assert events[0]["item_id"] == "strawberry"
    assert events[0]["note"] == "liked"
    assert "liked" in events[0]["summary"]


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
    assert "/api/shop" in spec["paths"]
    schema = spec["components"]["schemas"]["ActionRequest"]
    assert schema["properties"]["action"]["enum"] == [
        "feed",
        "gift",
        "play",
        "pet",
        "sleep",
        "wake",
    ]
