"""Study-plan prompt building and rendering.

Shared by the CLI (`main.py`) and the Streamlit app (`streamlit_app.py`) so
the plan request and its presentation cannot drift apart.
"""

from __future__ import annotations

from schemas import StudyPlan


def build_plan_request(
    subject: str,
    duration_days: int | None,
    hours_per_day: float | None,
    constraints: str,
    context: str,
) -> str:
    """Compose the explicit request sent to the structured plan agent.

    The request restates the student's constraints and includes recent chat
    context, because the plan agent runs on its own short-lived thread.
    """
    parts = [
        "Create a structured study plan for this student request.",
        f"Subject: {subject}",
    ]
    if duration_days is not None:
        parts.append(f"Duration: {duration_days} day(s)")
    if hours_per_day is not None:
        parts.append(f"Time available: {hours_per_day:g} hour(s) per day")
    if constraints:
        parts.append(f"Constraints/preferences: {constraints}")
    parts.extend(
        [
            "",
            "Relevant context from the chat session (use this to personalize the plan, e.g., student name):",
            context,
            "",
            "Requirements: session hours must sum to total_hours; session days must be within duration_days; "
            "respect the stated time constraints. If you made assumptions, list them in tips.",
        ]
    )
    return "\n".join(parts)


def _table_cell(value: str) -> str:
    """Make a string safe for a Markdown table cell."""
    return " ".join(value.split()).replace("|", "\\|")


def format_plan_markdown(plan: StudyPlan) -> str:
    """Render a StudyPlan as readable Markdown (without the JSON)."""
    name = plan.student_name or "(not provided)"
    sessions = "\n".join(
        f"| {session.day} | {_table_cell(session.topic)} | {session.hours:g} | {_table_cell(session.activity)} |"
        for session in plan.sessions
    )
    tips = "\n".join(f"- {tip}" for tip in plan.tips)

    return (
        f"**Student:** {name}  \n"
        f"**Subject:** {plan.subject}  \n"
        f"**Duration:** {plan.duration_days} day(s) · **Total:** {plan.total_hours:g} hour(s)\n\n"
        "| Day | Topic | Hours | Activity |\n"
        "|---:|---|---:|---|\n"
        f"{sessions}\n\n"
        "**Tips**\n\n"
        f"{tips}"
    )
