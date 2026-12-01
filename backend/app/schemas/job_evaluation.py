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


class GeminiJobEvaluationSchema(BaseModel):
    """Structured Gemini output for one candidate ↔ job comparison."""

    match_score: int | float | None = Field(
        default=None,
        description="Overall match 0–100, or null when information is insufficient.",
    )
    match_level: MatchLevel | None = None
    recommendation: Recommendation | None = None
    skill_compatibility: Compatibility = "Unknown"
    experience_compatibility: Compatibility = "Unknown"
    role_relevance: Compatibility = "Unknown"
    matched_skills: list[str] = Field(default_factory=list)
    missing_required_skills: list[str] = Field(default_factory=list)
    missing_preferred_skills: list[str] = Field(default_factory=list)
    transferable_skills: list[str] = Field(default_factory=list)
    relevant_experience: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    explanation: str = ""
    sufficient_information: bool = Field(
        default=True,
        description="False when the job posting lacks enough detail to score fairly.",
    )


def gemini_job_evaluation_json_schema() -> dict[str, Any]:
    schema = GeminiJobEvaluationSchema.model_json_schema()
    return scrub_json_schema(schema)
