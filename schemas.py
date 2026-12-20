"""Pydantic schemas for structured study plan output."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class StudySession(BaseModel):
    """A single study session in a study plan."""

    day: int = Field(ge=1, description="Day number within the plan (starting at 1).")
    topic: str = Field(min_length=1, description="The topic to study in this session.")
    hours: float = Field(gt=0, description="Number of hours for this session.")
    activity: str = Field(min_length=1, description="What the student should do during the session.")


class StudyPlan(BaseModel):
    """A structured, multi-day study plan for a student."""

    student_name: str | None = Field(
        default=None,
        description="The student's name, if known from context.",
    )
    subject: str = Field(min_length=1, description="The subject or course being studied.")
    total_hours: float = Field(gt=0, description="Total planned study hours.")
    duration_days: int = Field(gt=0, description="Number of days the plan covers.")
    sessions: list[StudySession] = Field(
        min_length=1,
        description="The list of study sessions that make up the plan.",
    )
    tips: list[str] = Field(
        min_length=1,
        description="Practical study tips for the student.",
    )

    @model_validator(mode="after")
    def validate_plan_consistency(self) -> "StudyPlan":
        """Ensure the plan's sessions are consistent with its totals and duration."""
        if not self.sessions:
            raise ValueError("A study plan must include at least one session.")

        session_hours = sum(session.hours for session in self.sessions)
        # Allow a small floating-point tolerance.
        if abs(session_hours - self.total_hours) > 0.01:
            raise ValueError(
                f"Session hours ({session_hours:.2f}) must sum to total_hours ({self.total_hours:.2f})."
            )

        max_day = max(session.day for session in self.sessions)
        if max_day > self.duration_days:
            raise ValueError(
                f"Session day {max_day} exceeds duration_days ({self.duration_days})."
            )

        for index, tip in enumerate(self.tips, start=1):
            if not tip.strip():
                raise ValueError(f"Tip {index} must not be empty.")

        return self
