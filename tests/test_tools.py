"""Deterministic unit tests for the Student Helper Agent tools."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tools import course_schedule, define_term, study_hours


def test_course_schedule_known_course_case_insensitive() -> None:
    result = course_schedule.invoke({"course_name": "langchain"})
    assert "LangChain Fundamentals" in result
    assert "Tuesday and Thursday" in result
    assert "2:00 PM - 3:30 PM" in result


def test_course_schedule_unknown_course() -> None:
    result = course_schedule.invoke({"course_name": "Data Science"})
    assert "don't have schedule data" in result.lower()
    assert "Data Science" in result
    # Should suggest known courses and not invent a schedule.
    assert "Python Programming" in result


def test_define_term_known_term_case_insensitive() -> None:
    result = define_term.invoke({"term": "rag"})
    assert "RAG" in result
    assert "retrieves relevant information" in result.lower()


def test_define_term_unknown_term() -> None:
    result = define_term.invoke({"term": "quantum"})
    assert "don't have a definition" in result.lower()
    assert "quantum" in result
    assert "LLM" in result


def test_study_hours_default_rate() -> None:
    result = study_hours.invoke({"topics": 5})
    assert "5 topic(s)" in result
    assert "2 hour(s) per topic" in result
    assert "10 hour(s) total" in result
    assert "default estimate" in result.lower()


def test_study_hours_custom_rate() -> None:
    result = study_hours.invoke({"topics": 4, "hours_per_topic": 1.5})
    assert "4 topic(s)" in result
    assert "1.5 hour(s) per topic" in result
    assert "6 hour(s) total" in result


def test_study_hours_rejects_negative_topics() -> None:
    result = study_hours.invoke({"topics": -3})
    assert "invalid input" in result.lower()
    assert "topics" in result.lower()


def test_study_hours_rejects_zero_topics() -> None:
    result = study_hours.invoke({"topics": 0})
    assert "invalid input" in result.lower()


def test_study_hours_rejects_zero_hours_per_topic() -> None:
    result = study_hours.invoke({"topics": 2, "hours_per_topic": 0})
    assert "invalid input" in result.lower()
    assert "hours_per_topic" in result


def test_study_hours_rejects_non_integer_topics() -> None:
    # Layer 1: LangChain's generated args schema rejects the wrong type before
    # the tool function is ever called.
    with pytest.raises(ValidationError):
        study_hours.invoke({"topics": "five"})

    # Layer 2: the function itself also guards its input (defense in depth).
    result = study_hours.func("five")  # type: ignore[arg-type]
    assert "invalid input" in result.lower()
    assert "whole number" in result.lower()
