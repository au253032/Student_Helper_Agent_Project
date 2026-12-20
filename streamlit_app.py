"""Streamlit web UI for the Student Helper Agent.

Run locally:
    streamlit run streamlit_app.py

The interface calls the FastAPI backend, which holds the API key and agents.
Set BACKEND_URL when the backend is not running on localhost port 8000.
"""

from __future__ import annotations

import json
import os
import uuid

import httpx
import streamlit as st

from plan_helpers import format_plan_markdown
from schemas import StudyPlan

st.set_page_config(
    page_title="Student Helper Agent",
    page_icon="🎓",
    layout="centered",
)

SUGGESTIONS = {
    "When is the LangChain class?": "When is the LangChain class?",
    "What is RAG?": "What is RAG?",
    "How many hours do I need for 5 topics?": "How many hours do I need for 5 topics?",
    "Estimate study hours for -3 topics": "Estimate study hours for -3 topics.",
}


def backend_url() -> str:
    """Return the configured backend address, defaulting to local development."""
    try:
        configured = st.secrets.get("BACKEND_URL", "")
    except Exception:
        configured = ""
    return (os.getenv("BACKEND_URL") or str(configured) or "http://127.0.0.1:8000").rstrip("/")


def backend_post(path: str, payload: dict | None = None) -> dict:
    """Send a request to the backend without exposing internal error details."""
    try:
        secret = st.secrets.get("BACKEND_API_KEY", "")
    except Exception:
        secret = ""
    key = os.getenv("BACKEND_API_KEY") or str(secret)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        response = httpx.post(f"{backend_url()}{path}", json=payload, headers=headers, timeout=120.0)
        if response.status_code == 404 and path != "/session":
            st.session_state.session_id = None
            raise RuntimeError("Your session expired. Select New conversation and try again.")
        if response.status_code == 422:
            raise RuntimeError("Please check your input and try again. Chat messages must be 4,000 characters or fewer.")
        if response.status_code == 400:
            raise RuntimeError("The request could not be processed. Please check your input and try again.")
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError("Invalid backend response")
        return result
    except (httpx.HTTPError, ValueError) as exc:
        raise RuntimeError("Could not complete the request. Check that the backend is running and try again.") from exc


def session_id() -> str:
    if not st.session_state.session_id:
        token = backend_post("/session").get("session_id")
        if not isinstance(token, str) or not token:
            raise RuntimeError("The backend returned an invalid session. Please try again.")
        st.session_state.session_id = token
    return st.session_state.session_id


def reset_chat() -> None:
    """Start a fresh conversation with its own memory thread."""
    st.session_state.session_id = None
    st.session_state.messages = []
    st.session_state.plan = None


def plan_filename(subject: str) -> str:
    """Build a safe download filename from the plan subject."""
    slug = "".join(char if char.isalnum() else "-" for char in subject.lower()).strip("-")
    return f"study-plan-{slug or 'plan'}.json"


def render_plan(plan: StudyPlan) -> None:
    """Draw the structured plan, its JSON, and a download button."""
    with st.container(border=True):
        st.subheader("Your study plan")
        st.markdown(format_plan_markdown(plan))
        st.download_button(
            "Download plan (JSON)",
            data=json.dumps(plan.model_dump(), indent=2),
            file_name=plan_filename(plan.subject),
            mime="application/json",
            icon=":material/download:",
        )
        with st.expander("Structured JSON"):
            st.json(plan.model_dump())


def render_message(message: dict) -> None:
    """Draw one stored chat message and the tools it used."""
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if tools := message.get("tools"):
            st.caption("Tools used: " + ", ".join(f"`{name}`" for name in tools))


st.session_state.setdefault("session_id", None)
st.session_state.setdefault("messages", [])
st.session_state.setdefault("plan", None)

with st.sidebar:
    st.header("Session")
    st.button(
        "New conversation",
        icon=":material/refresh:",
        width="stretch",
        on_click=reset_chat,
        key="new_conversation",
    )
    st.caption("Start a new conversation whenever you want a fresh chat.")

    st.divider()
    st.subheader("Study plan")
    with st.form("plan_form", border=False):
        plan_subject = st.text_input("Subject or course", placeholder="LangChain", key="plan_subject")
        plan_days = st.number_input(
            "Days", min_value=1, max_value=30, value=5, step=1, key="plan_days"
        )
        plan_hours = st.number_input(
            "Hours per day", min_value=0.5, max_value=12.0, value=2.0, step=0.5, key="plan_hours"
        )
        plan_constraints = st.text_input(
            "Constraints (optional)", placeholder="Focus on tools and memory", key="plan_constraints"
        )
        submitted = st.form_submit_button(
            "Create plan", icon=":material/event_note:", width="stretch"
        )

    if submitted:
        if not plan_subject.strip():
            st.error("Enter a subject or course to create a plan.")
        else:
            with st.spinner("Building your plan…"):
                try:
                    study_plan = StudyPlan.model_validate(backend_post("/plan", {
                        "session_id": session_id(), "subject": plan_subject.strip(),
                        "days": int(plan_days), "hours": float(plan_hours),
                        "constraints": plan_constraints.strip(),
                    }))
                except RuntimeError as exc:
                    st.error(str(exc))
                except ValueError:
                    st.error("The backend returned an invalid plan. Please try again.")
                else:
                    st.session_state.plan = study_plan.model_dump()
                    st.success("Plan ready.")

    st.divider()
    st.caption("Class schedules and glossary definitions are sample data.")

st.title("Student Helper Agent")
st.caption("Ask a question below, or use the sidebar to make a study plan.")

if st.session_state.plan is not None:
    try:
        render_plan(StudyPlan.model_validate(st.session_state.plan))
    except ValueError:
        st.error("The saved plan is no longer valid. Please create a new one.")

for stored_message in st.session_state.messages:
    render_message(stored_message)

suggestion_slot = None
if not st.session_state.messages:
    suggestion_slot = st.empty()
    choice = suggestion_slot.pills(
        "Try asking",
        list(SUGGESTIONS),
        label_visibility="collapsed",
    )
else:
    choice = None

prompt = st.chat_input("Ask about schedules, AI terms, study hours, or your name", key="chat")

if choice:
    prompt = SUGGESTIONS[choice]

if prompt:
    if suggestion_slot is not None:
        suggestion_slot.empty()

    user_message = {"id": uuid.uuid4().hex, "role": "user", "content": prompt}
    st.session_state.messages.append(user_message)
    render_message(user_message)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                result = backend_post("/chat", {"session_id": session_id(), "message": prompt})
                if not isinstance(result.get("answer"), str) or not isinstance(result.get("tools", []), list):
                    raise RuntimeError("The backend returned an invalid response. Please try again.")
            except RuntimeError as exc:
                answer = str(exc)
                tools: list[str] = []
            else:
                answer = result["answer"]
                tools = result.get("tools", [])

        st.markdown(answer)
        if tools:
            st.caption("Tools used: " + ", ".join(f"`{name}`" for name in tools))

    st.session_state.messages.append(
        {
            "id": uuid.uuid4().hex,
            "role": "assistant",
            "content": answer,
            "tools": tools,
        }
    )
