# Pet AI

Pet AI is a small, cosy virtual pet that runs in the browser. You look after Mochi in a single room: feed them, play, give them a pat, or send them to sleep. Hunger, happiness, energy, mood, coins, and level are all decided by ordinary Python. Nothing in this phase asks a language model what should happen.

This is phase 1 of 6. It is the first playable version: a room, four actions, needs that fall as real time passes, and a face that follows the mood the server calculated.

![Mochi's room, the phase 1 pet game](docs/screenshots/phase1.png)

## Features

**Built in this phase**

- A single room: bed, window, rug, shelf, plant, lamp, and a picture. The window and the room tint follow your computer's local time (day, evening, night).
- An original pet, drawn in SVG for this project. Mochi idles with a bob and a blink, and has faces for happy, sad, sleepy, hungry, and excited.
- Clicking Mochi bounces them and shows a short line from a fixed list. The Feed, Play, Pet, and Sleep buttons do the same with their own lines. None of that text comes from a model.
- A game-style status bar: name, level, experience, coins, and meters for hunger, happiness, and energy.
- Inventory, Shop, Activities, and Chat open a "coming soon" note. They are not built yet.
- `GET /api/state` and `POST /api/action`. The action body is checked by Pydantic. Unknown actions, and any extra fields, are rejected.

**Planned**

| Phase | What it adds |
| --- | --- |
| 2 | Richer care, an inventory, a shop that spends coins, and SQLite so a restart keeps the pet |
| 3 | Personality chat. The model may only be Gemini's free tier, Groq's free tier, or local Ollama. It speaks the mood. It does not choose it |
| 4 | Memory of recent care, so chat can refer to what you actually did |
| 5 | A slow shift in tone as you look after the pet. The meters stay with the rules |
| 6 | Polish: feel, accessibility, and the rough edges this first room still has |

There is a hard rule for every phase: no paid services. OpenAI is not a provider this project will use.

## Tech stack

- Browser: HTML, CSS, and JavaScript. No framework and no build step.
- Server: Python 3.11 or newer, [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), and [Uvicorn](https://www.uvicorn.org/).
- Tests: pytest and FastAPI's `TestClient` (this Starlette release uses `httpx2`; `httpx` is pinned as well).
- Lint: ruff.
- Persistence: not yet. The pet lives in memory. SQLite is phase 2.
- Language model: not yet. The folders and the allow-list are already there so phase 3 has an obvious home.

## Architecture

The browser draws what the API returns. It does not recompute the mood.

```mermaid
flowchart TB
  subgraph browser [Browser]
    Room[Room, pet, and HUD]
  end
  subgraph api [FastAPI]
    Routes["GET /api/state and POST /api/action"]
    Store[In-memory state]
  end
  subgraph rules [Pure Python]
    Logic[game_logic.py]
  end
  Room -->|"poll and actions"| Routes
  Routes --> Store
  Store --> Logic
  Routes --> Logic
```

Decay uses the server clock. The day, evening, and night tint uses the clock on your computer. Those are different on purpose: one is a game rule, the other is the light in the room.

A longer explanation, including why the rules stay out of any future model, is in [docs/architecture.md](docs/architecture.md). A file-by-file walkthrough of this phase is in [docs/learning/phase-01.md](docs/learning/phase-01.md).

## Setup

You need Python 3.11 or newer. From the repository root:

### macOS and Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Windows

```bat
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

`requirements.txt` pins the runtime packages and the test tools, plus the exact dependencies they installed with. Phase 1 does not read a `.env` file. `.env.example` is there so later phases have a safe place for settings. Copy it to `.env` only when you need it, and do not commit `.env`.

## Run

From the repository root, with the virtual environment active:

```bash
uvicorn backend.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

You should see Mochi in the room. A fresh process starts at level 1, 12 coins, hunger 68, happiness 76, energy 72, mood Happy. Those numbers drift down while the server is running, and the four buttons push them around. The generated API reference is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Restarting the process forgets the pet. That is expected until phase 2.

## Test

With the virtual environment active, from the repository root:

```bash
pytest
ruff check .
ruff format --check .
```

The tests do not open a port, do not call the network, and do not need a key. `pytest` covers the rules, the HTTP API, the provider allow-list, and a check that the browser scripts do not build HTML from data.

## Status

Phase 1 of 6. The room is playable. Inventory, the shop, activities, chat, memory, and persistence are not built.

## Licence

Released under the MIT Licence. See [LICENSE](LICENSE). Copyright 2026 Sanindee Serasinghe.
