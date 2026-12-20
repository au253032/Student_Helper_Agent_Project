"""Tests for the Streamlit web app and its shared helpers."""

from __future__ import annotations

from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage
from streamlit.testing.v1 import AppTest

from conversation import collect_turn_tool_calls, new_thread_id
from plan_helpers import build_plan_request, format_plan_markdown
from schemas import StudyPlan, StudySession

APP_FILE = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


def _plan(subject: str = "LangChain") -> StudyPlan:
    return StudyPlan(
        student_name="Ali",
        subject=subject,
        total_hours=4.0,
        duration_days=2,
        sessions=[
            StudySession(day=1, topic="Tools | calling", hours=2.0, activity="Build a tool"),
            StudySession(day=2, topic="Memory", hours=2.0, activity="Test recall"),
        ],
        tips=["Take breaks."],
    )


def test_build_plan_request_includes_inputs_and_context() -> None:
    request = build_plan_request("LangChain", 5, 2.0, "Focus on tools", "Student: Ali")

    assert "Subject: LangChain" in request
    assert "Duration: 5 day(s)" in request
    assert "Time available: 2 hour(s) per day" in request
    assert "Constraints/preferences: Focus on tools" in request
    assert "Student: Ali" in request
    assert "must sum to total_hours" in request


def test_build_plan_request_omits_unset_values() -> None:
    request = build_plan_request("Python", None, None, "", "(No prior context available.)")

    assert "Subject: Python" in request
    assert "Duration:" not in request
    assert "Time available:" not in request
    assert "Constraints/preferences:" not in request


def test_format_plan_markdown_renders_fields_and_escapes_pipes() -> None:
    rendered = format_plan_markdown(_plan())

    assert "**Student:** Ali" in rendered
    assert "**Duration:** 2 day(s)" in rendered
    assert "| Day | Topic | Hours | Activity |" in rendered
    assert "Tools \\| calling" in rendered
    assert "- Take breaks." in rendered


def test_collect_turn_tool_calls_only_counts_new_messages() -> None:
    history = [
        HumanMessage(content="old turn"),
        AIMessage(
            content="",
            tool_calls=[{"name": "course_schedule", "args": {}, "id": "1", "type": "tool_call"}],
        ),
        HumanMessage(content="new turn"),
        AIMessage(
            content="",
            tool_calls=[{"name": "study_hours", "args": {}, "id": "2", "type": "tool_call"}],
        ),
    ]

    assert collect_turn_tool_calls(history, start_index=2) == ["study_hours"]
    assert collect_turn_tool_calls(history) == ["course_schedule", "study_hours"]


def test_new_thread_id_has_stable_prefix() -> None:
    thread_id = new_thread_id()

    assert thread_id.startswith("student-")
    assert thread_id != new_thread_id()


def test_streamlit_app_renders_without_calling_the_model(monkeypatch) -> None:
    """The app loads, builds both agents, and paints the chat UI."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setenv("MODEL_NAME", "openai:gpt-4o-mini")

    app = AppTest.from_file(APP_FILE, default_timeout=120).run()

    assert not app.exception
    assert app.title[0].value == "Student Helper Agent"
    assert app.chat_input[0].placeholder.startswith("Ask about schedules")
    assert any("When is the LangChain class?" in option for option in app.pills[0].options)


def test_chat_uses_backend_and_new_conversation_resets_session(monkeypatch) -> None:
    import httpx

    calls = []

    def post(url, json=None, headers=None, timeout=None):
        calls.append((url, json, headers))
        body = {"session_id": "test-session"} if url.endswith("/session") else {
            "answer": "Hello student", "tools": ["define_term"]
        }
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("BACKEND_API_KEY", "test-backend-key")
    app = AppTest.from_file(APP_FILE, default_timeout=120).run()
    app.chat_input[0].set_value("What is RAG?").run()

    assert not app.exception
    assert calls[1][1] == {"session_id": "test-session", "message": "What is RAG?"}
    assert calls[0][2] == {"Authorization": "Bearer test-backend-key"}
    assert any(element.value == "Hello student" for element in app.markdown)
    app.button(key="new_conversation").click().run()
    assert app.session_state["session_id"] is None
    assert app.session_state["messages"] == []


def test_expired_session_gives_recovery_instructions(monkeypatch) -> None:
    import httpx

    def post(url, json=None, headers=None, timeout=None):
        if url.endswith("/session"):
            return httpx.Response(200, json={"session_id": "test-session"}, request=httpx.Request("POST", url))
        return httpx.Response(404, json={"detail": "private detail"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    app = AppTest.from_file(APP_FILE, default_timeout=120).run()
    app.chat_input[0].set_value("Hi").run()
    assert not app.exception
    assert app.session_state["session_id"] is None
    assert any("session expired" in element.value for element in app.markdown)
