"""Home for the phase 3 language-model client.

Nothing in this package is imported by the game yet. When it is, the client
may talk only to the Gemini free tier, the Groq free tier, or a local Ollama
server. :func:`backend.config.llm_provider_or_none` is the allow-list.

The client will phrase the mood the rules already chose. It will not change
hunger, happiness, energy, coins, or level. Paid APIs, including OpenAI, are
out of scope.
"""
