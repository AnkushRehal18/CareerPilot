"""
Pydantic schemas for Gemini job-match evaluation.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.services.gemini_client import scrub_json_schema

Compatibility = Literal["Strong", "Good", "Partial", "Weak", "Unknown"]
MatchLevel = Literal["Excellent", "Good", "Moderate", "Low"]
Recommendation = Literal["Strong Match", "Potential Match", "Weak Match"]
ApplicationAdvice = Literal["Apply", "Consider applying", "Skip"]


class GeminiJobEvaluationSchema(BaseModel):
    """Structured Gemini output for one candidate ↔ job comparison."""

    match_score: int | float | None = Field(
        default=None,
        description="Overall match 0–100, or null when information is insufficient.",
    )
    match_level: MatchLevel | None = None
    recommendation: Recommendation | None = None
    application_advice: ApplicationAdvice | None = Field(
        default=None,
        description="Apply, Consider applying, or Skip — must align with score.",
    )
    skill_compatibility: Compatibility = "Unknown"
    experience_compatibility: Compatibility = "Unknown"
    role_relevance: Compatibility = "Unknown"
    matched_skills: list[str] = Field(
        default_factory=list,
        description="Skills evidenced by professional work that match the job.",
    )
    missing_required_skills: list[str] = Field(default_factory=list)
    missing_preferred_skills: list[str] = Field(default_factory=list)
    transferable_skills: list[str] = Field(default_factory=list)
    relevant_experience: list[str] = Field(
        default_factory=list,
        description="Concrete professional experiences relevant to this job.",
    )
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    experience_flexibility_assessment: str = Field(
        default="",
        description=(
            "Whether the job's experience requirement is within the +2 year "
            "flexibility window, and how that affected the judgment."
        ),
    )
    explanation: str = Field(
        default="",
        description=(
            "Evidence-based explanation: why it matches, relevant experience, "
            "skills, experience flexibility, gaps, and apply advice."
        ),
    )
    sufficient_information: bool = Field(
        default=True,
        description="False when the job posting lacks enough detail to score fairly.",
    )


def gemini_job_evaluation_json_schema() -> dict[str, Any]:
    schema = GeminiJobEvaluationSchema.model_json_schema()
    return scrub_json_schema(schema)
