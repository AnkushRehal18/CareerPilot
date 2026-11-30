"""Simple in-process per-domain rate limiting for enrichment fetches."""

from __future__ import annotations

import threading
import time
from urllib.parse import urlparse

_lock = threading.Lock()
_last_request: dict[str, float] = {}


def wait_for_domain(url: str, min_interval_seconds: float) -> None:
    """Block until `min_interval_seconds` have passed since the last hit to this host."""
    if min_interval_seconds <= 0:
        return
    host = (urlparse(url).netloc or "").lower()
    if not host:
        return
    with _lock:
        now = time.monotonic()
        last = _last_request.get(host, 0.0)
        delay = min_interval_seconds - (now - last)
        if delay > 0:
            time.sleep(delay)
        _last_request[host] = time.monotonic()
