# Pet AI

Pet AI is a small, cosy virtual pet that runs in the browser. You look after Mochi in a single room: feed them, play, give them a pat, or send them to sleep. Hunger, happiness, energy, mood, coins, level, memory, and traits are all decided by ordinary Python. A language model, when one is used at all, only phrases the state the rules already chose.

This is the finished game, phase 6 of 6. Mochi has a room, a cupboard, a save file, a voice, a memory, and a personality that drifts with care. The default voice is an offline mock, so the game runs with no key and no network.

![What Mochi remembers, and the trait numbers](docs/screenshots/phase4.png)

![A mock reply, then Forget](docs/screenshots/phase5.png)

![The room after Sample day](docs/screenshots/phase6.png)

Earlier pictures: [phase 1](docs/screenshots/phase1.png), [phase 2](docs/screenshots/phase2.png), [phase 3](docs/screenshots/phase3.png).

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
- Chat opens a speech-bubble panel. `POST /api/chat` asks the selected voice to phrase the current state. The reply cannot change meters, coins, xp, inventory, memory, or traits.
- Memory: the last few chat lines stay in the process, and longer facts (a name you gave, a favourite food, gifts, a care count) are stored in SQLite by deterministic rules. You can read them and clear them. The event log is kept when you clear memory.
- Personality: playful, shy, curious, affectionate, and grumpy drift a little with care and with long absences. They colour the prompt and the idle bob. They do not choose the mood.
- Sample day loads a known room for a first look. Activities is still only a note.

**From phase 1, still true**

- `GET /api/state` and `POST /api/action`. The body is checked by Pydantic. Unknown actions and extra fields are rejected.

**Planned**

| Phase | What it adds |
| --- | --- |
| 2 | Done in this branch: items, shop, sleep, a capped catch game, SQLite |
| 3 | Done in this branch: personality chat. Mock by default. Gemini free tier, Groq free tier, or local Ollama when you opt in |
| 4 | Done: short-term chat memory and long-term facts in SQLite, with a clear button |
| 5 | Done: traits that drift from care and shape tone, not meters |
| 6 | Done: polish, a sample day, and this finished guide |

There is a hard rule for every phase: no paid services. OpenAI is not a provider this project will use.

## Tech stack

- Browser: HTML, CSS, and JavaScript. No framework and no build step.
- Server: Python 3.11 or newer, [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), and [Uvicorn](https://www.uvicorn.org/).
- Tests: pytest and FastAPI's `TestClient` (this Starlette release uses `httpx2`; `httpx` is pinned as well).
- Lint: ruff.
- Persistence: SQLite, through the standard-library `sqlite3` module. The file is `data/pet.sqlite3` unless `PET_AI_DB` is set.
- Language model: optional. `httpx` calls Gemini's free tier, Groq's free tier, or a local Ollama server. The default provider is `mock`, which is deterministic and offline. OpenAI is refused.

## Architecture

The browser draws what the API returns. It does not recompute the mood.

```mermaid
flowchart TB
  subgraph browser [Browser]
    Room[Room, pet, and HUD]
  end
  subgraph api [FastAPI]
    Routes["state, actions, memory, and chat"]
    Store[SQLite pet, facts, traits, log]
  end
  subgraph rules [Pure Python]
    Logic["needs, trait drift, memory extract"]
  end
  Room -->|"poll and actions"| Routes
  Routes --> Store
  Store --> Logic
  Routes --> Logic
  Routes -.->|speaks only| Voice[mock, Gemini, Groq, or Ollama]
```

Decay uses the server clock. The day, evening, and night tint uses the clock on your computer. Those are different on purpose: one is a game rule, the other is the light in the room.

A longer explanation, including why the rules stay out of any future model, is in [docs/architecture.md](docs/architecture.md). The phase 1 tour is [docs/learning/phase-01.md](docs/learning/phase-01.md). The database, the shop, and the reward caps are in [docs/learning/phase-02.md](docs/learning/phase-02.md). Chat is in [docs/learning/phase-03.md](docs/learning/phase-03.md). Memory, traits, and polish are in [docs/learning/phases-04-06.md](docs/learning/phases-04-06.md).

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

## Chat providers

Chat works out of the box. Leave `LLM_PROVIDER` unset, or set it to `mock`. No key is required.

The server does not read `.env` for you. Export the variables in the same shell that starts Uvicorn.

### Gemini free tier

1. Open [Google AI Studio](https://aistudio.google.com/apikey) and sign in with a Google account.
2. Create an API key. The free tier is enough. Do not add a billing account for this project.
3. In the shell:

```bash
export LLM_PROVIDER=gemini
export GEMINI_API_KEY=your-key-here
export GEMINI_MODEL=gemini-2.5-flash
uvicorn backend.main:app --reload
```

`GEMINI_MODEL` is optional. The default is `gemini-2.5-flash`.

### Groq free tier

1. Open [Groq console keys](https://console.groq.com/keys) and create a free account.
2. Create an API key.
3. In the shell:

```bash
export LLM_PROVIDER=groq
export GROQ_API_KEY=your-key-here
export GROQ_MODEL=llama-3.1-8b-instant
uvicorn backend.main:app --reload
```

`GROQ_MODEL` is optional. The default is `llama-3.1-8b-instant`.

### Ollama, on your machine

1. Install Ollama from [ollama.com/download](https://ollama.com/download).
2. Pull a small model and leave Ollama running:

```bash
ollama pull llama3.2
```

3. Point the game at it. There is no key.

```bash
export LLM_PROVIDER=ollama
export OLLAMA_HOST=http://127.0.0.1:11434
export OLLAMA_MODEL=llama3.2
uvicorn backend.main:app --reload
```

If the chosen provider times out or has no key, Mochi answers with a fixed line instead of a stack trace. The meters do not move because of that failure.

## How memory and personality work

Short-term memory is the last few lines of this visit, kept in the process and capped. Long-term memory is a small SQLite table of facts written by code: a name from "my name is …" or "call me …", the last liked food, gifts, and a care count. The model never inserts a row. Those facts, plus the recent lines, are copied into the prompt under a character budget and labelled as untrusted data. Clear memory deletes the facts and the recent lines. It does not delete the event log.

Traits are five numbers from 0 to 100. Play, pets, meals, gifts, sleep, and a long absence move them by fixed amounts, then they are clamped and saved. The highest one becomes the tone sentence in the prompt and a CSS class on the pet. Mood is still derived from the meters.

## Security notes for the voice

The player's message is a separate user turn. The system prompt tells the model that message, and anything remembered from it, is untrusted. The model has no tools and is not shown secrets. Replies are trimmed and placed in the page with `textContent`. Provider keys stay in environment variables and in HTTP headers, not in the prompt and not in git. A disallowed provider name is rejected. A failed call becomes a fixed line. Chat does not call the action or shop routes.

## Future work

Walks and other activities, richer memory than the four fact kinds, and a slower personality that a later project could study. This repository stops at a complete small game.

## Status

Complete, 6 of 6. The default path needs no key. Activities beyond the catch game are the main thing left on purpose.

## Licence

Released under the MIT Licence. See [LICENSE](LICENSE). Copyright 2026 Sanindee Serasinghe.
