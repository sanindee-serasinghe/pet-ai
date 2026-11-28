"""HTTP entry point.

Serves the room at ``/`` and the game API under ``/api``. Run it from the
repository root::

    uvicorn backend.main:app --reload

Then open http://127.0.0.1:8000. Reloading the process resets the pet,
because phase 1 keeps state in memory.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from backend.config import FRONTEND_DIR
from backend.game_logic import (
    XP_PER_LEVEL,
    displayed_mood,
    level_for_xp,
    present_need,
    xp_into_level,
)
from backend.models import ActionRequest, PetStateOut
from backend.state import PetSnapshot, perform, snapshot


def _public(snap: PetSnapshot) -> PetStateOut:
    """Turn a snapshot into the JSON the browser is allowed to see."""
    return PetStateOut(
        name=snap.name,
        level=level_for_xp(snap.xp),
        xp=snap.xp,
        xp_into_level=xp_into_level(snap.xp),
        xp_per_level=XP_PER_LEVEL,
        coins=snap.coins,
        hunger=present_need(snap.needs.hunger),
        happiness=present_need(snap.needs.happiness),
        energy=present_need(snap.needs.energy),
        mood=displayed_mood(snap.needs),
        last_action=snap.last_action,
        last_note=snap.last_note,
        server_time=snap.server_time,
    )


def _index_file() -> Path:
    index = FRONTEND_DIR / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"Missing the pet room page at {index}")
    return index


def create_app() -> FastAPI:
    app = FastAPI(
        title="Pet AI",
        version="0.1.0",
        description=(
            "A cosy virtual pet. Hunger, happiness, energy, mood, coins, "
            "and level are decided by code. Phase 1 has no language model."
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
        """Current pet, after decay for the time since the last tick."""
        return _public(snapshot())

    @app.post("/api/action", response_model=PetStateOut)
    def take_action(body: ActionRequest) -> PetStateOut:
        """Decay, apply one action, and return the new pet."""
        return _public(perform(body.action))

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
