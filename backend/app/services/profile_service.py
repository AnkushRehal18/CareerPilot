"""
Retrieve and update the current candidate profile.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.resume import CandidateProfile
from app.schemas.profile import (
    CandidateProfileData,
    CandidateProfileOut,
    CandidateProfileUpdate,
)
from app.services.profile_persistence import (
    apply_profile_data,
    row_to_profile_data,
    row_to_profile_out,
)


def get_current_profile(db: Session) -> CandidateProfileOut | None:
    row = (
        db.query(CandidateProfile)
        .order_by(CandidateProfile.id.desc())
        .first()
    )
    if row is None:
        return None
    return row_to_profile_out(row)


def update_current_profile(
    db: Session,
    updates: CandidateProfileUpdate,
) -> CandidateProfileOut | None:
    row = (
        db.query(CandidateProfile)
        .order_by(CandidateProfile.id.desc())
        .first()
    )
    if row is None:
        return None

    current = row_to_profile_data(row)
    patch = updates.model_dump(exclude_unset=True)
    # Re-validate after merge so nested list items (employment, education, …)
    # stay as Pydantic models instead of plain dicts from model_dump().
    merged = CandidateProfileData.model_validate(
        {**current.model_dump(), **patch}
    )
    apply_profile_data(row, merged)
    db.commit()
    db.refresh(row)
    return row_to_profile_out(row)
