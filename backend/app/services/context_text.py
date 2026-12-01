"""Shared helpers for bounding free-text fields in match contexts."""

from __future__ import annotations


def truncate_text(
    value: str | None,
    *,
    limit: int,
    truncated_flag: list[bool],
) -> str | None:
    """
    Truncate a string to `limit` characters.

    If truncation occurs, append an explicit marker and set truncated_flag[0]=True.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if limit <= 0 or len(text) <= limit:
        return text
    truncated_flag[0] = True
    keep = max(0, limit - 32)
    return text[:keep].rstrip() + "\n…[truncated for length]"
