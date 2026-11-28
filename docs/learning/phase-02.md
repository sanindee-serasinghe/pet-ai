# Phase 2: the pet survives a restart

Phase 1 drew a room and proved that Python, not the browser, owns the meters. Phase 2 gives that pet a cupboard, a shop, a nap, and a file. There is still no language model. Coins are game coins. Nothing on this page costs real money.

## What changed in play

A fresh database starts Mochi at level 1, 18 coins, hunger 68, happiness 76, energy 72, holding one strawberry, one fish, and one sock.

- **Feed** opens the foods you own. Each food has its own effect. Strawberry and the flower and the yarn ball are likes. Fish and the sock are dislikes. Cake is neither. You cannot feed an item you do not hold.
- **Give** is the same idea for gifts, from Inventory.
- **Shop** spends coins. Prices are in the catalogue. If you cannot afford it, the row does not change.
- **Play** runs a short game of catching falling treats. The page sends how many you caught. The server clamps that number, then pays.
- **Sleep** starts a nap. Energy comes back over real time. Feed, gifts, play, and petting are refused until you press Wake, or until the bar fills and the pet wakes on their own.
- **Pet** is unchanged in spirit: a small happiness boost and one coin, and only while awake.

Likes are part of the pet's profile, seeded when the file is created. They are not rolled. A new game is the same Mochi.

The level curve is no longer a flat 20 xp. Level 1 takes 20. Each later level takes 10 more than the one before it (30, then 40, then 50). A couple of good rounds of catch, plus looking after the pet, will reach level 2. It is meant to be reachable in one sitting.

## The file

The default path is `data/pet.sqlite3`, under the repository root. `PET_AI_DB` overrides it. The process reads that variable from the environment. It does not load a `.env` file for you. `.gitignore` ignores `data/` and `*.sqlite3`.

`sqlite3` from the standard library does the work. The schema is four tables plus a version row:

| Table | What it holds |
| --- | --- |
| `pet` | One row. Meters, coins, xp, whether they are asleep, the last tick, and the like and dislike lists. |
| `item` | The catalogue: name, food or gift, price, and the base effect. Copied in the first time the file is created. |
| `inventory` | How many of each item you hold. |
| `event_log` | One row per thing you actually did, oldest at the bottom, newest at the top. |

`schema_version` stores `1`. `ensure_ready` creates the tables if they are missing and inserts that version. A later phase adds another version and a block of SQL, and only runs the new block. There is no separate migration tool, because there is only one step so far.

### Why SQLite, and why not SQLAlchemy

The pet is one row. The catalogue is six items. A query is a handful of parameters. `sqlite3` is already installed with Python, so phase 2 does not add a dependency or a second way to describe the same tables. SQLAlchemy, or SQLModel, would be worth it if there were several aggregates, a migration history, or more than one pet to keep consistent. None of that is true yet. The cost of the standard library is that the SQL is visible in `sqlite_store.py`. That is also the benefit: you can read the whole store in one file.

The rules stay in `game_logic.py`. The store loads numbers and passes them in. A test of "strawberry, liked" does not need a database. A test of "this file, an hour later" does.

### Catch-up after a restart

There is still no frame loop. `last_tick` is a timestamp in the pet row. On the next request the server computes the seconds since that timestamp and calls `apply_time`.

- Awake, hunger, happiness, and energy decay at the phase 1 rates.
- Asleep, energy rises by 0.8 a second, and the other two bars fall more slowly (0.04 and 0.02).
- If that tick fills energy to 100, the pet wakes at the end of the tick. The next tick decays as usual.
- The new `last_tick` is saved in the same transaction as the new meters.

So killing Uvicorn and starting it again does not reset Mochi, and it does not skip the time you were away. The absence is applied once, on the first request. Tests do this with a temporary file and a frozen clock: save, move the clock 100 seconds, open the file again, and hunger has fallen by 8.

### The event log, aimed at phase 4

Every successful feed, gift, play, pat, sleep, wake, and purchase appends a row. Decay on its own does not, or the log would be a poll history. Each row has:

- when it happened
- a kind (`feed`, `gift`, `play`, `pet`, `sleep`, `wake`, `shop`)
- the item id, if there was one
- a note such as `liked`, `disliked`, `play`, `bought`
- the score, for the catch game
- how coins and xp changed, and the meters afterwards
- a `summary` sentence written by `describe_event`

That sentence is a template, not a model. "Fed Strawberry. Mochi liked it." Phase 4 can select recent rows and hand the summaries to a voice. It should not recompute hunger from them. The pet row remains the only place the meters live.

Likes and dislikes are columns on `pet` (`strawberry,yarn_ball,flower` and `fish,sock`). They are seeded from `backend/catalogue.py`. The feed rule reads the profile, so editing the column changes the next reaction. A test does that, to prove the taste is data on the pet and not a branch buried in the button.

## Rewards the client cannot mint

`POST /api/action` accepts `play` with a `score`. Pydantic rejects a negative score and rejects extra fields, including a coin field. `resolve_play` then clamps the score to 10 before any payout, and clamps the coin result to 6. A score of 5000 pays the same as a score of 10. The page shows the coin and xp change by subtracting the previous state from the new one, so the number you see is the number the server stored.

The shop is the same idea. The price is read from the `item` row. If `coins < price`, the handler returns 409 and writes nothing. There is no product, no receipt, and no path that adds coins except play (capped) and a pat (one coin).

## Sleep

Pressing Sleep sets `asleep` and does not fill the bar on the spot. While the flag is set, feed, gift, play, and pet return 409 and do not consume an item. The face is forced to sleepy, even if energy is already high, so a nap looks like a nap. Wake clears the flag. A long enough nap fills energy and clears the flag on its own.

## How the page is built

Inventory and Shop are dialogs filled with `createElement` and `textContent`. Feed filters the inventory to food. Give is the gift button on a gift row. Play covers the room with buttons that fall; each click increments a local count; when the timer ends, that count is the score. Activities and Chat are still notes. They are the phases that are not this one.

## The commits on this branch

- `feat: save the pet in sqlite and extend the rules`
- `test: cover restart, likes, the shop, sleep, and play caps`
- `feat: open inventory, the shop, and the catch game`
- `docs: describe phase 2 and refresh the screenshot`

The subjects are the map. The rules commit is the large one, because the store and the new actions landed together: a shop that does not persist is not the phase.

## Interview questions

### 1. Why `sqlite3` and not SQLAlchemy?

The schema is one pet, a short catalogue, a cupboard, and a log. The standard library already speaks SQLite. SQLAlchemy would add a dependency and a second description of those tables. It starts to pay for itself when there are many relationships or a long migration history. Phase 2 has one version row and one `CREATE TABLE` block. Handwritten SQL is the smaller thing to read.

### 2. Walk through a restart. The server was off for 100 seconds. What happens to hunger?

The pet row still says hunger 68 and a `last_tick` from before the outage. The first `GET /api/state` subtracts the timestamps, gets 100 seconds, and calls `apply_time` while awake. Hunger falls by `0.08 * 100 = 8`, to 60. The new tick is saved in the same transaction. Nothing in the browser computes that gap. If the pet was asleep, the same gap would raise energy instead of lowering it.

### 3. Why is the event log not just "append the pet row every poll"?

Polls are how the bars catch up. They are not memories. Phase 4 wants "you fed me fish and I hated it", which is a kind, an item, a note, and a sentence. Meter noise every 2.5 seconds would bury that. The log stores interactions. The pet row stores the truth of the meters.

### 4. The client sends `{ "action": "play", "score": 5000, "coins": 999 }`. What is stored?

422. `coins` is an extra field, and `ActionRequest` forbids extras, so the handler never runs. If the body is only `{ "action": "play", "score": 5000 }`, the score is clamped to 10 and the coin payout is clamped to 6. The client renders the difference between the old state and the new state. It never adds the score to the coin total itself.

### 5. Where do likes live, and what would break if they were only an `if item == "fish"` in the view?

They are seeded onto the pet row from `catalogue.py`, and the store reads that row when it calls `apply_item`. The bonus numbers are still a function, so the rule is testable without a file. The profile is data, so a test can mark strawberry as a dislike and the next feed comes back `disliked` without a code change. An `if` in the JavaScript would let a modified page pretend the pet loved the fish, and the server would still be the one writing happiness. The taste has to be on the server, next to the pet, or the face and the number can disagree.

### 6. What is different about a tick while the pet is asleep?

`apply_time` takes `asleep`. Awake, all three bars decay. Asleep, energy increases by 0.8 a second and hunger and happiness fall at a slower rate. The whole gap uses one mode. If energy hits 100, the flag is cleared at the end of that tick and a wake row is written. Feed and play are rejected with 409 until then, and the item stays in the inventory.

### 7. Why does the level curve get wider, and what are the numbers?

A flat 20 xp forever makes level 10 feel like level 2. Here level 1 takes 20, level 2 takes 30, level 3 takes 40, and so on. `level_progress` walks those widths. At 0 xp you are level 1, 0/20. At 20 xp you are level 2, 0/30. At 24 xp you are level 2, 4/30. The widths are small on purpose. This is a portfolio pet, not a season pass. There is no paid shortcut.

### 8. The shop says you bought a cake, but the coin total on screen was computed in the browser. Where is the bug?

The coin total must be the `coins` field from the response. The page may subtract the previous `coins` from the new `coins` to draw "+4" or "−8", but it must not decide the new total. The price was read from the `item` table and applied with `apply_coins`, which also refuses to go below zero. If the browser subtracted the price itself and ignored a 409, the HUD would lie until the next poll. The status line is a view of that subtraction. The row in SQLite is the balance.
