"""
Location acceptance / rejection filters (ApplyPilot-inspired).

Remote jobs are always accepted. Non-remote jobs must pass reject/accept rules.
"""

from __future__ import annotations

REMOTE_MARKERS = (
    "remote",
    "anywhere",
    "work from home",
    "wfh",
    "distributed",
)


def is_remote_location(location: str | None) -> bool:
    if not location:
        return False
    loc = location.lower()
    return any(marker in loc for marker in REMOTE_MARKERS)


def location_ok(
    location: str | None,
    accept: list[str],
    reject: list[str],
) -> bool:
    """
    Return True if the job location should be kept.

    - Missing location: keep (let later stages decide)
    - Remote: always keep
    - Match reject pattern: drop
    - If accept list is empty: keep anything not rejected
    - If accept list is set: keep only accept matches
    """
    if not location:
        return True

    loc = location.lower()

    if is_remote_location(location):
        return True

    for pattern in reject:
        if pattern.lower() in loc:
            return False

    if not accept:
        return True

    for pattern in accept:
        if pattern.lower() in loc:
            return True

    return False
