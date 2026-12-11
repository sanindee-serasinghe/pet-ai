"""Language-model clients that only speak.

Import :func:`backend.llm.chat.reply_to_player` and
:func:`backend.llm.prompt.build_system_prompt` from their modules.
This package init stays empty so the pet store can read the prompt
types without loading the chat turn, which reads the store.

Providers are Gemini's free tier, Groq's free tier, a local Ollama
server, or the offline mock. The mock is the default. Paid APIs,
including OpenAI, are refused.
"""
