"""Language-model clients that only speak.

The game imports :func:`reply_to_player`. Providers are Gemini's free tier,
Groq's free tier, a local Ollama server, or the offline mock. The mock is
the default. Paid APIs, including OpenAI, are refused. Nothing here writes
hunger, coins, xp, or the cupboard.
"""

from backend.llm.chat import ChatTurn, RateLimited, reply_to_player, reset_rate_limit
from backend.llm.prompt import VoiceFacts, build_system_prompt, fallback_line
from backend.llm.providers import build_provider

__all__ = [
    "ChatTurn",
    "RateLimited",
    "VoiceFacts",
    "build_provider",
    "build_system_prompt",
    "fallback_line",
    "reply_to_player",
    "reset_rate_limit",
]
