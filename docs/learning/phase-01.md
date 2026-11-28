# Phase 1, file by file

Phase 2 has since added SQLite, items, a shop, sleep over time, and a capped catch game. This note is the phase 1 tour. Where feed, play, or sleep disagree with the code you have now, [phase 2](phase-02.md) is the current account.

This note is for reading the first playable version with the code open beside it. It assumes you can follow a function call and an HTTP request. It does not assume you have shipped a web app before.

The pet is Mochi. The rules live in Python. The page only draws them.

## What you can do in the room

Open the site, and you are in one room. Four buttons change the pet:

| Action | Hunger (fullness) | Happiness | Energy | Coins | XP |
| --- | --- | --- | --- | --- | --- |
| Feed, if you have at least 2 coins and Mochi is not already full | +28 | +6 | +2 | −2 | +4 |
| Feed, if you have fewer than 2 coins | +12 | +2 | 0 | 0 | +2 |
| Feed, if hunger is already 100 | 0 | 0 | 0 | 0 | 0 |
| Play | −8 | +18 | −14 | +4 | +8 |
| Pet | 0 | +12 | −2 | +1 | +3 |
| Sleep | −6 | +4 | +36 | 0 | +2 |

Every result is clamped. A bar cannot go below 0 or above 100. Coins cannot go below 0 or above 9999.

While you are away, the bars fall. Per real second: hunger 0.08, happiness 0.06, energy 0.05. From full, hunger takes about 21 minutes to hit empty. A fresh server starts at hunger 68, happiness 76, energy 72, 12 coins, level 1, mood happy. Restarting the server puts Mochi back there. Nothing is saved yet.

A level is 20 XP. Level is `1 + xp // 20`. The HUD shows how far into the current level you are.

Mood is not stored. It is computed from the three bars, top to bottom, first match wins:

1. **Sleepy** if energy is under 25. An exhausted pet looks sleepy even if they are also hungry.
2. **Hungry** if hunger is under 30.
3. **Sad** if happiness is under 35.
4. **Excited** if happiness is at least 80, energy at least 55, and hunger at least 45.
5. **Happy** otherwise.

Clicking the pet, or pressing Pet, both run the pet action. The click shows a line chosen from that mood's list. The button shows the fixed line for the action (`Purr... right there.`). Feed can say one of three things, because the rule tag comes back as `meal`, `snack`, or `full`. Those sentences live in `frontend/pet.js`. The server never sends a sentence.

Inventory, Shop, Activities, and Chat are buttons that open a note. They do not change the pet.

## How the files fit together

```text
frontend/          the room
  index.html       structure
  style.css        the look, including day, evening, and night
  game.js          fetch loop and click handlers
  pet.js           face class, bounce, fixed lines
  ui.js            meters, clock, coming-soon dialog
backend/
  main.py          routes and the JSON view
  models.py        Pydantic request and response
  game_logic.py    pure rules
  state.py         the in-memory pet
  config.py        paths, name, model allow-list
  persistence/     empty. Phase 2, SQLite
  llm/             empty. Phase 3
  memory/          empty. Phase 4
  personality/     empty. Phase 5
tests/             pytest. No server port, no network, no keys
```

`state.py` is not in the original file list. It exists so `game_logic.py` does not keep a global. When SQLite arrives, this is the module to replace. The empty packages are not imported by `main.py`. Opening the app does not load them.

## A click, end to end

You press Play.

```mermaid
sequenceDiagram
  participant UI as game.js
  participant API as main.py
  participant Store as state.py
  participant Rules as game_logic.py
  UI->>API: POST /api/action {"action":"play"}
  API->>API: Pydantic accepts the body
  API->>Store: perform("play")
  Store->>Rules: apply_decay(needs, elapsed seconds)
  Store->>Rules: apply_action(needs, coins, "play")
  Store->>Rules: apply_coins(...)
  Store-->>API: snapshot
  API->>Rules: present_need, derive_mood, level_for_xp
  API-->>UI: JSON
  UI->>UI: paint meters, swap the face, show a fixed line
```

`game.js` does not trust a slow response to overwrite a newer click. Each poll remembers how many actions had been sent when it started, and it throws its body away if you clicked in the meantime. Each action remembers its own number, and an older action's response is ignored if a newer click already happened. The server still applies both, under a lock, in the order they arrived. The next poll shows the truth if a response was dropped.

The mood on screen is the string in the JSON. `pet.js` checks it against `happy`, `sad`, `sleepy`, `hungry`, and `excited` before using it as a CSS class. An unexpected string falls back to happy rather than becoming a class name we did not write.

## Decay, with numbers

Suppose the stored bars are 68, 76, and 72, and 100 seconds pass before the next request.

- Hunger: `68 - 0.08 * 100 = 60`
- Happiness: `76 - 0.06 * 100 = 70`
- Energy: `72 - 0.05 * 100 = 67`

Mood stays happy. Energy is well above 25, hunger is above 30, happiness is above 35, and happiness is not yet 80, so it is not excited.

If the player then presses Play, decay runs first and the action runs second:

- Hunger: `60 - 8 = 52`
- Happiness: `70 + 18 = 88`
- Energy: `67 - 14 = 53`

Mood is still happy. Happiness is high enough for excited, and hunger is high enough, but energy is 53, which is under 55. That last clause is why "excited" is not just "very happy". The pet can be delighted and still too tired to bounce like it.

If the gap is days rather than seconds, each bar lands on 0. Mood is sleepy, because energy is checked first. `tests/test_api.py` locks both of these stories in, with the clock replaced so the test does not wait.

Zero or negative elapsed time does not raise the bars. A backwards clock must not feed the pet.

The floats are rounded to four decimal places inside the rules so binary noise does not drift the HUD. The JSON sends integers. Halves round up (`68.5` becomes `69`), which is not Python's default bankers' rounding. `present_need` does that on purpose so the bar matches what a person expects. `displayed_mood` runs the mood rules on those integers. The raw float can sit just under a threshold while the bar already shows the threshold. The face follows the bar.

## The browser loop

`game.js` is the only file that calls `fetch`.

- On load it asks for `/api/state`, then every 2.5 seconds, and again when you come back to the tab. Coming back matters because decay is based on real time, not on how often the timer fired while the tab was hidden.
- Buttons with `data-action` post `{ "action": "<name>" }`.
- The pet button does not use `data-action`. Its handler shows a mood line immediately, then posts `pet`, so the pat still changes the numbers.
- `server_time` is in the JSON and unused by the renderer. It is there so you can see, in the network panel, which clock the rules used. The window label is local time, from `ui.js`.

`ui.js` writes meters by setting `textContent` and a width percentage. The percentage is clamped to 0–100 in the browser as well. That second clamp is not the rule. It only stops a bad payload from drawing a bar outside its track. The rule lives in `clamp` on the server.

Lines disappear after 4.5 seconds. They are polite announcements (`aria-live` is not set on the bubble; the status line for errors is a live region). The bubble element uses the `hidden` attribute, and the stylesheet repeats `display: none` for `[hidden]`, because an author `display` can otherwise override the browser's hidden style.

## File notes

### `frontend/index.html`

The cabinet: header (name, the four future places, coins), the room, the HUD, a status line, and a `<dialog>` for the coming-soon notes. The pet is a `<button>` so it is on the keyboard. The SVG is original artwork for this project: one cream ear, one lilac ear, and five face groups. CSS shows the group that matches the mood class. Decorative objects are `aria-hidden` so a screen reader does not tour the rug.

There is no inline script. The module at the bottom is `game.js`.

### `frontend/style.css`

Colour, the chunky border, and the room built from plain elements. `.time-day`, `.time-evening`, and `.time-night` on `<body>` change the sky, the sun and moon, the stars, the lamp glow, and a tint over the whole room. The tint is a `::after` with `pointer-events: none` and a z-index above the pet, so the pet darkens at night and you can still click them.

The idle motion is `bob` on `.pet-sprite`. Excited bobs faster, sleepy slower. A click adds `is-bouncing`, which replaces the bob for one `bounce-react`, then the class is removed on `animationend`. The listener ignores other animations (the floating "z") so a sleepy bounce is not cut off by the wrong event. Open eyes blink. `prefers-reduced-motion` turns the motion off.

Below 760 pixels the picture and the lamp hide, and the action buttons wrap to two columns. It is a simple stack, not a second design.

### `frontend/pet.js`

`MOOD_LINES` and `ACTION_LINES` are the whole script of phase 1. `lineForMood` walks a list with a counter, so repeated clicks rotate instead of calling `Math.random`. `lineForNote` maps a rule tag to a sentence. An unknown tag returns `Okay!` and the tag itself is not put in the page.

`applyMood` only toggles classes we named. `playBounce` restarts the CSS animation by removing the class, reading `offsetWidth` (which forces layout), and adding the class again.

### `frontend/ui.js`

`timePhase` is the local-hour rule. `renderHud` is the only place meter numbers touch the DOM. `bindSoon` fills the dialog with `textContent` from a fixed map and calls `showModal`. There is no HTML string.

### `frontend/favicon.svg`

A tiny original mark, same ears as Mochi. Not a downloaded icon.

### `backend/game_logic.py`

Start here if you only read one Python file. No FastAPI, no clock, no globals. `Needs` and `ActionResult` are frozen dataclasses, so a caller cannot mutate them by accident. Tests check that `apply_decay` and `apply_action` leave the input object equal to what you passed in.

`apply_action` takes a plain `str` and raises `ValueError` for anything outside the four names. The route should never pass those through, because Pydantic already rejected them. The raise is the backstop if some other caller gets it wrong.

The constants at the top (`DECAY_PER_SECOND`, the mood thresholds, `MEAL_COST`, `XP_PER_LEVEL`) are the design. Changing a number should make a test fail until you update the test on purpose.

### `backend/models.py`

`ActionRequest` allows one field and forbids extras (`extra="forbid"`). That is why `{"action":"feed","mood":"excited"}` is a 422 and does not change the pet. `PetStateOut` is the response. Field bounds (`ge`, `le`) mean we cannot accidentally serialise hunger 140 if a bug skips the clamp. The failure would be a 500 from the response model, which is noisy and easier to spot than a bar that draws off the track.

`last_note` is documented as a tag, not dialogue. Keep it that way.

### `backend/state.py`

A module-level `_record` plus a `threading.Lock`. Uvicorn can handle overlapping requests even with one worker. The lock makes "decay, then action, then save" atomic.

`snapshot` and `perform` both go through `_advance`. If the new time is not later than `last_tick`, nothing decays and the tick does not move backwards.

`reset_for_tests` is not a route. Tests use it, including to build a broke pet or a full pet, which the happy starting numbers cannot reach in one click.

`PetSnapshot` is frozen. Handing it to the route does not hand out the live record.

### `backend/main.py`

`create_app` builds the FastAPI app. `app = create_app()` is the object Uvicorn imports as `backend.main:app`.

`_public` is where floats become integers and where `displayed_mood` runs. The store does not store a mood, so the face cannot drift away from the bars on screen.

The middleware sets `X-Content-Type-Options`, `Referrer-Policy`, and `X-Frame-Options`, and `Cache-Control: no-store` on `/api/`. A cached `GET /api/state` would freeze the bars and hide decay.

`/` returns `index.html`. `/static` mounts the whole `frontend/` directory, so the scripts and the stylesheet are same-origin. No CORS configuration is required.

### `backend/config.py`

`ROOT_DIR` and `FRONTEND_DIR` are derived from the file location, not from the current working directory. You still start Uvicorn from the repository root so that `backend.main` imports. The pet's name is `DEFAULT_PET_NAME`.

`llm_provider_or_none` is the phase 3 gate. Blank means "no model", which is today. `gemini`, `groq`, and `ollama` pass, in any capitalisation. `openai` raises. Tests cover that. Nothing in the running game calls it yet.

### The empty packages

Each `__init__.py` says which phase it is for and what it must not do. `persistence` must not become a second owner of the meters. `llm` must not change hunger. `memory` is context for speech. `personality` must not replace `derive_mood`. If you are tempted to import one of them from `main.py` "just to try", stop. An import would make phase 1 depend on a phase that does not exist.

### `tests/`

- `test_game_logic.py` calls the pure functions. Decay, both directions of clamping, each action, the meal/snack/full split, and every mood boundary.
- `test_api.py` uses `TestClient`. The clock is monkeypatched to `state._now`, so a test can move 100 seconds or 3 days without sleeping. It also checks the 422s, the headers, the homepage, and that OpenAPI lists the four action names.
- `test_config.py` is the provider allow-list.
- `test_frontend.py` reads the JavaScript and the HTML as text and fails if `innerHTML`, `insertAdjacentHTML`, `document.write`, or `eval(` show up.

No test binds a port. `TestClient` calls the app in-process.

### Project files that are not the game

- `requirements.txt` pins every installed package, not only the six names in the brief. `httpx2` is there because this Starlette version wants it for `TestClient`.
- `pyproject.toml` configures ruff and pytest. It is not a packaging setup. You do not `pip install` the repo itself.
- `.env.example` is a comment. Phase 1 never loads it. `.gitignore` ignores a real `.env`.
- `LICENSE` is the MIT Licence, copyright 2026 Sanindee Serasinghe.
- `SECURITY.md` says what this phase stores (nothing durable), how to report a problem, and that the process is for localhost.
- `.github/workflows/ci.yml` runs ruff, pytest on Python 3.11 and 3.12, and gitleaks.
- `.github/workflows/codeql.yml` analyses Python, JavaScript, and the workflow files.
- `.github/dependabot.yml` asks for weekly update requests for pip and Actions.

The Actions are pinned to commit SHAs, with the version tag in a comment, so a moved tag cannot change what CI runs.

## What is deliberately missing

- No database. Kill the process and the pet is gone.
- No inventory, shop, or minigame. The buttons tell you so.
- No chat and no model. The speech bubble is a list.
- No accounts, and no attempt to be safe on a public port.
- No pixel-font file and no downloaded art. The type is a system monospace. The pet and the favicon were drawn for this repo. That keeps the licence story boring, which is what you want.

## Interview questions

Short answers you could give out loud. The tests are the longer version.

### 1. Why not compute decay in the browser? You already have the numbers.

The browser is the player's machine. A modified page could freeze hunger at 100 and still draw a smile. The server is the part you can test without a browser, and it is the part a later chat feature must not be able to overrule. The page is a view. Polling feels the gap: the bars catch up on the next response because the server uses elapsed seconds, not "one tick per poll".

### 2. Why must the language model not choose the mood?

A model is not deterministic, it needs a network, and a prompt edit would change the game. Two players with the same bars should get the same face. The model, later, can phrase "sleepy". `derive_mood` is what decides that the word applies. If the model is unavailable, the face and the meters still work.

### 3. What does "pure" buy you in `game_logic.py`?

You can call `apply_decay(needs, 100)` and know the result depends only on those arguments. Tests do not start Uvicorn, and they do not clean up a database. The clock and the lock live in `state.py`, which is the piece that will grow a database. Mixing those into the rules would make every test set up the world.

### 4. The player leaves the tab open for an hour, then presses Feed. What happens?

The browser may have been throttled, so it might not have polled for the whole hour. That does not matter. `perform` computes the seconds since `last_tick`, decays, then feeds. An hour is 3600 seconds. Hunger falls by `0.08 * 3600 = 288` points before the clamp, so it hits 0, and the meal then adds 28 if they can pay, or 12 if they cannot. Happiness and energy are also decayed before the meal's small boosts. The face is whatever `derive_mood` says about the bars after that, not whatever was on screen an hour ago.

### 5. Why clamp, and where does the bug show if you forget?

Without a floor, a long absence sends hunger negative. The HUD width becomes nonsense, and the "under 30 means hungry" rule stays true but the number you show is a lie. Without a ceiling, repeated feeding walks off the top of the bar and excited-mood checks become meaningless because everything is "more than 80". Clamping at the rule, not only in CSS, means the stored number and the face agree. `PetStateOut` also refuses integers outside 0–100, so a missed clamp fails the request instead of shipping a wild value.

### 6. Why is the pet in memory, and what breaks because of it?

Phase 1 is the loop: request, rule, drawing. A database would have added a file, a schema, and cleanup in every test before that loop was visible. The break is obvious in play: `--reload` and a restart both forget Mochi. Phase 2 should keep `game_logic.py` and change `state.py`, with the SQL under `backend/persistence/`.

### 7. The client posts `{"action":"feed","mood":"excited"}`. What comes back?

422 Unprocessable Entity. `ActionRequest` allows `action` and forbids other fields. The handler never runs, so the bars do not change. The test `test_bad_actions_are_rejected_without_changing_state` reads the state before and after. Letting the extra field through "because we ignore it" would train the client to send game results. Forbidding it makes the contract obvious in `/docs` and in the error.

### 8. Why `textContent` and not `innerHTML` for the speech bubble?

The lines are ours today. The habit matters for the day they are not, and for the pet's name, which is already data. `innerHTML` parses markup. A name or a line that contained a tag would become DOM. `textContent` inserts the characters. `tests/test_frontend.py` fails the build if a script grows an `innerHTML` assignment. The same idea is why an unknown mood does not get concatenated into `className`.
