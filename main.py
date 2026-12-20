"""Command-line chat app for the Student Helper Agent.

Run:
    python main.py

Commands:
    /plan   - Create a structured study plan (guided prompt).
    /reset  - Start a new conversation (new thread_id, clears memory).
    /exit   - Quit the app.
"""

from __future__ import annotations

import json
import sys
import uuid
from typing import Any

from agent import (
    build_chat_agent,
    build_checkpointer,
    build_study_plan_agent,
    extract_text_response,
    make_thread_config,
)
from config import get_settings
from conversation import get_relevant_context, new_thread_id
from plan_helpers import build_plan_request
from schemas import StudyPlan


def configure_console() -> None:
    """Make console output safe for non-ASCII model text.

    Windows consoles often default to a legacy code page (for example cp1252),
    where printing an emoji raises UnicodeEncodeError. Reconfiguring to UTF-8
    with replacement errors keeps the CLI from crashing on model output.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):  # pragma: no cover - unusual stream types
            pass


def print_banner(thread_id: str) -> None:
    """Print a friendly startup banner."""
    print("=" * 60)
    print("  Student Helper Agent")
    print("  Your friendly AI teacher for schedules, AI terms, and study plans.")
    print("=" * 60)
    print(f"Session thread_id: {thread_id}")
    print("Commands: /plan (study plan)  /reset (new session)  /exit (quit)")
    print("Tip: I remember details within this session. /reset starts fresh.")
    print("-" * 60)


def format_study_plan(plan: StudyPlan) -> str:
    """Render a StudyPlan as readable text plus JSON."""
    lines: list[str] = []
    lines.append("")
    lines.append("=" * 60)
    lines.append("STUDY PLAN")
    lines.append("=" * 60)
    name = plan.student_name or "(not provided)"
    lines.append(f"Student: {name}")
    lines.append(f"Subject: {plan.subject}")
    lines.append(f"Duration: {plan.duration_days} day(s)")
    lines.append(f"Total hours: {plan.total_hours:g} hour(s)")
    lines.append("")
    lines.append("Sessions:")
    for session in plan.sessions:
        lines.append(
            f"  Day {session.day}: {session.topic} ({session.hours:g} hr) - {session.activity}"
        )
    lines.append("")
    lines.append("Tips:")
    for i, tip in enumerate(plan.tips, start=1):
        lines.append(f"  {i}. {tip}")
    lines.append("")
    lines.append("JSON (structured output):")
    lines.append(json.dumps(plan.model_dump(), indent=2))
    lines.append("=" * 60)
    return "\n".join(lines)


def handle_plan(
    chat_agent: Any,
    plan_agent: Any,
    config: dict[str, Any],
) -> None:
    """Prompt the user for study-plan details and display a structured plan."""
    print("\nLet's create a study plan. Please answer a few questions.")
    subject = input("Subject/course: ").strip()
    if not subject:
        print("Study plan canceled: subject is required.")
        return

    duration_days: int | None = None
    hours_per_day: float | None = None

    duration_raw = input("How many days? (e.g., 5): ").strip()
    if duration_raw:
        try:
            duration_days = int(duration_raw)
            if duration_days <= 0:
                print("Invalid number of days: must be a positive whole number.")
                return
        except ValueError:
            print("Invalid number of days: please enter a whole number like 5.")
            return

    hours_raw = input("Hours per day? (e.g., 2): ").strip()
    if hours_raw:
        try:
            hours_per_day = float(hours_raw)
            if hours_per_day <= 0:
                print("Invalid hours per day: must be a positive number.")
                return
        except ValueError:
            print("Invalid hours per day: please enter a number like 2.")
            return

    constraints = input("Any constraints or preferences? (optional): ").strip()

    context = get_relevant_context(chat_agent, config)

    # The plan agent gets its own short-lived thread. Context is passed
    # explicitly below, so it does not need (or pollute) chat memory.
    plan_config = make_thread_config(f"plan-{uuid.uuid4().hex[:8]}")

    # Build an explicit request that includes context from the chat session.
    request = build_plan_request(subject, duration_days, hours_per_day, constraints, context)

    try:
        result = plan_agent.invoke(
            {"messages": [{"role": "user", "content": request}]},
            config=plan_config,
        )
    except Exception as exc:
        print(f"\nSorry, I couldn't generate a study plan right now: {exc}")
        print("Tip: check your MODEL_NAME and API key, and make sure your model supports structured output.")
        return

    plan = result.get("structured_response")
    if not isinstance(plan, StudyPlan):
        # Some providers may return a dict; try to validate it.
        if isinstance(plan, dict):
            try:
                plan = StudyPlan.model_validate(plan)
            except Exception as exc:
                print(f"\nThe model returned a plan, but it didn't match the expected schema: {exc}")
                print("Raw response:")
                print(plan)
                return
        else:
            print("\nThe model did not return a structured StudyPlan. Raw result keys:", list(result.keys()))
            return

    # Extra safety check (the schema validator should already enforce this).
    try:
        plan = StudyPlan.model_validate(plan.model_dump())
    except Exception as exc:
        print(f"\nPlan validation failed: {exc}")
        return

    print(format_study_plan(plan))


def handle_chat(chat_agent: Any, config: dict[str, Any], user_input: str) -> None:
    """Send a normal chat message to the agent and print the response."""
    try:
        result = chat_agent.invoke(
            {"messages": [{"role": "user", "content": user_input}]},
            config=config,
        )
    except Exception as exc:
        print(f"\nSorry, something went wrong while contacting the model: {exc}")
        print("Tips: check your OPENAI_API_KEY, MODEL_NAME, internet connection, and model access.")
        return

    print(f"\nAssistant: {extract_text_response(result)}")


def main() -> None:
    """Run the interactive CLI."""
    configure_console()

    # Validate settings early so the user gets a clear message.
    try:
        settings = get_settings()
    except ValueError as exc:
        print(f"Configuration error: {exc}")
        print("Set OPENAI_API_KEY in .env or in your environment.")
        return
    except Exception as exc:
        print(f"Unexpected configuration error: {exc}")
        return

    # A single checkpointer is shared so memory behavior is consistent.
    # Note: InMemorySaver is process-local and temporary (lost on restart).
    checkpointer = build_checkpointer()

    try:
        chat_agent = build_chat_agent(checkpointer=checkpointer, model_name=settings.model_name)
        # Plans are one-shot and receive explicit chat context, so the plan
        # agent uses its own checkpointer instead of the chat thread's.
        plan_agent = build_study_plan_agent(model_name=settings.model_name)
    except Exception as exc:
        print(f"Failed to initialize the agent: {exc}")
        print("Check that dependencies are installed and MODEL_NAME is a supported provider:model string.")
        return

    thread_id = new_thread_id()
    config = make_thread_config(thread_id)
    print_banner(thread_id)

    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            print("Please type a question, or use /plan, /reset, or /exit.")
            continue

        command = user_input.lower()

        try:
            if command in {"/exit", "exit", "quit", "/quit"}:
                print("Goodbye! Good luck with your studies.")
                break

            if command in {"/reset", "reset"}:
                thread_id = new_thread_id()
                config = make_thread_config(thread_id)
                print("\nStarted a new session. Previous conversation memory was not carried over.")
                print(f"New thread_id: {thread_id}")
                continue

            if command in {"/plan", "plan"}:
                handle_plan(chat_agent, plan_agent, config)
                continue

            handle_chat(chat_agent, config, user_input)
        except Exception as exc:  # keep the CLI alive and never dump a traceback
            print(f"\nSomething unexpected went wrong: {exc}")
            print("You can keep going, or use /reset or /exit.")


if __name__ == "__main__":
    main()
