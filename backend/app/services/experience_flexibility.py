"""
Experience flexibility helpers for job matching context (not a scoring engine).

Policy: candidates may still be recommended for roles whose stated minimum
experience is up to EXPERIENCE_FLEXIBILITY_YEARS above their professional years,
when skills and responsibilities align. Python only prepares guidance for Gemini.
"""

from __future__ import annotations

import re
from typing import Any

# How many years above the candidate's experience remain eligible for
# recommendation when skills/responsibilities align.
EXPERIENCE_FLEXIBILITY_YEARS = 2

_RANGE = re.compile(
    r"(?P<min>\d+(?:\.\d+)?)\s*[-–—to]+\s*(?P<max>\d+(?:\.\d+)?)\s*\+?\s*years?",
    re.IGNORECASE,
)
_MIN_PLUS = re.compile(
    r"(?P<min>\d+(?:\.\d+)?)\s*\+\s*years?",
    re.IGNORECASE,
)
_MIN_OF = re.compile(
    r"(?:at\s+least|minimum|min\.?)\s*(?P<min>\d+(?:\.\d+)?)\s*\+?\s*years?",
    re.IGNORECASE,
)
_EXPERIENCE_LINE = re.compile(
    r"(?:experience|yoe|yrs?)[^\n]{0,40}?(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def parse_years(value: Any) -> float | None:
    if value is None or value == "unavailable":
        return None
    try:
        years = float(value)
    except (TypeError, ValueError):
        return None
    if years != years or years < 0 or years > 60:
        return None
    return years


def extract_experience_hint_from_text(text: str | None) -> dict[str, Any] | None:
    """
    Conservatively extract min/max years from job description text.

    Returns None when no clear numeric experience requirement is found.
    Does not invent requirements.
    """
    if not text:
        return None
    sample = text[:4000]

    match = _RANGE.search(sample)
    if match:
        low = parse_years(match.group("min"))
        high = parse_years(match.group("max"))
        if low is not None and high is not None and high >= low:
            return {
                "minimum_years": low,
                "maximum_years": high,
                "source": "job_description_text",
            }

    match = _MIN_PLUS.search(sample) or _MIN_OF.search(sample)
    if match:
        low = parse_years(match.group("min"))
        if low is not None:
            return {
                "minimum_years": low,
                "maximum_years": "unavailable",
                "source": "job_description_text",
            }

    # Fallback: "Experience: 3 Years" style single number near the word experience
    for line in sample.splitlines()[:40]:
        if "experience" not in line.lower():
            continue
        nums = re.findall(r"\d+(?:\.\d+)?", line)
        if len(nums) == 1 and re.search(r"year", line, re.I):
            low = parse_years(nums[0])
            if low is not None:
                return {
                    "minimum_years": low,
                    "maximum_years": "unavailable",
                    "source": "job_description_text",
                }
        if len(nums) >= 2 and re.search(r"year", line, re.I):
            low = parse_years(nums[0])
            high = parse_years(nums[1])
            if low is not None and high is not None and high >= low:
                return {
                    "minimum_years": low,
                    "maximum_years": high,
                    "source": "job_description_text",
                }
    return None


def classify_experience_flexibility(
    *,
    candidate_years: float | None,
    job_minimum_years: float | None,
    flexibility_years: int = EXPERIENCE_FLEXIBILITY_YEARS,
) -> dict[str, Any]:
    """
    Classify how the job's stated minimum relates to the candidate under the
    +N year flexibility rule. Does not produce a match score.
    """
    if candidate_years is None and job_minimum_years is None:
        return {
            "status": "unknown",
            "candidate_years": None,
            "job_minimum_years": None,
            "years_short": None,
            "within_flexibility": None,
            "guidance": (
                "Neither candidate years nor job minimum experience are known. "
                "Do not invent an experience requirement. Evaluate skills and "
                "responsibilities only."
            ),
        }

    if job_minimum_years is None:
        return {
            "status": "job_experience_not_stated",
            "candidate_years": candidate_years,
            "job_minimum_years": None,
            "years_short": None,
            "within_flexibility": None,
            "guidance": (
                "Job does not state a clear experience minimum. Do not invent one. "
                "Evaluate professional responsibilities, technical evidence, and "
                "seniority signals from the posting."
            ),
        }

    if candidate_years is None:
        return {
            "status": "candidate_years_unknown",
            "candidate_years": None,
            "job_minimum_years": job_minimum_years,
            "years_short": None,
            "within_flexibility": None,
            "guidance": (
                "Candidate total_experience_years is unavailable. Infer tenure only "
                "from employment dates when present; otherwise judge role fit from "
                "responsibilities and evidenced skills without inventing years."
            ),
        }

    short = round(job_minimum_years - candidate_years, 2)
    if short <= 0:
        status = "meets_or_exceeds_minimum"
        within = True
        guidance = (
            f"Candidate reports {candidate_years} years; job minimum is "
            f"{job_minimum_years}. Experience years are compatible. Still judge "
            "responsibilities, skills, and seniority."
        )
    elif short <= flexibility_years:
        status = "within_flexibility"
        within = True
        guidance = (
            f"Candidate reports {candidate_years} years; job minimum is "
            f"{job_minimum_years} ({short} years above candidate). This is within "
            f"the {flexibility_years}-year flexibility window — eligible for "
            "recommendation if professional responsibilities and evidenced technical "
            "skills align. Not an automatic match."
        )
    elif short <= flexibility_years + 1:
        status = "slightly_beyond_flexibility"
        within = False
        guidance = (
            f"Candidate reports {candidate_years} years; job minimum is "
            f"{job_minimum_years} ({short} years above). Beyond the "
            f"{flexibility_years}-year flexibility window — lower priority unless "
            "responsibilities align unusually well; prefer Weak / Skip when the role "
            "is clearly more senior."
        )
    else:
        status = "well_beyond_flexibility"
        within = False
        guidance = (
            f"Candidate reports {candidate_years} years; job minimum is "
            f"{job_minimum_years} ({short} years above). Well beyond the "
            f"{flexibility_years}-year flexibility window — generally Skip / Weak "
            "Match, especially with leadership or staff/director seniority."
        )

    return {
        "status": status,
        "candidate_years": candidate_years,
        "job_minimum_years": job_minimum_years,
        "years_short": short if short > 0 else 0.0,
        "within_flexibility": within,
        "flexibility_years": flexibility_years,
        "guidance": guidance,
    }
