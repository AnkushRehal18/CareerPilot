"""
Gemini-backed single job evaluation against a candidate context.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any

from pydantic import ValidationError

from app.schemas.job_evaluation import (
    GeminiJobEvaluationSchema,
    gemini_job_evaluation_json_schema,
)
from app.services.gemini_client import (
    GeminiClientError,
    build_genai_client,
    build_httpx_client,
    map_api_error,
    require_api_key,
    sanitize_error_text,
)
from app.utils.config import settings

logger = logging.getLogger(__name__)

PROMPT_VERSION = settings.JOB_MATCH_PROMPT_VERSION

SYSTEM_INSTRUCTION = """You are a careful job-matching evaluator for CareerPilot.

Compare ONE candidate profile context against ONE job posting context.

Rules:
- Never invent candidate skills, experience, education, projects, or titles.
- Distinguish skills the candidate explicitly demonstrated from transferable/inferred skills.
- Do not treat a skill that appears only in the job text as a candidate skill.
- Distinguish required skills from preferred skills when the job provides that split.
- Use employment responsibilities and project work, not titles alone.
- Judge experience ranges and overqualification honestly.
- Do not assume the candidate's listed location is a preferred work location.
- Do not penalize the candidate for information the job posting does not provide.
- If the job posting is too thin to judge fairly, set sufficient_information=false,
  match_score=null, match_level=null, and explain what is missing.
- Base match_score (0–100) on the full comparison, not keyword counting.
- Return only structured data matching the supplied schema.
"""

USER_PROMPT_TEMPLATE = """Evaluate how well this candidate matches this job.

Return JSON for the schema. Be specific in strengths, concerns, and explanation.

=== CANDIDATE CONTEXT ===
{candidate_json}

=== JOB CONTEXT ===
{job_json}
"""


def fingerprint_inputs(
    *,
    candidate_context: dict[str, Any],
    job_context: dict[str, Any],
    model_name: str,
    prompt_version: str,
) -> str:
    payload = {
        "candidate": candidate_context,
        "job": job_context,
        "model": model_name,
        "prompt_version": prompt_version,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_evaluation_output(raw_text: str | None) -> GeminiJobEvaluationSchema:
    text = (raw_text or "").strip()
    if not text:
        raise GeminiClientError(
            "Gemini returned an empty evaluation response.",
            code="empty_response",
            retryable=True,
        )
    try:
        return GeminiJobEvaluationSchema.model_validate_json(text)
    except ValidationError:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            try:
                return GeminiJobEvaluationSchema.model_validate_json(
                    text[start : end + 1]
                )
            except ValidationError as nested:
                raise GeminiClientError(
                    "Gemini evaluation failed schema validation.",
                    code="schema_validation",
                    retryable=False,
                ) from nested
        raise GeminiClientError(
            "Gemini evaluation failed schema validation.",
            code="schema_validation",
            retryable=False,
        )
    except Exception as exc:
        raise GeminiClientError(
            "Gemini returned invalid evaluation JSON.",
            code="invalid_json",
            retryable=False,
        ) from exc


def level_for_score(score: float) -> str:
    """Deterministic level bands aligned with the API contract."""
    if score >= 80:
        return "Excellent"
    if score >= 65:
        return "Good"
    if score >= 50:
        return "Moderate"
    return "Low"


def recommendation_for_score(score: float) -> str:
    """Deterministic recommendation bands consistent with the score."""
    if score >= 80:
        return "Strong Match"
    if score >= 50:
        return "Potential Match"
    return "Weak Match"


def _normalize_evaluation(
    evaluation: GeminiJobEvaluationSchema,
) -> GeminiJobEvaluationSchema:
    """
    Normalize Gemini output without a second weighted scoring formula.

    - Invalid / non-numeric scores become insufficient (null), not 0.
    - Valid scores are clamped to 0–100.
    - match_level and recommendation are forced consistent with the score.
    """
    data = evaluation.model_dump()
    if not evaluation.sufficient_information:
        data["match_score"] = None
        data["match_level"] = None
        data["recommendation"] = "Weak Match"
        return GeminiJobEvaluationSchema.model_validate(data)

    score = evaluation.match_score
    if score is None:
        data["sufficient_information"] = False
        data["match_level"] = None
        data["recommendation"] = "Weak Match"
        return GeminiJobEvaluationSchema.model_validate(data)

    try:
        score_f = float(score)
    except (TypeError, ValueError):
        data["match_score"] = None
        data["match_level"] = None
        data["sufficient_information"] = False
        data["recommendation"] = "Weak Match"
        data["explanation"] = (
            (data.get("explanation") or "")
            + " Invalid match_score from model; treated as insufficient information."
        ).strip()
        return GeminiJobEvaluationSchema.model_validate(data)

    if score_f != score_f:  # NaN
        data["match_score"] = None
        data["match_level"] = None
        data["sufficient_information"] = False
        data["recommendation"] = "Weak Match"
        return GeminiJobEvaluationSchema.model_validate(data)

    score_f = max(0.0, min(100.0, score_f))
    data["match_score"] = round(score_f, 1)
    data["match_level"] = level_for_score(score_f)
    data["recommendation"] = recommendation_for_score(score_f)
    return GeminiJobEvaluationSchema.model_validate(data)


def evaluate_candidate_job(
    *,
    candidate_context: dict[str, Any],
    job_context: dict[str, Any],
) -> GeminiJobEvaluationSchema:
    """
    Call Gemini Interactions API once for this pair.

    Raises GeminiClientError on failure after retries.
    """
    api_key = require_api_key()
    model_name = (settings.GEMINI_MODEL or "").strip()
    if not model_name:
        raise GeminiClientError(
            "GEMINI_MODEL is not configured.",
            code="missing_model",
            retryable=False,
        )

    prompt = USER_PROMPT_TEMPLATE.format(
        candidate_json=json.dumps(candidate_context, ensure_ascii=False, indent=2),
        job_json=json.dumps(job_context, ensure_ascii=False, indent=2),
    )

    max_attempts = max(1, settings.GEMINI_MAX_RETRIES + 1)
    httpx_client = build_httpx_client()
    started = time.monotonic()
    last_error: GeminiClientError | None = None

    try:
        from google.genai.interactions import TextResponseFormat

        client = build_genai_client(api_key, httpx_client=httpx_client)
        timeout_s = max(1.0, settings.GEMINI_TIMEOUT_MS / 1000.0)

        for attempt in range(max_attempts):
            attempt_started = time.monotonic()
            logger.info(
                "Gemini job evaluation attempt %s/%s model=%s prompt=%s",
                attempt + 1,
                max_attempts,
                model_name,
                PROMPT_VERSION,
            )
            try:
                interaction = client.interactions.create(
                    model=model_name,
                    input=prompt,
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_format=TextResponseFormat(
                        type="text",
                        mime_type="application/json",
                        schema_=gemini_job_evaluation_json_schema(),
                    ),
                    store=False,
                    timeout=timeout_s,
                )
                output_text = getattr(interaction, "output_text", None)
                parsed = _normalize_evaluation(_parse_evaluation_output(output_text))
                logger.info(
                    "Gemini job evaluation succeeded in %.1fs "
                    "(attempt=%s score=%s sufficient=%s)",
                    time.monotonic() - attempt_started,
                    attempt + 1,
                    parsed.match_score,
                    parsed.sufficient_information,
                )
                return parsed
            except GeminiClientError as exc:
                last_error = exc
                logger.warning(
                    "Gemini job evaluation attempt %s/%s failed code=%s retryable=%s detail=%s",
                    attempt + 1,
                    max_attempts,
                    exc.code,
                    exc.retryable,
                    sanitize_error_text(str(exc), api_key=api_key),
                )
                if not exc.retryable or attempt >= max_attempts - 1:
                    raise
                time.sleep(min(2**attempt, 8))
            except Exception as exc:
                mapped = map_api_error(exc)
                last_error = mapped
                logger.exception(
                    "Gemini job evaluation attempt %s/%s failed mapped=%s",
                    attempt + 1,
                    max_attempts,
                    mapped.code,
                )
                if not mapped.retryable or attempt >= max_attempts - 1:
                    raise mapped from exc
                time.sleep(min(2**attempt, 8))

        raise last_error or GeminiClientError(
            "Gemini job evaluation failed.",
            code="gemini_error",
        )
    finally:
        try:
            httpx_client.close()
        except Exception:  # pragma: no cover
            logger.debug("httpx close failed", exc_info=True)
        logger.info(
            "Gemini job evaluation finished in %.1fs",
            time.monotonic() - started,
        )
