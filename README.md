# Pet AI

Pet AI is a small, cosy virtual pet that runs in the browser. You look after Mochi in a single room: feed them, play, give them a pat, or send them to sleep. Hunger, happiness, energy, mood, coins, and level are all decided by ordinary Python. Nothing in this phase asks a language model what should happen.

This is phase 2 of 6. The room from phase 1 is still there. Mochi now keeps a cupboard, sleeps over real time, and survives a restart in a SQLite file. The face still follows the mood the server calculated.

![Mochi's room in phase 2](docs/screenshots/phase2.png)

## Features

**Built**

- A single room: bed, window, rug, shelf, plant, lamp, and a picture. The window and the room tint follow your computer's local time (day, evening, night).
- An original pet, drawn in SVG for this project. Mochi idles with a bob and a blink, and has faces for happy, sad, sleepy, hungry, and excited.
- Clicking Mochi, while awake, bounces them and shows a line from a fixed list. Liked and disliked items have their own lines. None of that text comes from a model.
- A game-style status bar: name, level, experience, coins, and meters for hunger, happiness, and energy. Coin and xp changes are the difference between two server responses.
- Inventory and Shop work. Foods have different effects. Strawberry, yarn, and flowers are likes. Fish and the sock are dislikes. The shop spends coins. There is no real-money path.
- Play is a short game of catching treats. The server caps the score and the coin payout.
- Sleep restores energy over time and blocks care until the pet wakes. A full bar wakes them.
- SQLite stores the pet, the catalogue, the cupboard, and an event log. A restart catches decay up from the saved timestamp.
- Activities and Chat still open a "coming soon" note.

**From phase 1, still true**

- `GET /api/state` and `POST /api/action`. The body is checked by Pydantic. Unknown actions and extra fields are rejected.

**Planned**

| Phase | What it adds |
| --- | --- |
| 2 | Done in this branch: items, shop, sleep, a capped catch game, SQLite |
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
- Persistence: SQLite, through the standard-library `sqlite3` module. The file is `data/pet.sqlite3` unless `PET_AI_DB` is set.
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
    Store[SQLite pet, inventory, log]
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

A longer explanation, including why the rules stay out of any future model, is in [docs/architecture.md](docs/architecture.md). The phase 1 tour is [docs/learning/phase-01.md](docs/learning/phase-01.md). The database, the shop, and the reward caps are in [docs/learning/phase-02.md](docs/learning/phase-02.md).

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

`requirements.txt` pins the runtime packages and the test tools, plus the exact dependencies they installed with. The server does not load a `.env` file. Set `PET_AI_DB` in the environment if you want the SQLite file somewhere other than `data/pet.sqlite3`. Do not commit that file, and do not commit `.env`.

## Run

From the repository root, with the virtual environment active:

```bash
uvicorn backend.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

You should see Mochi in the room. A new database starts at level 1, 18 coins, hunger 68, happiness 76, energy 72, mood Happy, with a strawberry, a fish, and a sock. Those bars drift while the server is running. Feed uses an item you own. Play catches treats. Sleep is a nap, not an instant refill. The generated API reference is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Restarting the process keeps the pet. The next request applies the time you were away. Delete `data/pet.sqlite3` if you want the starting room again.

## Test

With the virtual environment active, from the repository root:

```bash
pytest
ruff check .
ruff format --check .
```

The tests do not open a port, do not call the network, and do not need a key. `pytest` covers the rules, the HTTP API, the provider allow-list, and a check that the browser scripts do not build HTML from data.

## Status

Phase 2 of 6. The room, the cupboard, the shop, sleep, and the catch game are playable, and they persist. Activities, chat, memory, and personality are not built.

## Licence

Released under the MIT Licence. See [LICENSE](LICENSE). Copyright 2026 Sanindee Serasinghe.
