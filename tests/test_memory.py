"""Memory and agent-behavior tests.

These tests are deterministic and do NOT call a real LLM. They use a fake
chat model to verify that:
- The agent is invoked with the expected thread_id config.
- The same thread_id preserves conversation state (memory).
- Different thread_ids do not share state.

They also include a small acceptance-style check for tool routing by
inspecting tool-call messages emitted by the fake model.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver

from agent import build_chat_agent, extract_text_response, make_thread_config
from main import get_relevant_context


class FakeChatModel(BaseChatModel):
    """A tiny fake chat model for deterministic tests.

    Behavior:
    - If the latest user message contains "what is my name", it replies with the
      name it finds in earlier messages (or says it doesn't know).
    - If the latest user message contains "when is the langchain class", it emits
      a tool call to course_schedule (simulating tool routing).
    - Otherwise it echoes a simple acknowledgement and remembers any name it sees
      in "hi, i'm <name>".
    """

    model_name: str = "fake-model"

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def _generate(
        self,
        messages: list[Any],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        # Find the latest human message and whether a tool result followed it.
        last_human = ""
        latest_human_index = -1
        for index, msg in enumerate(messages):
            if isinstance(msg, HumanMessage):
                last_human = _content_to_text(msg.content).lower()
                latest_human_index = index

        tool_result_after_human = any(
            isinstance(msg, ToolMessage) for msg in messages[latest_human_index + 1:]
        )

        # Simulate tool routing for the schedule question, but only once.
        # After the tool result arrives, return a final answer so the agent stops.
        if "when is the langchain class" in last_human:
            if tool_result_after_human:
                tool_text = next(
                    _content_to_text(msg.content)
                    for msg in reversed(messages)
                    if isinstance(msg, ToolMessage)
                )
                ai = AIMessage(content=f"Here is the schedule I found: {tool_text}")
            else:
                ai = AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "course_schedule",
                            "args": {"course_name": "LangChain"},
                            "id": "call_schedule_1",
                            "type": "tool_call",
                        }
                    ],
                )
            return ChatResult(generations=[ChatGeneration(message=ai)])

        # Simulate name recall from conversation history (no tool call).
        if "what is my name" in last_human:
            name = _find_name(messages)
            if name:
                ai = AIMessage(content=f"Your name is {name}.")
            else:
                ai = AIMessage(content="I don't know your name yet. Could you tell me?")
            return ChatResult(generations=[ChatGeneration(message=ai)])

        # Default: acknowledge and (implicitly) rely on message history for memory.
        name = _extract_name_from_text(last_human)
        if name:
            ai = AIMessage(content=f"Nice to meet you, {name}! How can I help you today?")
        else:
            ai = AIMessage(content="I'm here to help. What would you like to know?")
        return ChatResult(generations=[ChatGeneration(message=ai)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        # The agent calls bind_tools; for this fake model we just return self.
        return self


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and "text" in block:
                parts.append(str(block["text"]))
        return " ".join(parts)
    return str(content)


def _extract_name_from_text(text: str) -> str | None:
    # Very small heuristic for test purposes.
    lowered = text.lower()
    markers = ["i'm ", "i am ", "my name is "]
    for marker in markers:
        if marker in lowered:
            start = lowered.index(marker) + len(marker)
            rest = text[start:].strip()
            # Take the first token-ish name.
            name = rest.replace(".", " ").replace(",", " ").split()
            if name:
                return name[0].strip().capitalize()
    return None


def _find_name(messages: list[Any]) -> str | None:
    for msg in messages:
        if isinstance(msg, HumanMessage):
            name = _extract_name_from_text(_content_to_text(msg.content))
            if name:
                return name
    return None


def test_memory_same_thread_recalls_name() -> None:
    """Same thread_id should allow the agent to recall the student's name."""
    model = FakeChatModel()
    checkpointer = InMemorySaver()
    agent = build_chat_agent(checkpointer=checkpointer, model_name=model)
    config = make_thread_config("thread-ali")

    r1 = agent.invoke({"messages": [{"role": "user", "content": "Hi, I'm Ali."}]}, config=config)
    assert "Ali" in extract_text_response(r1)

    r2 = agent.invoke({"messages": [{"role": "user", "content": "What is my name?"}]}, config=config)
    assert "Ali" in extract_text_response(r2)


def test_memory_different_thread_does_not_recall_name() -> None:
    """Different thread_id should isolate memory between students."""
    model = FakeChatModel()
    checkpointer = InMemorySaver()
    agent = build_chat_agent(checkpointer=checkpointer, model_name=model)

    config_ali = make_thread_config("thread-ali")
    config_other = make_thread_config("thread-other")

    agent.invoke({"messages": [{"role": "user", "content": "Hi, I'm Ali."}]}, config=config_ali)

    r2 = agent.invoke({"messages": [{"role": "user", "content": "What is my name?"}]}, config=config_other)
    text = extract_text_response(r2).lower()
    assert "ali" not in text
    assert "don't know" in text or "could you tell me" in text


def test_tool_routing_emits_course_schedule_tool_call() -> None:
    """Verify tool routing by inspecting AI tool_call messages, not answer text."""
    model = FakeChatModel()
    checkpointer = InMemorySaver()
    agent = build_chat_agent(checkpointer=checkpointer, model_name=model)
    config = make_thread_config("thread-schedule")

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "When is the LangChain class?"}]},
        config=config,
    )

    messages = result["messages"]
    # Find any AI message that requested the course_schedule tool.
    tool_calls = []
    for msg in messages:
        if isinstance(msg, AIMessage) and msg.tool_calls:
            tool_calls.extend(msg.tool_calls)

    assert any(tc.get("name") == "course_schedule" for tc in tool_calls), (
        f"Expected a course_schedule tool call, got: {tool_calls}"
    )

    # Also confirm the tool actually ran and produced a ToolMessage.
    tool_messages = [m for m in messages if getattr(m, "type", None) == "tool"]
    assert any("LangChain Fundamentals" in _content_to_text(m.content) for m in tool_messages)


def test_relevant_context_includes_name_for_plan_agent() -> None:
    """Chat context (name, prior question) is available to pass explicitly to the plan agent."""
    model = FakeChatModel()
    checkpointer = InMemorySaver()
    agent = build_chat_agent(checkpointer=checkpointer, model_name=model)
    config = make_thread_config("thread-context")

    agent.invoke(
        {"messages": [{"role": "user", "content": "Hi, I'm Ali. When is the LangChain class?"}]},
        config=config,
    )

    context = get_relevant_context(agent, config)
    assert "Ali" in context
    assert "LangChain" in context
