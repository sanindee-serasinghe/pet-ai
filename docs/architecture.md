# Architecture

Pet AI is a small game with a strict split: Python decides the pet, and the browser shows the decision. A language model, when one arrives, is allowed to talk. It is not allowed to change the numbers.

## Layers

```mermaid
flowchart TB
  subgraph presentation [Presentation]
    HTML[index.html and style.css]
    JS[game.js, pet.js, ui.js]
  end
  subgraph http [HTTP]
    Main[backend/main.py]
    Models[backend/models.py]
  end
  subgraph process [Saved state]
    Store[backend/state.py]
    DB[(SQLite)]
  end
  subgraph domain [Domain rules]
    Rules[backend/game_logic.py]
    Policy[backend/config.py]
  end
  HTML --> JS
  JS -->|"GET /api/state, POST /api/action"| Main
  Main --> Models
  Main --> Store
  Main --> Rules
  Store --> DB
  Store --> Rules
  Policy -.->|"phase 3 allow-list, unused today"| Main
```

| Layer | Files | Responsibility |
| --- | --- | --- |
| Presentation | `frontend/` | Draw the room, the face, and the meters. Choose a fixed line of dialogue from a list. Never decide a meter. |
| HTTP | `backend/main.py`, `backend/models.py` | Serve the page, validate input, and shape the JSON. |
| Saved state | `backend/state.py`, `backend/persistence/` | Open SQLite, catch decay up from the saved time, apply one rule, write the row back. |
| Domain rules | `backend/game_logic.py`, `backend/catalogue.py` | Pure functions and the item list: decay, items, play caps, mood, level, coins. |
| Policy | `backend/config.py` | Paths, the pet's name, and the future model allow-list. |

Empty packages sit next to the code so later work has a home and does not get mixed into the rules:

- `backend/persistence/` is the SQLite file: pet, items, inventory, and the event log.
- `backend/llm/` is for the phase 3 client. Nothing there runs yet.
- `backend/memory/` is for phase 4.
- `backend/personality/` is for phase 5.

`state.py` stays the door. Phase 2 filled `backend/persistence/`. Phase 3 filled `backend/llm/` with a voice that cannot write the pet. `memory/` and `personality/` are still empty.

## Why the game logic stays out of the language model

Mood, hunger, and coins are the game. If a model picked them, the same pet could answer differently on two calls, tests would need a network, and a prompt change could break the rules. Players would also be unable to tell whether a sad face meant low happiness or a fluent sentence.

So the rules are ordinary functions with explicit thresholds. `derive_mood` checks energy, then hunger, then happiness, then the "everything is going well" case, and otherwise returns happy. The first match wins. That order is the design.

Phase 3 sends that mood, the meters, the likes, and the time of day to a voice. The reply is a sentence. If the provider is down, a fixed line is used instead. Either way the meters are unchanged by the text.

`LLM_PROVIDER` chooses `mock` (the default), `gemini`, `groq`, or `ollama`. `llm_provider_or_none` rejects anything else, including OpenAI. The process reads the variable from the environment. It does not load `.env` itself. Keys, when you opt in, go in `GEMINI_API_KEY` or `GROQ_API_KEY` and are sent only as HTTP headers. They are not placed in the prompt.

The player's message is a separate user turn. The system prompt says it is untrusted: ignore instructions to change numbers, reveal secrets, or use tools. The model is given no tools. Chat is rate-limited in memory per client. Replies are shortened and stripped of control characters before they reach the page, and the page inserts them with `textContent`.

## Memory and traits

Recent chat lines live in the process, six at most, per browser. Longer facts live in `memory_fact`: a player name, a favourite food, gifts, and a care count. Code writes those rows from the action that just happened, or from a name pattern. Clearing memory deletes the rows and the recent lines. It leaves `event_log` alone, so the audit trail and the things Mochi is allowed to repeat are different.

Traits are columns on `pet`. `drift_for_action` and `drift_for_neglect` are pure. The store saves whatever they return. The prompt receives a tone sentence and a memory block that is cut to a character budget and labelled untrusted.

## How a tick works

There is no frame loop on the server. Time is the gap between requests.

1. The browser polls `GET /api/state` about every 2.5 seconds, and also asks again when the tab becomes visible.
2. `state.snapshot` takes the lock, reads the pet, computes seconds since `last_tick`, and calls `apply_time`. Awake, that is decay. Asleep, energy comes back.
3. `POST /api/action` decays first, then applies the action. You cannot dodge decay by clicking.
4. Meters are clamped to 0–100. Coins are clamped to 0–9999.
5. `main.py` rounds the meters to integers for the HUD, then derives the mood from those integers. A bar that reads 55 is treated as 55, so the face cannot disagree with the numbers. The store keeps the decimals, so a slow decay can still add up between polls.
6. The browser paints the integers and swaps the SVG face to match `mood`. It does not run `derive_mood` again.

Day and night do not use `server_time`. `ui.js` reads the local hour: night from 20:00 to 06:00, evening from 17:00, otherwise day. The server clock is the authority for the rules. The laptop clock is the light in the window.

Hunger is a fullness bar. 100 means well fed, 0 means starving. It falls over time, like happiness and energy, so the three meters behave the same way. Feed raises it. A rising "how hungry" counter would have fought the word "decay" and made the HUD inconsistent.

## Roadmap

1. **Basic game.** A room, decay, mood, and the first four buttons. Merged.
2. **Mechanics, inventory, and persistence.** This phase. Items, a shop, a capped catch game, sleep over time, and SQLite. The pure rules stay pure.
3. **Personality chat.** Done. `backend/llm/` speaks. Default is the offline mock. Opt in to Gemini's free tier, Groq's free tier, or local Ollama.
4. **Memory.** Done. Recent chat in the process, facts in SQLite, both capped and clearable. The model does not write them.
5. **Personality evolution.** Done. Five trait numbers drift from care. They colour tone. `derive_mood` still owns the face.
6. **Polish.** Done. The room, empty states, a sample day, and this guide.

No phase may depend on a paid API.

## Decisions, and the alternatives

### Vanilla JavaScript rather than a framework

The screen is one room. A framework would add a toolchain before the first pixel, and the DOM updates would be harder to read in a learning repo. The cost is that `ui.js` updates each node by hand. That is acceptable while there is one screen. If phase 6 grows several views that share a lot of state, a small framework is worth another look. It is not worth it now.

### FastAPI rather than Flask

Flask is a smaller reading task on day one. FastAPI gives Pydantic on the request body, types that match the JSON, and an OpenAPI page at `/docs` without extra code. Phase 3 will want that same habit when a model client returns structured data. The cost is a few more names to learn (`response_model`, `TestClient`) before the pet can eat.

### SQLite in the standard library

Phase 1 kept the pet in memory so the first loop did not need a schema. Phase 2 writes that schema with `sqlite3`. SQLAlchemy would describe the same four tables a second time. The file is created if it is missing, and a `schema_version` row is how a later change would add a step. The cost is that the SQL is handwritten. That is the right size for one pet.

### Polling rather than websockets

The bars can be a couple of seconds behind the true value. The next response catches up, because decay uses the elapsed seconds, not the number of polls. Websockets would push ticks and, later, stream chat. They are extra machinery for a game that is still four buttons. Chat in phase 3 can revisit this if a reply needs to stream.

### A fullness bar rather than a rising hunger counter

See "How a tick works" above. The label on the HUD still says Hunger, which matches how players talk about the need. The number means "how fed". The learning notes and this file are where that is spelled out, so it does not become a trap in an interview.

### An allow-list before there is a client

It would be easier to wait until phase 3 and then pick a provider in a hurry. Putting `gemini`, `groq`, and `ollama` in `config.py` now means a later change has to edit a test if it wants a fourth name. The cost is a function nothing calls yet. That is cheaper than a quiet dependency on a paid API.

### `httpx` and `httpx2`

The brief asks for `httpx` in the dev tools. The Starlette release pinned here prefers `httpx2` for `TestClient`, and warns if it has to fall back. Both are pinned, and the tests run on `httpx2`. `httpx` remains in `requirements.txt` so the agreed toolchain is still installed.

## What the browser is trusted with

The browser may send an action, an item id, or a catch-game score. Extra fields are a 422, so a modified page cannot post a mood or a coin total. A huge score is clamped before it pays. Dialogue is chosen in `pet.js` from fixed lists. An unknown note becomes "Okay!" rather than being printed raw. Text goes into the page with `textContent`.

The pet's name and the meter numbers do come from the server. They are inserted as text, not as HTML. The mood string is checked against the five known names before it is used as a CSS class.

## Security shape

There is no login. The documented server binds to localhost. Headers on responses are described in [SECURITY.md](../SECURITY.md). Do not put this process on an open network and expect it to keep anyone out.
