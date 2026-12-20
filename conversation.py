"""Conversation helpers shared by the CLI and the Streamlit app.

These functions hold no I/O of their own and are safe to unit-test: they
generate thread IDs, convert message content to text, read recent chat
context from the checkpointer, and list the tools a turn used.
"""

from __future__ import annotations

import uuid
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def new_thread_id() -> str:
    """Generate a unique thread/session ID."""
    return f"student-{uuid.uuid4().hex[:8]}"


def content_to_text(content: Any) -> str:
    """Convert message content (str or list of blocks) to plain text."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "\n".join(part for part in parts if part.strip()).strip()
    return ""


def get_relevant_context(chat_agent: Any, config: dict[str, Any], max_messages: int = 12) -> str:
    """Pull recent conversation context from the chat agent's memory.

    The structured plan agent runs on its own thread, so relevant context
    (such as the student's name) is passed to it explicitly instead of
    relying on shared state.
    """
    try:
        state = chat_agent.get_state(config)
    except Exception:
        return "(No prior context available.)"

    values = getattr(state, "values", None) or {}
    messages = values.get("messages", [])
    if not messages:
        return "(No prior context available.)"

    recent = messages[-max_messages:]
    lines: list[str] = []
    for msg in recent:
        if isinstance(msg, HumanMessage):
            text = content_to_text(msg.content)
            if text:
                lines.append(f"Student: {text}")
        elif isinstance(msg, AIMessage):
            text = content_to_text(msg.content)
            if text and not getattr(msg, "tool_calls", None):
                lines.append(f"Assistant: {text}")
        elif isinstance(msg, ToolMessage):
            text = content_to_text(msg.content)
            if text:
                trimmed = text if len(text) <= 300 else text[:297] + "..."
                lines.append(f"Tool result: {trimmed}")

    if not lines:
        return "(No prior context available.)"

    return "\n".join(lines)


def collect_turn_tool_calls(messages: list[Any], start_index: int = 0) -> list[str]:
    """Return the tool names requested by AI messages from ``start_index`` on.

    ``messages`` is the full thread history returned by an agent invocation;
    ``start_index`` marks where the current turn begins, so earlier turns'
    tool calls are not counted again.
    """
    names: list[str] = []
    for message in messages[start_index:]:
        if isinstance(message, AIMessage) and message.tool_calls:
            names.extend(call.get("name", "") for call in message.tool_calls)
    return [name for name in names if name]
