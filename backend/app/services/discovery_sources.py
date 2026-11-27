"""
Supported discovery source registry for CareerPilot.

JobSpy board names come from the JobSpy connector.
Workday is registered separately when employers.yaml has enabled employers.
"""

from __future__ import annotations

from app.connectors.jobspy_connector import get_supported_sources as get_jobspy_sources
from app.utils.employers_config import get_enabled_employers


def get_discovery_sources() -> list[str]:
    """All sources the discover endpoint may accept."""
    sources = list(get_jobspy_sources())
    if get_enabled_employers():
        if "workday" not in sources:
            sources.append("workday")
    return sources


def is_jobspy_source(name: str) -> bool:
    return name.strip().lower() in set(get_jobspy_sources())


def is_workday_source(name: str) -> bool:
    return name.strip().lower() == "workday"
