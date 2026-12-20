"""Tools for the Student Helper Agent.

Each tool is a plain Python function decorated with LangChain's @tool.
Tools contain small, clearly labeled sample data so the agent can answer
common questions without guessing.
"""

from __future__ import annotations

from typing import Any, Callable

try:
    # LangChain 1.x convenience import
    from langchain.tools import tool
except ImportError:  # pragma: no cover - fallback for environment differences
    try:
        from langchain_core.tools import tool
    except ImportError:  # pragma: no cover - minimal fallback for local unit tests
        def tool(func: Callable[..., str]) -> Callable[..., str]:
            """Minimal fallback decorator so tool logic can be tested without LangChain."""

            def invoke(args: dict[str, Any] | None = None, **kwargs: Any) -> str:
                payload = dict(args or {})
                payload.update(kwargs)
                return func(**payload)

            setattr(func, "invoke", invoke)
            setattr(func, "name", func.__name__)
            setattr(func, "description", (func.__doc__ or "").strip())
            return func

# ---------------------------------------------------------------------------
# Sample data (replace with real schedules/definitions before production use)
# ---------------------------------------------------------------------------

COURSE_SCHEDULES: dict[str, dict[str, str]] = {
    "python": {
        "name": "Python Programming",
        "days": "Monday and Wednesday",
        "time": "10:00 AM - 11:30 AM",
        "location": "Room 101 (Computer Lab)",
    },
    "langchain": {
        "name": "LangChain Fundamentals",
        "days": "Tuesday and Thursday",
        "time": "2:00 PM - 3:30 PM",
        "location": "Room 204 (AI Lab)",
    },
    "generative ai": {
        "name": "Generative AI",
        "days": "Friday",
        "time": "9:00 AM - 12:00 PM",
        "location": "Room 305 (Seminar Hall)",
    },
}

AI_TERMS: dict[str, dict[str, str]] = {
    "llm": {
        "term": "LLM (Large Language Model)",
        "definition": (
            "A large language model is an AI program trained on a huge amount of text "
            "so it can understand questions and generate human-like responses."
        ),
        "example": "Example: ChatGPT and other chat assistants are powered by LLMs.",
    },
    "token": {
        "term": "Token",
        "definition": (
            "A token is a small chunk of text that a model reads or writes. "
            "A token can be a whole word, part of a word, or punctuation."
        ),
        "example": "Example: The word 'learning' might be split into smaller tokens by a model.",
    },
    "embedding": {
        "term": "Embedding",
        "definition": (
            "An embedding is a list of numbers that represents the meaning of text. "
            "Texts with similar meanings usually have similar embeddings."
        ),
        "example": "Example: 'dog' and 'puppy' often end up close together in embedding space.",
    },
    "rag": {
        "term": "RAG (Retrieval-Augmented Generation)",
        "definition": (
            "RAG is a method where the AI first retrieves relevant information from a knowledge "
            "source, then uses that information to generate a better, more grounded answer."
        ),
        "example": "Example: A chatbot can search course notes before answering a student's question.",
    },
    "agent": {
        "term": "Agent",
        "definition": (
            "An agent is an AI system that can decide what to do next and use tools to complete a task, "
            "not just produce plain text."
        ),
        "example": "Example: A student helper agent can look up a class schedule tool when asked about class time.",
    },
    "tool calling": {
        "term": "Tool Calling",
        "definition": (
            "Tool calling is when an AI model chooses a function (tool) to run and provides the inputs it needs. "
            "The tool's result is then used to form the final answer."
        ),
        "example": "Example: The model calls study_hours(topics=5) to calculate total study time.",
    },
}


def _normalize_key(value: str) -> str:
    """Normalize user-provided keys for case-insensitive lookup."""
    return " ".join(value.strip().lower().split())


@tool
def course_schedule(course_name: str) -> str:
    """Look up the class schedule for a course.

    Use this tool when a student asks when a class meets, what day/time a course is,
    or where a course is held.

    Args:
        course_name: The name of the course (for example, "Python", "LangChain", or "Generative AI").

    Returns:
        A readable string with the course schedule, or a clear message if the course is unknown.
    """
    if not isinstance(course_name, str) or not course_name.strip():
        return "Please provide a course name, such as Python, LangChain, or Generative AI."

    key = _normalize_key(course_name)
    course = COURSE_SCHEDULES.get(key)

    if course is None:
        available = ", ".join(info["name"] for info in COURSE_SCHEDULES.values())
        return (
            f"I don't have schedule data for '{course_name.strip()}'. "
            f"Available courses with sample schedules: {available}. "
            "Please check the official timetable for other courses."
        )

    return (
        f"{course['name']} schedule (sample data): "
        f"{course['days']}, {course['time']}. "
        f"Location: {course['location']}."
    )


@tool
def define_term(term: str) -> str:
    """Explain an AI term in simple, beginner-friendly language.

    Use this tool when a student asks what an AI concept means.

    Args:
        term: The AI term to define (for example, "LLM", "token", "embedding", "RAG", "agent", "tool calling").

    Returns:
        A readable definition with a short example, or a clear message if the term is unknown.
    """
    if not isinstance(term, str) or not term.strip():
        return "Please provide an AI term to define, such as LLM, token, embedding, RAG, agent, or tool calling."

    key = _normalize_key(term)
    entry = AI_TERMS.get(key)

    if entry is None:
        available = ", ".join(info["term"] for info in AI_TERMS.values())
        return (
            f"I don't have a definition for '{term.strip()}' in my sample glossary. "
            f"Available terms: {available}. "
            "Try one of these, or ask your instructor for course-specific terminology."
        )

    return f"{entry['term']}: {entry['definition']} {entry['example']}"


@tool
def study_hours(topics: int, hours_per_topic: float = 2.0) -> str:
    """Estimate total study hours based on the number of topics.

    Use this tool when a student wants to know how long to study.

    Args:
        topics: The number of topics to study. Must be a positive integer.
        hours_per_topic: Estimated hours per topic. Must be greater than 0. Defaults to 2.0.

    Returns:
        A readable string showing the calculation and total hours, or a validation message.
    """
    if isinstance(topics, bool) or not isinstance(topics, int):
        return "Invalid input: 'topics' must be a whole number (integer) greater than 0."
    if topics <= 0:
        return "Invalid input: 'topics' must be greater than 0. Please provide a positive number of topics."

    if isinstance(hours_per_topic, bool) or not isinstance(hours_per_topic, (int, float)):
        return "Invalid input: 'hours_per_topic' must be a number greater than 0."
    if hours_per_topic <= 0:
        return "Invalid input: 'hours_per_topic' must be greater than 0. Please provide a positive number."

    total = topics * float(hours_per_topic)
    # Format nicely (avoid unnecessary .0 in common cases, but keep clarity).
    hours_text = f"{float(hours_per_topic):g}"
    total_text = f"{total:g}"

    default_note = ""
    if float(hours_per_topic) == 2.0:
        default_note = " (default estimate of 2 hours per topic)"

    return (
        f"Study time estimate{default_note}: "
        f"{topics} topic(s) x {hours_text} hour(s) per topic = {total_text} hour(s) total. "
        "This is an estimate; adjust based on topic difficulty and your pace."
    )


# Convenient list for agent creation.
ALL_TOOLS = [course_schedule, define_term, study_hours]
