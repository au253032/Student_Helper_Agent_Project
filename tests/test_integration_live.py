"""Live-model integration tests (real API calls).

These tests are excluded from the default `pytest` run (see `pytest.ini`).
They require a real, non-placeholder `OPENAI_API_KEY` (in `.env` or the shell)
and a valid `provider:model` `MODEL_NAME`.

Run explicitly:

    pytest -m integration

Each test exercises behavior the deterministic fake-model tests cannot prove:
that the real model actually routes to the tools, refuses to invent schedule
data, remembers within a thread, and returns a valid structured StudyPlan.
"""

from __future__ import annotations

import os

import pytest
from dotenv import load_dotenv
from langchain_core.messages import AIMessage

from agent import (
    build_chat_agent,
    build_checkpointer,
    build_study_plan_agent,
    extract_text_response,
    make_thread_config,
)
from config import get_settings
from schemas import StudyPlan

pytestmark = pytest.mark.integration

load_dotenv()


def _has_live_key() -> bool:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return bool(key) and key != "your_api_key_here"


requires_live_key = pytest.mark.skipif(
    not _has_live_key(),
    reason="No live OPENAI_API_KEY configured (set it in .env).",
)


def _tool_names(messages: list[object]) -> list[str]:
    """Collect tool names requested by any AI message in a conversation."""
    return [
        tool_call.get("name", "")
        for message in messages
        if isinstance(message, AIMessage) and message.tool_calls
        for tool_call in message.tool_calls
    ]


@requires_live_key
def test_live_chat_routes_to_course_schedule_and_remembers_name() -> None:
    """Q1 + Q4: the real model calls the tool and recalls the name in-thread."""
    agent = build_chat_agent(
        checkpointer=build_checkpointer(),
        model_name=get_settings().model_name,
    )
    config = make_thread_config("it-live-chat")

    first = agent.invoke(
        {"messages": [{"role": "user", "content": "Hi, I'm Ali. When is the LangChain class?"}]},
        config=config,
    )
    assert "course_schedule" in _tool_names(first["messages"]), "Expected a course_schedule tool call"
    answer = extract_text_response(first)
    assert "Tuesday" in answer or "Thursday" in answer, f"Schedule facts missing from: {answer!r}"

    second = agent.invoke(
        {"messages": [{"role": "user", "content": "What is my name?"}]},
        config=config,
    )
    assert "Ali" in extract_text_response(second)


@requires_live_key
def test_live_unknown_course_does_not_invent_a_schedule() -> None:
    """Q6: unknown course reports missing data instead of making one up."""
    agent = build_chat_agent(
        checkpointer=build_checkpointer(),
        model_name=get_settings().model_name,
    )
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "When is the Data Science class?"}]},
        config=make_thread_config("it-live-unknown"),
    )

    assert "course_schedule" in _tool_names(result["messages"])
    answer = extract_text_response(result).lower().replace("\u2019", "'")
    assert "don't have" in answer or "do not have" in answer, f"Expected a refusal, got: {answer!r}"


@requires_live_key
def test_live_structured_plan_respects_request_constraints() -> None:
    """Q5: 5 days x 2 hours returns a validated 10-hour StudyPlan."""
    agent = build_study_plan_agent(model_name=get_settings().model_name)
    request = (
        "Create a structured study plan for this student request.\n"
        "Subject: LangChain\n"
        "Duration: 5 day(s)\n"
        "Time available: 2 hour(s) per day\n"
        "Constraints/preferences: Focus on tools and memory\n\n"
        "Relevant context from the chat session:\n"
        "Student: Hi, I'm Ali.\n\n"
        "Requirements: session hours must sum to total_hours; session days must be within "
        "duration_days; respect the stated time constraints. If you made assumptions, list them in tips."
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": request}]},
        config=make_thread_config("it-live-plan"),
    )

    plan = result.get("structured_response")
    if isinstance(plan, dict):
        plan = StudyPlan.model_validate(plan)

    assert isinstance(plan, StudyPlan), f"Expected StudyPlan, got: {type(plan).__name__}"
    assert plan.duration_days == 5
    assert abs(plan.total_hours - 10.0) <= 0.01
    assert abs(sum(session.hours for session in plan.sessions) - 10.0) <= 0.01
    assert max(session.day for session in plan.sessions) <= 5
