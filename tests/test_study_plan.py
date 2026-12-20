"""Tests for StudyPlan schema validation and structured plan generation."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ValidationError

from agent import build_checkpointer, build_study_plan_agent, make_thread_config
from main import format_study_plan, handle_plan
from schemas import StudyPlan, StudySession


def _valid_plan() -> StudyPlan:
    return StudyPlan(
        student_name="Ali",
        subject="LangChain",
        total_hours=10.0,
        duration_days=5,
        sessions=[
            StudySession(day=1, topic="Intro to LangChain", hours=2.0, activity="Read docs and take notes"),
            StudySession(day=2, topic="Models and Prompts", hours=2.0, activity="Practice prompt examples"),
            StudySession(day=3, topic="Tools", hours=2.0, activity="Build a simple tool"),
            StudySession(day=4, topic="Memory", hours=2.0, activity="Add thread-based memory"),
            StudySession(day=5, topic="Structured Output", hours=2.0, activity="Create a StudyPlan schema"),
        ],
        tips=["Take short breaks.", "Review yesterday's notes before starting."],
    )


def test_valid_study_plan_passes() -> None:
    plan = _valid_plan()
    assert plan.total_hours == 10.0
    assert len(plan.sessions) == 5


def test_session_hours_must_sum_to_total() -> None:
    with pytest.raises(ValidationError) as exc:
        StudyPlan(
            student_name="Ali",
            subject="LangChain",
            total_hours=10.0,
            duration_days=5,
            sessions=[
                StudySession(day=1, topic="A", hours=2.0, activity="Study"),
                StudySession(day=2, topic="B", hours=2.0, activity="Study"),
            ],
            tips=["Review notes."],
        )
    assert "sum to total_hours" in str(exc.value)


def test_session_day_must_fit_duration() -> None:
    with pytest.raises(ValidationError) as exc:
        StudyPlan(
            subject="Python",
            total_hours=2.0,
            duration_days=2,
            sessions=[
                StudySession(day=3, topic="Too late", hours=2.0, activity="Study"),
            ],
            tips=["Plan ahead."],
        )
    assert "exceeds duration_days" in str(exc.value)


def test_rejects_non_positive_hours() -> None:
    with pytest.raises(ValidationError):
        StudySession(day=1, topic="Bad", hours=0, activity="Nope")


def test_rejects_empty_tips() -> None:
    with pytest.raises(ValidationError):
        StudyPlan(
            subject="Python",
            total_hours=2.0,
            duration_days=1,
            sessions=[StudySession(day=1, topic="Basics", hours=2.0, activity="Practice")],
            tips=["   "],
        )


def test_study_plan_json_round_trip() -> None:
    plan = _valid_plan()
    data = plan.model_dump()
    restored = StudyPlan.model_validate(data)
    assert restored == plan


class _StructuredFakeModel(BaseChatModel):
    """Fake model that returns a valid StudyPlan tool call."""

    model_name: str = "structured-fake"

    @property
    def _llm_type(self) -> str:
        return "structured-fake"

    def _generate(
        self,
        messages: list[Any],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        plan = _valid_plan().model_dump()
        ai = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "StudyPlan",
                    "args": plan,
                    "id": "call_plan_1",
                    "type": "tool_call",
                }
            ],
        )
        return ChatResult(generations=[ChatGeneration(message=ai)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "_StructuredFakeModel":
        return self


def test_plan_agent_returns_validated_study_plan() -> None:
    """The structured agent exposes a StudyPlan in `structured_response`."""
    plan_agent = build_study_plan_agent(
        checkpointer=build_checkpointer(),
        model_name=_StructuredFakeModel(),
    )
    result = plan_agent.invoke(
        {"messages": [{"role": "user", "content": "Create a 5-day LangChain plan."}]},
        config=make_thread_config("plan-test"),
    )

    plan = result.get("structured_response")
    assert isinstance(plan, StudyPlan)
    assert plan.total_hours == 10.0
    assert plan.duration_days == 5
    assert sum(session.hours for session in plan.sessions) == 10.0


def test_format_study_plan_shows_readable_text_and_json() -> None:
    """The CLI renderer includes both a readable plan and its JSON."""
    plan = _valid_plan()
    rendered = format_study_plan(plan)

    assert "STUDY PLAN" in rendered
    assert "Student: Ali" in rendered
    assert "Subject: LangChain" in rendered
    assert "Total hours: 10 hour(s)" in rendered
    assert "Day 1:" in rendered
    assert '"total_hours": 10.0' in rendered
    assert '"sessions"' in rendered


class _FakeChatAgent:
    def get_state(self, config: Any) -> Any:
        return SimpleNamespace(values={"messages": []})


class _FakePlanAgent:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, Any]] = []

    def invoke(self, payload: Any, config: Any) -> dict[str, Any]:
        self.calls.append((payload, config))
        return {"structured_response": _valid_plan()}


def test_handle_plan_valid_flow(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A valid /plan flow calls the plan agent and renders the plan + JSON."""
    answers = iter(["LangChain", "5", "2", ""])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    plan_agent = _FakePlanAgent()
    handle_plan(_FakeChatAgent(), plan_agent, {"configurable": {"thread_id": "chat-test"}})

    request = plan_agent.calls[0][0]["messages"][0]["content"]
    assert "LangChain" in request
    assert "5 day(s)" in request
    assert "2 hour(s) per day" in request
    assert "Relevant context" in request

    output = capsys.readouterr().out
    assert "STUDY PLAN" in output
    assert "Total hours: 10 hour(s)" in output
    assert '"total_hours": 10.0' in output


def test_handle_plan_cancels_on_invalid_days(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Invalid day input cancels without calling the plan agent."""
    answers = iter(["LangChain", "abc"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    plan_agent = _FakePlanAgent()
    handle_plan(_FakeChatAgent(), plan_agent, {"configurable": {"thread_id": "chat-test"}})

    assert plan_agent.calls == []
    assert "Invalid number of days" in capsys.readouterr().out


def test_handle_plan_cancels_on_empty_subject(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty subject cancels without calling the plan agent."""
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")

    plan_agent = _FakePlanAgent()
    handle_plan(_FakeChatAgent(), plan_agent, {"configurable": {"thread_id": "chat-test"}})

    assert plan_agent.calls == []
    assert "subject is required" in capsys.readouterr().out
