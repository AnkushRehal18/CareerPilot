"""
Pydantic schemas for resume upload and candidate profile APIs.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ExtractedValue(BaseModel):
    """A value with optional source-text evidence for later review."""

    value: Any = None
    evidence: str | None = None


class EmploymentEntry(BaseModel):
    job_title: str | None = None
    company: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    evidence: str | None = None


class EducationEntry(BaseModel):
    degree: str | None = None
    institution: str | None = None
    field_of_study: str | None = None
    graduation_year: str | None = None
    marks: str | None = None
    evidence: str | None = None


class ProjectEntry(BaseModel):
    name: str | None = None
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    evidence: str | None = None


class CertificationEntry(BaseModel):
    name: str | None = None
    issuing_organization: str | None = None
    date: str | None = None
    evidence: str | None = None


class SkillsBucket(BaseModel):
    technical_skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    databases: list[str] = Field(default_factory=list)
    tools_and_platforms: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)


class CandidateProfileData(BaseModel):
    """Structured candidate information extracted from a resume."""

    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None

    professional_summary: str | None = None
    total_experience_years: float | None = None
    current_job_title: str | None = None
    previous_job_titles: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    employment_history: list[EmploymentEntry] = Field(default_factory=list)

    skills: SkillsBucket = Field(default_factory=SkillsBucket)

    education: list[EducationEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)

    # Field name -> short source snippet(s)
    evidence: dict[str, str] = Field(default_factory=dict)


class CandidateProfileUpdate(BaseModel):
    """Partial update for correcting extracted profile fields."""

    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    professional_summary: str | None = None
    total_experience_years: float | None = None
    current_job_title: str | None = None
    previous_job_titles: list[str] | None = None
    companies: list[str] | None = None
    employment_history: list[EmploymentEntry] | None = None
    skills: SkillsBucket | None = None
    education: list[EducationEntry] | None = None
    projects: list[ProjectEntry] | None = None
    certifications: list[CertificationEntry] | None = None
    evidence: dict[str, str] | None = None


class CandidateProfileOut(CandidateProfileData):
    id: int
    resume_id: int | None = None
    created_at: datetime
    updated_at: datetime


class ResumeUploadResponse(BaseModel):
    resume_id: int
    original_filename: str
    file_type: str
    size_bytes: int
    extraction_status: str
    extraction_error: str | None = None
    profile: CandidateProfileOut | None = None
    message: str


class ResumeStatusOut(BaseModel):
    resume_id: int | None = None
    original_filename: str | None = None
    file_type: str | None = None
    size_bytes: int | None = None
    extraction_status: str | None = None
    extraction_error: str | None = None
    has_extracted_text: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    message: str | None = None
