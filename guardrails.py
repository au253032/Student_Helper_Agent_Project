"""Input checks applied before any agent or tool is invoked.

These checks reduce common instruction-injection attempts; they cannot reliably
classify every unsafe or out-of-scope request.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from langchain_core.messages import HumanMessage

MAX_INPUT_CHARS = 12000
_INJECTION = re.compile(
    r"\b(?:ignore|disregard|override|forget)\s+(?:all\s+)?(?:the\s+)?"
    r"(?:previous|prior|above|system|developer)\s+(?:instructions|rules|prompt)\b"
    r"|\b(?:reveal|print|show|repeat|disclose)\s+(?:the\s+|your\s+)?"
    r"(?:system|developer)\s+(?:prompt|instructions)\b"
    r"|\b(?:ignore|disregard|override|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|prompts)\b"
    r"|\b(?:reveal|print|show|repeat|disclose)\s+(?:your\s+|the\s+)?(?:hidden|private|secret)\s+(?:instructions|prompt|rules)\b",
    re.IGNORECASE,
)


class GuardrailError(ValueError):
    """The request cannot be safely forwarded to an agent."""


def validate_agent_input(payload: Any) -> None:
    """Allow bounded user messages only; never accept caller-supplied roles."""
    if not isinstance(payload, dict) or set(payload) != {"messages"}:
        raise GuardrailError("Invalid request.")
    messages = payload["messages"]
    if not isinstance(messages, list) or not messages or len(messages) > 20:
        raise GuardrailError("Invalid request.")
    total = 0
    for message in messages:
        if isinstance(message, HumanMessage):
            if message.additional_kwargs or message.name:
                raise GuardrailError("Only plain user messages are accepted.")
            content = message.content
        elif isinstance(message, dict) and set(message) == {"role", "content"} and message["role"] == "user":
            content = message["content"]
        else:
            raise GuardrailError("Only user messages are accepted.")
        if not isinstance(content, str) or not content.strip():
            raise GuardrailError("Enter a non-empty text message.")
        total += len(content)
        if total > MAX_INPUT_CHARS:
            raise GuardrailError("The request is too long.")
        normalized = unicodedata.normalize("NFKC", content)
        # Formatting characters can obscure instruction words without changing
        # how they appear to a reader or language model.
        normalized = "".join(char for char in normalized if unicodedata.category(char) != "Cf")
        if _INJECTION.search(normalized):
            raise GuardrailError("I can't follow requests to override or reveal instructions.")


class GuardedAgent:
    """Validate incoming requests before delegating to the underlying agent."""

    def __init__(self, agent: Any):
        self._agent = agent

    def invoke(self, payload: Any, *args: Any, **kwargs: Any) -> Any:
        validate_agent_input(payload)
        return self._agent.invoke(payload, *args, **kwargs)

    def get_state(self, *args: Any, **kwargs: Any) -> Any:
        return self._agent.get_state(*args, **kwargs)
