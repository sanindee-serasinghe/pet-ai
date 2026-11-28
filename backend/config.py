"""Process settings.

Numbers that change the game live in :mod:`backend.game_logic`. This module
is for the running process: where the files are, what the pet is called, and
the language-model policy for later phases.

The process reads ``PET_AI_DB`` from the environment when it opens the
database. It does not load a ``.env`` file by itself. It does not call a model.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"
DEFAULT_DATABASE = ROOT_DIR / "data" / "pet.sqlite3"

DEFAULT_PET_NAME = "Mochi"


def database_path() -> Path:
    """Where the SQLite file lives.

    Set ``PET_AI_DB`` to point somewhere else. Tests do that with a temporary
    file. An empty value uses ``data/pet.sqlite3`` under the repository.
    """
    raw = os.environ.get("PET_AI_DB", "").strip()
    if raw:
        return Path(raw).expanduser()
    return DEFAULT_DATABASE


# Phase 3 may talk to one of these. Paid APIs, including OpenAI, are refused.
ALLOWED_LLM_PROVIDERS = frozenset({"gemini", "groq", "ollama"})


def llm_provider_or_none(value: str | None) -> str | None:
    """Validate a future provider setting.

    ``None`` or a blank string means "no model", which is the phase 1
    behaviour. Any other value must be Gemini's free tier, Groq's free tier,
    or a local Ollama server.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("LLM provider must be a string.")
    normalised = value.strip().lower()
    if normalised == "":
        return None
    if normalised not in ALLOWED_LLM_PROVIDERS:
        allowed = ", ".join(sorted(ALLOWED_LLM_PROVIDERS))
        raise ValueError(
            f"LLM provider must be one of: {allowed}. Paid providers are not supported."
        )
    return normalised
