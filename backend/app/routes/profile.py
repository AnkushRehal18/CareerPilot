"""
Candidate profile retrieve / update API.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.schemas.profile import CandidateProfileOut, CandidateProfileUpdate
from app.services import profile_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/profile", tags=["Profile"])


@router.get("", response_model=CandidateProfileOut)
def get_profile(db: Session = Depends(get_db)) -> CandidateProfileOut:
    """Retrieve the current candidate profile."""
    profile = profile_service.get_current_profile(db)
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="No candidate profile found. Upload a resume first.",
        )
    return profile


@router.put("", response_model=CandidateProfileOut)
def update_profile(
    body: CandidateProfileUpdate,
    db: Session = Depends(get_db),
) -> CandidateProfileOut:
    """Update or correct extracted profile fields."""
    profile = profile_service.update_current_profile(db, body)
    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="No candidate profile found. Upload a resume first.",
        )
    logger.info("PUT /api/profile id=%s", profile.id)
    return profile
