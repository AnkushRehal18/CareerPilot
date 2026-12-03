"""
Request-scoped location acceptance for job discovery.

Rules are built from the *requested* search city (plus explicit aliases),
not from a global multi-city allowlist. Bare country tokens like "India"
are never treated as a city match.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

REMOTE_MARKERS = (
    "remote",
    "anywhere",
    "work from home",
    "wfh",
    "distributed",
    "telecommute",
    "workfromhome",
)

# Tokens that describe geography too broadly to count as a city match.
COUNTRY_OR_REGION_ONLY = frozenset(
    {
        "india",
        "bharat",
        "in",
        "asia",
        "south",
        "north",
        "east",
        "west",
        "central",
        "worldwide",
        "global",
        "nation",
        "national",
        "country",
    }
)

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class LocationPolicy:
    """Acceptance policy for one discovery location entry."""

    requested_location: str
    remote_requested: bool
    accept_phrases: frozenset[str] = field(default_factory=frozenset)
    reject_phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class LocationDecision:
    accepted: bool
    reason: str  # accept | reject_missing_location | reject_remote | reject_wrong_location | reject_unrecognized


def normalize_location_text(value: str | None) -> str:
    """Lowercase, strip accents, replace punctuation with spaces, collapse space."""
    if not value:
        return ""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().strip()
    text = _NON_ALNUM.sub(" ", text)
    text = _WHITESPACE.sub(" ", text).strip()
    return text


def location_tokens(value: str | None) -> list[str]:
    normalized = normalize_location_text(value)
    if not normalized:
        return []
    return [tok for tok in normalized.split(" ") if tok]


def is_remote_location(location: str | None, *, is_remote_flag: bool = False) -> bool:
    if is_remote_flag:
        return True
    if not location:
        return False
    normalized = normalize_location_text(location)
    if not normalized:
        return False
    if any(marker in normalized for marker in REMOTE_MARKERS):
        return True
    return False


def primary_city_key(requested_location: str) -> str:
    """
    Extract the primary city key from a request string.

    "Mohali, Punjab, India" -> "mohali"
    "Remote" -> "remote"
    """
    raw = (requested_location or "").strip()
    if not raw:
        return ""
    first = raw.split(",")[0].strip()
    return normalize_location_text(first)


def build_location_policy(
    requested_location: str,
    *,
    remote_requested: bool | None = None,
    aliases_config: dict[str, list[str]] | None = None,
    reject_phrases: list[str] | None = None,
) -> LocationPolicy:
    """
    Build a request-scoped policy for one search location.

    ``aliases_config`` maps normalized city keys to display/alias strings, e.g.
    ``{"mohali": ["Mohali", "SAS Nagar", "Sahibzada Ajit Singh Nagar"]}``.
    """
    requested = (requested_location or "").strip() or "Unknown"
    remote_flag = (
        bool(remote_requested)
        if remote_requested is not None
        else "remote" in requested.lower()
    )

    city_key = primary_city_key(requested)
    phrases: set[str] = set()

    if city_key and city_key not in {"remote"} and city_key not in COUNTRY_OR_REGION_ONLY:
        phrases.add(city_key)

    aliases = aliases_config or {}
    for alias in aliases.get(city_key, []):
        normalized_alias = normalize_location_text(alias)
        if normalized_alias and normalized_alias not in COUNTRY_OR_REGION_ONLY:
            phrases.add(normalized_alias)

    # Also accept exact multi-segment city if user typed a mapped alias as first segment.
    for key, alias_list in aliases.items():
        for alias in alias_list:
            if normalize_location_text(alias) == city_key:
                phrases.add(key)
                for other in alias_list:
                    normalized_other = normalize_location_text(other)
                    if normalized_other and normalized_other not in COUNTRY_OR_REGION_ONLY:
                        phrases.add(normalized_other)

    reject = tuple(
        normalize_location_text(p) for p in (reject_phrases or []) if normalize_location_text(p)
    )

    return LocationPolicy(
        requested_location=requested,
        remote_requested=remote_flag,
        accept_phrases=frozenset(phrases),
        reject_phrases=reject,
    )


def _phrase_in_location(phrase: str, normalized_location: str) -> bool:
    """True when ``phrase`` appears as a whole-word/phrase match (not a loose substring)."""
    if not phrase or not normalized_location:
        return False
    pattern = r"(?:^|\s)" + re.escape(phrase) + r"(?:$|\s)"
    return re.search(pattern, f" {normalized_location} ") is not None


def _has_accepted_city(normalized_location: str, policy: LocationPolicy) -> bool:
    if not policy.accept_phrases:
        return False
    # Prefer longer phrases first so "sas nagar" wins over accidental short tokens.
    for phrase in sorted(policy.accept_phrases, key=len, reverse=True):
        if _phrase_in_location(phrase, normalized_location):
            return True
    return False


def _is_country_only_location(normalized_location: str) -> bool:
    tokens = [t for t in normalized_location.split(" ") if t]
    if not tokens:
        return True
    return all(tok in COUNTRY_OR_REGION_ONLY for tok in tokens)


def evaluate_job_location(
    location: str | None,
    policy: LocationPolicy,
    *,
    is_remote_flag: bool = False,
) -> LocationDecision:
    """
    Decide whether a scraped job may be persisted for this search policy.

    City search (remote_requested=False):
      - missing/blank -> reject_missing_location
      - remote-only (no accepted city) -> reject_remote
      - hybrid with accepted city -> accept
      - accepted city present -> accept
      - otherwise -> reject_wrong_location / reject_unrecognized

    Remote search (remote_requested=True):
      - remote marker/flag -> accept
      - otherwise -> reject_wrong_location (onsite-only for a remote search)
    """
    normalized = normalize_location_text(location)
    remote = is_remote_location(location, is_remote_flag=is_remote_flag)

    if policy.remote_requested:
        if remote:
            return LocationDecision(True, "accept")
        if not normalized:
            return LocationDecision(False, "reject_missing_location")
        return LocationDecision(False, "reject_wrong_location")

    # City-only / non-remote search
    if not normalized:
        return LocationDecision(False, "reject_missing_location")

    for reject_phrase in policy.reject_phrases:
        if _phrase_in_location(reject_phrase, normalized):
            # Overseas hard-reject; still classify as wrong location.
            return LocationDecision(False, "reject_wrong_location")

    city_match = _has_accepted_city(normalized, policy)

    if remote and not city_match:
        return LocationDecision(False, "reject_remote")

    if city_match:
        return LocationDecision(True, "accept")

    if _is_country_only_location(normalized):
        return LocationDecision(False, "reject_unrecognized")

    if remote:
        return LocationDecision(False, "reject_remote")

    return LocationDecision(False, "reject_wrong_location")


def location_ok(
    location: str | None,
    accept: list[str],
    reject: list[str],
) -> bool:
    """
    Legacy helper kept for older call sites/tests.

    Prefer ``evaluate_job_location`` with a request-scoped ``LocationPolicy``.
    This wrapper treats ``accept`` as phrase allowlist and always keeps remotes /
    missing locations — which is intentionally *not* used by discovery anymore.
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
