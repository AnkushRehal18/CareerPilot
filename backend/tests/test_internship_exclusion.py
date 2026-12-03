"""Offline tests: internship roles are excluded from recommendations."""

from __future__ import annotations

from types import SimpleNamespace

from app.services.job_context_service import is_internship_role


def _job(**kwargs):
    defaults = {
        "title": "Software Engineer",
        "job_type": None,
        "employment_type": None,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_internship_title_is_detected():
    assert is_internship_role(_job(title="Software Engineer Intern"))
    assert is_internship_role(_job(title="MERN Stack Intern | Local Preferred"))
    assert is_internship_role(_job(title="Data Validation Intern"))
    assert is_internship_role(_job(title="Summer Internship - Backend"))
    assert is_internship_role(_job(title="Graduate Software Trainee"))


def test_regular_roles_are_not_internships():
    assert not is_internship_role(_job(title="Software Engineer"))
    assert not is_internship_role(_job(title="Data Scientist"))
    assert not is_internship_role(_job(title="QA Automation Engineer"))
    assert not is_internship_role(
        _job(title="Internal Tools Engineer")
    )  # "Internal" ≠ intern


def test_employment_type_internship_is_detected():
    assert is_internship_role(
        _job(title="Developer", employment_type="internship")
    )
    assert is_internship_role(_job(title="Developer", job_type="Intern"))
