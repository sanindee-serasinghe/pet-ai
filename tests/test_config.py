"""The language-model allow-list. Phase 1 does not call a model."""

import pytest

from backend.config import llm_provider_or_none


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("gemini", "gemini"),
        ("groq", "groq"),
        ("ollama", "ollama"),
        ("mock", "mock"),
        (" Gemini ", "gemini"),
        ("OLLAMA", "ollama"),
    ],
)
def test_blank_or_allowed_providers(raw, expected):
    assert llm_provider_or_none(raw) == expected


@pytest.mark.parametrize("name", ["openai", "gpt-4o", "claude", "paid", "gemini-paid"])
def test_paid_and_unknown_providers_are_rejected(name):
    with pytest.raises(ValueError, match="Paid providers"):
        llm_provider_or_none(name)


def test_non_strings_are_rejected():
    with pytest.raises(ValueError, match="string"):
        llm_provider_or_none(3)  # type: ignore[arg-type]
