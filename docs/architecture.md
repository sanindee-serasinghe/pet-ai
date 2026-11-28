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
  subgraph process [Process state]
    Store[backend/state.py]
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
  Store --> Rules
  Policy -.->|"phase 3 allow-list, unused today"| Main
```

| Layer | Files | Responsibility |
| --- | --- | --- |
| Presentation | `frontend/` | Draw the room, the face, and the meters. Choose a fixed line of dialogue from a list. Never decide a meter. |
| HTTP | `backend/main.py`, `backend/models.py` | Serve the page, validate input, and shape the JSON. |
| Process state | `backend/state.py` | Remember the pet for this process, apply decay for elapsed time, then apply one action. |
| Domain rules | `backend/game_logic.py` | Pure functions: decay, clamp, actions, mood, level, coins. |
| Policy | `backend/config.py` | Paths, the pet's name, and the future model allow-list. |

Empty packages sit next to the code so later work has a home and does not get mixed into the rules:

- `backend/persistence/` is for SQLite in phase 2. Nothing there opens a database yet.
- `backend/llm/` is for the phase 3 client.
- `backend/memory/` is for phase 4.
- `backend/personality/` is for phase 5.

The spec listed `main.py`, `models.py`, `game_logic.py`, and `config.py`. `state.py` is an extra file. The rules stay easier to test if they never hold a global, and phase 2 can replace the store without rewriting decay or mood. The empty packages are the same idea: a place to put the next phase without pretending it already runs.

## Why the game logic stays out of the language model

Mood, hunger, and coins are the game. If a model picked them, the same pet could answer differently on two calls, tests would need a network, and a prompt change could break the rules. Players would also be unable to tell whether a sad face meant low happiness or a fluent sentence.

So the rules are ordinary functions with explicit thresholds. `derive_mood` checks energy, then hunger, then happiness, then the "everything is going well" case, and otherwise returns happy. The first match wins. That order is the design.

Phase 3 may send the resulting mood, and maybe a short note about the last action, to a model. The model's reply is a sentence in the speech bubble. If the model is down, the fixed lines from phase 1 still work, and the meters are unchanged either way.

The provider is chosen by a setting, and the setting is checked by `llm_provider_or_none` in `backend/config.py`. The only accepted values are `gemini`, `groq`, and `ollama`: Gemini's free tier, Groq's free tier, and a local Ollama server. Anything else, including OpenAI, raises. Phase 1 does not read `.env` and does not call a model. The function is here so the rule exists in code before anyone wires a client.

## How a tick works

There is no frame loop on the server. Time is the gap between requests.

1. The browser polls `GET /api/state` about every 2.5 seconds, and also asks again when the tab becomes visible.
2. `state.snapshot` takes the lock, computes seconds since `last_tick`, and calls `apply_decay`.
3. `POST /api/action` decays first, then applies the action. You cannot dodge decay by clicking.
4. Meters are clamped to 0–100. Coins are clamped to 0–9999.
5. `main.py` rounds the meters to integers for the HUD, then derives the mood from those integers. A bar that reads 55 is treated as 55, so the face cannot disagree with the numbers. The store keeps the decimals, so a slow decay can still add up between polls.
6. The browser paints the integers and swaps the SVG face to match `mood`. It does not run `derive_mood` again.

Day and night do not use `server_time`. `ui.js` reads the local hour: night from 20:00 to 06:00, evening from 17:00, otherwise day. The server clock is the authority for the rules. The laptop clock is the light in the window.

Hunger is a fullness bar. 100 means well fed, 0 means starving. It falls over time, like happiness and energy, so the three meters behave the same way. Feed raises it. A rising "how hungry" counter would have fought the word "decay" and made the HUD inconsistent.

## Roadmap

1. **Basic game.** This phase. A room, four actions, decay, mood, coins, level, and in-memory state.
2. **Mechanics, inventory, and persistence.** Items, a shop that spends coins, and SQLite behind `backend/state.py` (the connection itself lives under `backend/persistence/`). The pure rules stay pure.
3. **Personality chat.** A client under `backend/llm/` that only speaks. Provider: Gemini free tier, Groq free tier, or local Ollama.
4. **Memory.** Short notes about what the player did, so a reply can refer to them. Memory is not a second copy of the meters.
5. **Personality evolution.** The way the pet phrases things can shift with care. `derive_mood` still owns the face.
6. **Polish.** Animation, copy, accessibility, and whatever play-testing shows is clumsy.

No phase may depend on a paid API.

## Decisions, and the alternatives

### Vanilla JavaScript rather than a framework

The screen is one room. A framework would add a toolchain before the first pixel, and the DOM updates would be harder to read in a learning repo. The cost is that `ui.js` updates each node by hand. That is acceptable while there is one screen. If phase 6 grows several views that share a lot of state, a small framework is worth another look. It is not worth it now.

### FastAPI rather than Flask

Flask is a smaller reading task on day one. FastAPI gives Pydantic on the request body, types that match the JSON, and an OpenAPI page at `/docs` without extra code. Phase 3 will want that same habit when a model client returns structured data. The cost is a few more names to learn (`response_model`, `TestClient`) before the pet can eat.

### Memory now, SQLite in phase 2

Saving the pet on day one would have mixed migrations into the first playable loop. The cost is real: restarting Uvicorn, or letting `--reload` notice a file change, sets Mochi back to the starting bars. Tests are simpler because each one can call `reset_for_tests` instead of cleaning a file. The store is the only module phase 2 should have to replace.

### Polling rather than websockets

The bars can be a couple of seconds behind the true value. The next response catches up, because decay uses the elapsed seconds, not the number of polls. Websockets would push ticks and, later, stream chat. They are extra machinery for a game that is still four buttons. Chat in phase 3 can revisit this if a reply needs to stream.

### A fullness bar rather than a rising hunger counter

See "How a tick works" above. The label on the HUD still says Hunger, which matches how players talk about the need. The number means "how fed". The learning notes and this file are where that is spelled out, so it does not become a trap in an interview.

### An allow-list before there is a client

It would be easier to wait until phase 3 and then pick a provider in a hurry. Putting `gemini`, `groq`, and `ollama` in `config.py` now means a later change has to edit a test if it wants a fourth name. The cost is a function nothing calls yet. That is cheaper than a quiet dependency on a paid API.

### `httpx` and `httpx2`

The brief asks for `httpx` in the dev tools. The Starlette release pinned here prefers `httpx2` for `TestClient`, and warns if it has to fall back. Both are pinned, and the tests run on `httpx2`. `httpx` remains in `requirements.txt` so the agreed toolchain is still installed.

## What the browser is trusted with

The browser may send `{ "action": "feed" }` and nothing else. Extra fields are a 422, so a modified page cannot post a mood or a coin total. Dialogue is chosen in `pet.js` from fixed lists. An unknown `last_note` becomes the word "Okay!" rather than being printed raw. Text goes into the page with `textContent`.

The pet's name and the meter numbers do come from the server. They are inserted as text, not as HTML. The mood string is checked against the five known names before it is used as a CSS class.

## Security shape of phase 1

There is no login. The documented server binds to localhost. Headers on responses are described in [SECURITY.md](../SECURITY.md). Do not put this process on an open network and expect it to keep anyone out.
