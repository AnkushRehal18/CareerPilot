"""Tier 4: optional Playwright rendering for JS-heavy job pages.

Disabled by default. Does not bypass CAPTCHA, auth, or anti-bot systems.
Requires the optional `playwright` package and installed browsers.
"""

from __future__ import annotations

import logging
from typing import Any

from app.services.enrichment.config import enrichment_settings
from app.services.enrichment.types import TierResult

logger = logging.getLogger(__name__)

_browser: Any = None
_playwright: Any = None
_pages_used = 0


def playwright_available() -> bool:
    if not enrichment_settings.playwright_enabled:
        return False
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


def run_tier4_playwright(url: str) -> TierResult:
    """
    Navigate with Playwright and return rendered HTML on TierResult.html.
    Field extraction is left to tier2/tier3 on the returned HTML.
    """
    result = TierResult(tier="tier4_playwright")
    if not enrichment_settings.playwright_enabled:
        result.skipped = True
        result.skip_reason = "Playwright disabled (ENRICHMENT_PLAYWRIGHT_ENABLED)"
        return result
    if not url:
        result.skipped = True
        result.skip_reason = "Missing URL"
        return result

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        result.skipped = True
        result.skip_reason = "playwright package not installed"
        result.error = "Optional dependency missing: pip install playwright && playwright install"
        return result

    global _browser, _playwright, _pages_used
    timeout = enrichment_settings.playwright_timeout_ms
    page = None
    try:
        if _playwright is None:
            _playwright = sync_playwright().start()
            _browser = _playwright.chromium.launch(headless=True)
        assert _browser is not None
        context = _browser.new_context(
            user_agent=(
                "CareerPilotBot/0.1 (+https://localhost; optional enrichment; respectful)"
            )
        )
        page = context.new_page()
        response = page.goto(url, wait_until="domcontentloaded", timeout=timeout)
        if response is not None and response.status >= 400:
            result.error = f"HTTP {response.status}"
            page.close()
            context.close()
            return result
        # Give late JS a short window without waiting forever
        try:
            page.wait_for_load_state("networkidle", timeout=min(timeout, 8000))
        except Exception:
            pass
        html = page.content()
        _pages_used += 1
        result.html = html
        page.close()
        context.close()
        if _pages_used >= enrichment_settings.playwright_max_pages:
            close_playwright()
        return result
    except Exception as exc:
        logger.info("Playwright navigation failed for %s: %s", url, exc)
        result.error = f"Playwright error: {exc}"
        try:
            if page is not None:
                page.close()
        except Exception:
            pass
        return result


def close_playwright() -> None:
    """Release shared browser resources."""
    global _browser, _playwright, _pages_used
    try:
        if _browser is not None:
            _browser.close()
    except Exception:
        pass
    try:
        if _playwright is not None:
            _playwright.stop()
    except Exception:
        pass
    _browser = None
    _playwright = None
    _pages_used = 0
