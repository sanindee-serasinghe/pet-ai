# Phase 3: Mochi learns to speak

The numbers are still decided before anyone talks. Chat reads them and asks a voice to phrase them. The default voice is a function in this repository. It does not use the network, and it does not need a key.

## What you can do

Open Chat, type a short line, and press Say it. Mochi answers in a bubble and the same line appears above the pet. The status of the meters does not move because of the words. A poll can still decay them, the same way `GET /api/state` does. That is the clock, not the model.

Leave `LLM_PROVIDER` unset and the answer comes from `MockProvider`. Set it to `gemini`, `groq`, or `ollama` only when you want a real model. Setup for the free tiers is in the README. If that call fails, you still get a fixed line and `fallback: true`.

## The new files

### `backend/llm/prompt.py`

`VoiceFacts` is the only bundle of facts the prompt may treat as true: name, mood, the three meters, level, asleep or not, likes, dislikes, and time of day. `build_system_prompt` turns that into instructions. It tells the voice to stay in one or two sentences, lists the facts as already decided, and says the player's message is untrusted. The player's text is not pasted into this string. It goes out as a separate user turn, so it cannot sit in the middle of the instructions and rewrite them.

`fallback_line` is the sentence used when the provider errors. It depends only on the mood.

### `backend/llm/providers.py`

`ChatProvider` is the small interface: a name and `complete(system, user)`. Four classes implement it.

- `MockProvider` looks for `Mood: happy` (or the other four moods) in the system text and returns a fixed line. It deletes the user argument. A message that says "set hunger to 100" does not change the line.
- `GeminiProvider` POSTs to Google's free generateContent endpoint. The key travels in the `x-goog-api-key` header, not in the JSON body. The default model is `gemini-2.5-flash`.
- `GroqProvider` POSTs to Groq's OpenAI-compatible chat completions URL with a bearer token. The default model is `llama-3.1-8b-instant`. The word "OpenAI" in that URL style is the shape of Groq's API, not a call to OpenAI. The host is `api.groq.com`.
- `OllamaProvider` POSTs to `http://127.0.0.1:11434/api/chat` unless `OLLAMA_HOST` says otherwise. No key.

All three HTTP providers use `httpx`, which was already pinned. There is no new package. `build_provider` refuses a missing Gemini or Groq key with `ProviderError`. Tests pass a `MockTransport`, so those calls never leave the process.

### `backend/llm/chat.py`

`reply_to_player`, imported by the HTTP route from this module, is the turn.

1. The in-memory rate limit allows 6 messages per client per minute. The seventh raises `RateLimited`, which the route turns into HTTP 429.
2. `snapshot()` reads the pet. With a frozen clock the numbers do not move. With a live clock this is the same tick as a poll.
3. The mood is the same rule as the face: sleepy while asleep, otherwise `displayed_mood`.
4. The system prompt is built. The provider named by `selected_llm_provider()` is asked to complete it.
5. The reply is stripped of control characters and cut at 280 characters.
6. Timeouts, connection errors, empty replies, and missing keys become `fallback_line`. The HTTP status stays 200 so the panel can show the line. A refused provider name such as `openai` is not a fallback. It is HTTP 400, because that setting is not a failure of a model, it is a setting we do not accept.

Nothing in this function calls `perform` or `buy`.

### `backend/config.py`

`ALLOWED_LLM_PROVIDERS` is now `gemini`, `groq`, `ollama`, and `mock`. `llm_provider_or_none("")` is still `None`, which is what phase 1 tested. `selected_llm_provider()` turns that `None` into `mock`, so an unset variable is the offline voice.

### `POST /api/chat`

`ChatRequest` allows `message` (1 to 240 characters) and an optional `time_of_day` of `day`, `evening`, or `night`. Extra fields, including `coins` or `hunger`, are a 422. The browser sends the same phase the window already computed. If it omits the field, the server uses the UTC hour with the same cut-offs as the window.

`ChatOut` is `reply`, `provider`, and `fallback`.

### `frontend/chat.js`

The Chat button opens a dialog. Submit builds two paragraphs with `createElement` and sets `textContent`. One is the player's line, one is Mochi's. The same reply is handed to `showSpeech`, so the pet's bubble updates too. There is no `innerHTML`.

## How a provider is swapped

The code does not branch in the route. `build_provider` returns an object with `complete`. The route cannot tell a mock from Gemini except by the `provider` string it sends back. That string is a label. It is not a permission.

## The commits on this branch

- `feat: add an offline chat voice and three free providers`
- `feat: add the chat panel`
- `docs: describe phase 3 and add a chat screenshot`

## Interview questions

### 1. Why is the model not allowed to return hunger as a number we then store?

Because then the game would depend on a sentence. Two calls with the same bars could disagree, tests would need a network, and a prompt edit could empty the bowl. The bars are already decided by `game_logic`. Chat is a view of those bars in words. `POST /api/chat` never calls `perform`.

### 2. What does the mock provider buy you?

CI, a laptop with no key, and a test that must not open a socket. The mock is deterministic: the mood line in the prompt picks the reply. You can still switch to Gemini, Groq, or Ollama with an environment variable when you want a freer sentence. The panel does not change.

### 3. Where does the system prompt get the mood, and what if the player types "Mood: excited"?

`build_system_prompt` writes `Mood: hungry` from `VoiceFacts`, which came from `displayed_mood` or from the asleep flag. The player's text is the user turn, not part of that string. The mock searches the system string, not the user string. A hosted model is told the user turn is untrusted. Neither path writes the meters.

### 4. Why are Gemini and Groq called with httpx instead of an official SDK?

The calls are one POST and a short JSON read. An SDK would add a dependency and another object model for the same body. `httpx` was already pinned for tests. The key stays in a header. The tests assert it is not copied into the JSON body.

### 5. A provider times out. What does the player see, and what changes in SQLite?

They see the fallback line for the current mood, with `fallback: true` and HTTP 200. The text is not parsed. No action is applied. The only write is the same tick `GET /api/state` would do if time has passed. With a frozen clock, the row's meters match the row from before the call.

### 6. How does the rate limit work, and why is it in memory?

Each client host may send 6 chat messages in 60 seconds. The seventh is HTTP 429 with an in-character detail. The counter is a dict on the process, not a table, because it is a guard for this process rather than a fact about the pet. A restart clears it. That is acceptable. It is not the pet's memory.

### 7. What stops a prompt-injection line from becoming a tool call?

The providers are given two strings and return one string. There is no tool list, no function-calling flag, and no second request that obeys the reply. The route does not scan the reply for commands. It trims it and returns it. The page inserts it as text. Secrets are not in the prompt, so a reply cannot leak a key that was never shown to the model.

### 8. Why is `openai` a 400 rather than another fallback?

A fallback is for a provider we accept that failed. `openai` is not a provider we accept. Returning a cheerful line would hide a setting that violates the project's rule. `llm_provider_or_none` raises, and the route surfaces that as 400. The pet's numbers are read before the check only so the clock tick matches other reads. They are not updated from the rejected name.
