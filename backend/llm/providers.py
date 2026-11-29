"""Three free providers, and a mock that never leaves the process.

Calls use httpx. Tests pass their own client, so the suite does not open a
socket. Keys are read by the caller from the environment and sent only as
headers. They are not written into the prompt or into error text.
"""

from __future__ import annotations

from typing import Protocol

import httpx

from backend.llm.prompt import MOODS

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
TIMEOUT_SECONDS = 8.0

_MOCK_LINES = {
    "happy": "Hehe, I'm glad you're here.",
    "sad": "Stay a little? The room feels quiet.",
    "sleepy": "Mmm. Five more minutes.",
    "hungry": "My tummy is rumbling a bit.",
    "excited": "Again! This is the best.",
}


class ProviderError(Exception):
    """The provider did not return a usable line. The message stays generic."""


class ChatProvider(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str:
        """Return one reply. Raise ProviderError or an httpx error on failure."""


class MockProvider:
    """Deterministic voice. It reads the mood line and ignores the player's orders."""

    name = "mock"

    def complete(self, system: str, user: str) -> str:
        del user
        mood = "happy"
        for candidate in MOODS:
            if f"Mood: {candidate}" in system:
                mood = candidate
                break
        return _MOCK_LINES[mood]


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client

    def complete(self, system: str, user: str) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": 120, "temperature": 0.7},
        }
        headers = {"x-goog-api-key": self._api_key}
        body = _post_json(self._client, url, payload, headers)
        try:
            return str(body["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("The provider returned an unexpected reply.") from exc


class GroqProvider:
    name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client

    def complete(self, system: str, user: str) -> str:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": 120,
            "temperature": 0.7,
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        body = _post_json(
            self._client,
            "https://api.groq.com/openai/v1/chat/completions",
            payload,
            headers,
        )
        try:
            return str(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("The provider returned an unexpected reply.") from exc


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        host: str,
        model: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._host = host.rstrip("/")
        self._model = model
        self._client = client

    def complete(self, system: str, user: str) -> str:
        payload = {
            "model": self._model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        body = _post_json(self._client, f"{self._host}/api/chat", payload, {})
        try:
            return str(body["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise ProviderError("The provider returned an unexpected reply.") from exc


def build_provider(
    name: str,
    env: dict[str, str],
    client: httpx.Client | None = None,
) -> ChatProvider:
    """Build the provider named by the setting. Missing keys are an error."""
    if name == "mock":
        return MockProvider()
    if name == "gemini":
        key = env.get("GEMINI_API_KEY", "").strip()
        if not key:
            raise ProviderError("Gemini needs a key in the environment.")
        model = env.get("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
        return GeminiProvider(key, model, client)
    if name == "groq":
        key = env.get("GROQ_API_KEY", "").strip()
        if not key:
            raise ProviderError("Groq needs a key in the environment.")
        model = env.get("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL
        return GroqProvider(key, model, client)
    if name == "ollama":
        host = env.get("OLLAMA_HOST", "").strip() or DEFAULT_OLLAMA_HOST
        model = env.get("OLLAMA_MODEL", "").strip() or DEFAULT_OLLAMA_MODEL
        return OllamaProvider(host, model, client)
    raise ProviderError("That provider is not supported.")


def _post_json(
    client: httpx.Client | None,
    url: str,
    payload: dict,
    headers: dict[str, str],
) -> dict:
    def _send(http: httpx.Client) -> dict:
        try:
            response = http.post(url, json=payload, headers=headers)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderError("The provider could not be reached.") from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderError("The provider returned an unexpected reply.") from exc
        if not isinstance(body, dict):
            raise ProviderError("The provider returned an unexpected reply.")
        return body

    if client is not None:
        return _send(client)
    with httpx.Client(timeout=TIMEOUT_SECONDS) as http:
        return _send(http)
