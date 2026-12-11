"""HTTP entry point.

Serves the room at ``/`` and the game API under ``/api``. Run it from the
repository root::

    uvicorn backend.main:app --reload

Then open http://127.0.0.1:8000. The pet is stored in SQLite, so a restart
keeps them and catches decay up from the last saved time.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from backend.config import FRONTEND_DIR
from backend.game_logic import (
    displayed_mood,
    level_for_xp,
    present_need,
    xp_into_level,
    xp_span_for_level,
)
from backend.llm.chat import RateLimited, reply_to_player
from backend.models import (
    ActionRequest,
    ChatOut,
    ChatRequest,
    EventOut,
    InventoryItemOut,
    MemoryFactOut,
    MemoryOut,
    PetStateOut,
    ShopItemOut,
    ShopRequest,
    TraitsOut,
)
from backend.state import (
    PetSnapshot,
    RuleBroken,
    buy,
    clear_memory,
    load_demo,
    memory_lines,
    perform,
    recent_events,
    shop_list,
    snapshot,
)


def _public(snap: PetSnapshot) -> PetStateOut:
    """Turn a snapshot into the JSON the browser is allowed to see."""
    mood = "sleepy" if snap.asleep else displayed_mood(snap.needs)
    return PetStateOut(
        name=snap.name,
        level=level_for_xp(snap.xp),
        xp=snap.xp,
        xp_into_level=xp_into_level(snap.xp),
        xp_per_level=xp_span_for_level(snap.xp),
        coins=snap.coins,
        hunger=present_need(snap.needs.hunger),
        happiness=present_need(snap.needs.happiness),
        energy=present_need(snap.needs.energy),
        mood=mood,
        asleep=snap.asleep,
        last_action=snap.last_action,
        last_note=snap.last_note,
        last_item_id=snap.last_item_id,
        inventory=[
            InventoryItemOut(
                id=item.id,
                name=item.name,
                kind=item.kind,  # type: ignore[arg-type]
                quantity=item.quantity,
                stance=item.stance,  # type: ignore[arg-type]
            )
            for item in snap.inventory
        ],
        traits=TraitsOut(**snap.traits),
        tone=snap.tone,
        trait_note=snap.trait_note,
        server_time=snap.server_time,
    )


def _guard(fn):
    try:
        return fn()
    except RuleBroken as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


def _server_time_of_day() -> str:
    """Fallback when the browser does not send the window's phase."""
    from datetime import UTC, datetime

    hour = datetime.now(UTC).hour
    if hour >= 20 or hour < 6:
        return "night"
    if hour >= 17:
        return "evening"
    return "day"


def _index_file() -> Path:
    index = FRONTEND_DIR / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"Missing the pet room page at {index}")
    return index


def create_app() -> FastAPI:
    app = FastAPI(
        title="Pet AI",
        version="0.3.0",
        description=(
            "A cosy virtual pet. Hunger, happiness, energy, mood, coins, "
            "and level are decided by code. Chat may only phrase that state. "
            "The default voice is an offline mock."
        ),
    )

    @app.middleware("http")
    async def security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/state", response_model=PetStateOut)
    def read_state() -> PetStateOut:
        """Current pet, after decay for the time since the last save."""
        return _public(snapshot())

    @app.post("/api/action", response_model=PetStateOut)
    def take_action(body: ActionRequest) -> PetStateOut:
        """Decay, apply one action, and return the new pet."""
        return _guard(lambda: _public(perform(body.action, body.item_id, body.score)))

    @app.get("/api/shop", response_model=list[ShopItemOut])
    def read_shop() -> list[ShopItemOut]:
        """Catalogue, prices, and whether this pet likes each item."""
        return [
            ShopItemOut(
                id=item.id,
                name=item.name,
                kind=item.kind,  # type: ignore[arg-type]
                price=item.price,
                stance=item.stance,  # type: ignore[arg-type]
                blurb=item.blurb,
            )
            for item in shop_list()
        ]

    @app.post("/api/shop", response_model=PetStateOut)
    def purchase(body: ShopRequest) -> PetStateOut:
        """Spend coins on one item. Real money is not a thing here."""
        return _guard(lambda: _public(buy(body.item_id)))

    @app.post("/api/chat", response_model=ChatOut)
    def chat(body: ChatRequest, request: Request) -> ChatOut:
        """Speak the current pet. The reply is not applied to the game."""
        host = request.client.host if request.client is not None else "local"
        when = body.time_of_day or _server_time_of_day()
        try:
            turn = reply_to_player(body.message, when, host)
        except RateLimited as exc:
            raise HTTPException(status_code=429, detail=exc.detail) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ChatOut(reply=turn.reply, provider=turn.provider, fallback=turn.fallback)

    @app.get("/api/memory", response_model=MemoryOut)
    def read_memory(request: Request) -> MemoryOut:
        """Facts and recent chat Mochi may repeat. The player can clear them."""
        host = request.client.host if request.client is not None else "local"
        facts, recent = memory_lines(host)
        return MemoryOut(
            facts=[MemoryFactOut(kind=fact.kind, text=fact.line()) for fact in facts],
            recent=recent,
        )

    @app.delete("/api/memory", response_model=MemoryOut)
    def forget_memory(request: Request) -> MemoryOut:
        """Drop saved facts and this browser's recent chat. The event log stays."""
        host = request.client.host if request.client is not None else "local"
        clear_memory(host)
        return MemoryOut(facts=[], recent=[])

    @app.post("/api/demo", response_model=PetStateOut)
    def demo_room() -> PetStateOut:
        """Load a sample afternoon. It replaces the current pet on this machine."""
        return _public(load_demo())

    @app.get("/api/events", response_model=list[EventOut])
    def read_events(limit: int = 20) -> list[EventOut]:
        """Recent care. Phase 4 memory will read this log."""
        return [
            EventOut(
                id=event.id,
                happened_at=event.happened_at,
                kind=event.kind,
                item_id=event.item_id,
                note=event.note,
                score=event.score,
                summary=event.summary,
            )
            for event in recent_events(limit)
        ]

    @app.get("/")
    def room() -> FileResponse:
        return FileResponse(_index_file())

    app.mount(
        "/static",
        StaticFiles(directory=FRONTEND_DIR),
        name="static",
    )
    return app


app = create_app()
