"""Tier 5: provider-independent AI extraction (disabled by default).

Never invents salary/experience/qualifications. Returns nulls when unsupported.
Does not require API keys unless ENRICHMENT_AI_ENABLED is explicitly set and a
provider + key are configured.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.services.enrichment.config import enrichment_settings
from app.services.enrichment.types import (
    SOURCE_CONFIDENCE,
    ExtractionSource,
    FieldProvenance,
    FieldStatus,
    TierResult,
)

logger = logging.getLogger(__name__)


class AIEvidenceField(BaseModel):
    value: Any = None
    evidence: str | None = None


class AIExtractionResult(BaseModel):
    """Validated AI output — all fields optional/nullable."""

    skills: str | None = None
    required_skills: str | None = None
    preferred_skills: str | None = None
    salary: str | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    experience_min: float | None = None
    experience_max: float | None = None
    education: str | None = None
    qualifications: str | None = None
    employment_type: str | None = None
    workplace_type: str | None = None
    responsibilities: str | None = None
    evidence: dict[str, str] = Field(default_factory=dict)


def run_tier5_ai(
    *,
    title: str,
    company: str,
    location: str | None,
    description: str | None,
    existing_fields: dict[str, Any],
) -> TierResult:
    result = TierResult(tier="tier5_ai")
    if not enrichment_settings.ai_enabled:
        result.skipped = True
        result.skip_reason = "AI extraction disabled (ENRICHMENT_AI_ENABLED)"
        return result
    if not description or not description.strip():
        result.skipped = True
        result.skip_reason = "No description for AI extraction"
        return result

    provider = enrichment_settings.ai_provider
    if not provider:
        result.skipped = True
        result.skip_reason = "ENRICHMENT_AI_PROVIDER not set"
        return result

    api_key = os.getenv(enrichment_settings.ai_api_key_env, "").strip()
    if not api_key and provider not in {"offline", "stub", "none"}:
        result.skipped = True
        result.skip_reason = (
            f"AI API key missing (${enrichment_settings.ai_api_key_env}); "
            "refusing to call a paid/remote provider"
        )
        return result

    prompt_payload = {
        "title": title,
        "company": company,
        "location": location,
        "description": description[:20000],
        "existing_fields": existing_fields,
        "instructions": (
            "Extract only facts supported by the description. "
            "Return null for unknown fields. Never invent salary or experience. "
            "Respond with a single JSON object matching the schema."
        ),
    }

    try:
        raw = _call_provider(provider, api_key, prompt_payload)
        parsed = _parse_ai_json(raw)
        model = AIExtractionResult.model_validate(parsed)
    except ValidationError as exc:
        result.error = f"AI output failed schema validation: {exc}"
        return result
    except Exception as exc:
        result.error = f"AI provider error: {exc}"
        logger.info("AI enrichment failed: %s", exc)
        return result

    conf = SOURCE_CONFIDENCE[ExtractionSource.AI.value]
    for name in (
        "skills",
        "required_skills",
        "preferred_skills",
        "salary",
        "salary_min",
        "salary_max",
        "salary_currency",
        "salary_period",
        "experience_min",
        "experience_max",
        "education",
        "qualifications",
        "employment_type",
        "workplace_type",
        "responsibilities",
    ):
        value = getattr(model, name)
        if value is None or value == "":
            continue
        result.fields[name] = FieldProvenance(
            field=name,
            value=value,
            source=ExtractionSource.AI.value,
            status=FieldStatus.EXTRACTED.value,
            evidence=model.evidence.get(name),
            confidence=conf,
        )
    return result


def _call_provider(provider: str, api_key: str, payload: dict[str, Any]) -> str:
    """Dispatch to a configured provider. Stub/offline returns empty extraction."""
    if provider in {"stub", "offline", "none"}:
        # Deterministic no-op for tests — does not invent data
        return "{}"

    if provider in {"openai", "openai_compatible"}:
        return _call_openai_compatible(api_key, payload)

    raise RuntimeError(
        f"Unsupported ENRICHMENT_AI_PROVIDER={provider!r}. "
        "Use stub/offline or openai_compatible after approval."
    )


def _call_openai_compatible(api_key: str, payload: dict[str, Any]) -> str:
    """Minimal OpenAI-compatible chat completions call via httpx."""
    import httpx

    base = os.getenv("ENRICHMENT_AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = enrichment_settings.ai_model or "gpt-4o-mini"
    body = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You extract structured job fields from text. "
                    "Never invent facts. Unknown fields must be null. "
                    "Return JSON only."
                ),
            },
            {"role": "user", "content": json.dumps(payload)},
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=60.0) as client:
        response = client.post(f"{base}/chat/completions", headers=headers, json=body)
        response.raise_for_status()
        data = response.json()
    return data["choices"][0]["message"]["content"]


def _parse_ai_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("AI response did not contain JSON object")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("AI JSON root must be an object")
    return data
