"""
Orchestrate AI job recommendations: context prep, cache, Gemini eval, ranking.

Selection spans the full eligible catalog (successful cache hits do not block
older never-evaluated jobs). Failed rows are retryable with backoff.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.job_evaluation import AiJobEvaluation
from app.models.resume import CandidateProfile
from app.schemas.job import FactorBreakdown
from app.schemas.job_evaluation import GeminiJobEvaluationSchema
from app.schemas.profile import CandidateProfileData
from app.services.ai_job_evaluation_service import (
    PROMPT_VERSION,
    evaluate_candidate_job,
    fingerprint_inputs,
)
from app.services.candidate_context_service import build_candidate_context
from app.services.gemini_client import GeminiClientError, sanitize_error_text
from app.services.job_context_service import (
    attach_experience_flexibility,
    build_job_context,
    is_internship_role,
    job_has_minimal_content,
)
from app.services.profile_persistence import row_to_profile_data
from app.utils.config import settings

logger = logging.getLogger(__name__)

COMPAT_SCORE = {
    "Strong": 90.0,
    "Good": 75.0,
    "Partial": 55.0,
    "Weak": 25.0,
    "Unknown": None,
}

# Error codes that should be retried after backoff (not permanently sticky).
RETRYABLE_ERROR_CODES = frozenset(
    {
        "rate_limit",
        "timeout",
        "connection_error",
        "service_unavailable",
        "service_error",
        "empty_response",
        "unexpected_error",
        "gemini_error",
    }
)

# Do not keep retrying these indefinitely.
PERMANENT_ERROR_CODES = frozenset(
    {
        "schema_validation",
        "invalid_json",
        "schema_unsupported",
        "invalid_api_key",
        "missing_api_key",
        "missing_model",
        "not_found",
    }
)


@dataclass
class RankedJobResult:
    job: Job
    match_score: float | None
    match_level: str | None
    recommendation: str | None
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    missing_required_skills: list[str] = field(default_factory=list)
    missing_preferred_skills: list[str] = field(default_factory=list)
    transferable_skills: list[str] = field(default_factory=list)
    relevant_experience: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    concerns: list[str] = field(default_factory=list)
    score_breakdown: list[dict[str, Any]] = field(default_factory=list)
    match_reasons: list[str] = field(default_factory=list)
    improvement_suggestions: list[str] = field(default_factory=list)
    match_explanation: str | None = None
    skill_compatibility: str | None = None
    experience_compatibility: str | None = None
    role_relevance: str | None = None
    application_advice: str | None = None
    experience_flexibility_assessment: str | None = None
    evaluation_status: str = "pending"
    evaluation_cached: bool = False
    sufficient_information: bool | None = None
    evaluation_error: str | None = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _get_latest_profile(
    db: Session,
) -> tuple[CandidateProfileData | None, int | None]:
    row = (
        db.query(CandidateProfile)
        .order_by(CandidateProfile.id.desc())
        .first()
    )
    if row is None:
        return None, None
    return row_to_profile_data(row), int(row.id)


def _compat_breakdown(evaluation: GeminiJobEvaluationSchema) -> list[dict[str, Any]]:
    dims = [
        ("skills", evaluation.skill_compatibility, 0.45),
        ("experience", evaluation.experience_compatibility, 0.25),
        ("role_relevance", evaluation.role_relevance, 0.30),
    ]
    included_weights = [
        w for _, label, w in dims if COMPAT_SCORE.get(label) is not None
    ]
    total_w = sum(included_weights) or 1.0
    rows: list[dict[str, Any]] = []
    for name, label, weight in dims:
        score = COMPAT_SCORE.get(label)
        included = score is not None
        rows.append(
            {
                "factor": name,
                "score": score,
                "configured_weight": weight,
                "effective_weight": round(weight / total_w, 4) if included else None,
                "included": included,
                "unavailable_reason": None
                if included
                else f"Compatibility reported as {label}.",
                "details": {"compatibility": label},
            }
        )
    return rows


def _result_from_evaluation(
    job: Job,
    evaluation: GeminiJobEvaluationSchema,
    *,
    status: str,
    cached: bool,
) -> RankedJobResult:
    missing_required = list(evaluation.missing_required_skills or [])
    missing_preferred = list(evaluation.missing_preferred_skills or [])
    suggestions = list(evaluation.concerns or [])
    if missing_required:
        suggestions.append(
            "Missing required skills: " + ", ".join(missing_required[:8])
        )
    if missing_preferred:
        suggestions.append(
            "Missing preferred skills: " + ", ".join(missing_preferred[:8])
        )

    return RankedJobResult(
        job=job,
        match_score=float(evaluation.match_score)
        if evaluation.match_score is not None
        else None,
        match_level=evaluation.match_level,
        recommendation=evaluation.recommendation,
        matched_skills=list(evaluation.matched_skills or []),
        missing_skills=missing_required,
        missing_required_skills=missing_required,
        missing_preferred_skills=missing_preferred,
        transferable_skills=list(evaluation.transferable_skills or []),
        relevant_experience=list(evaluation.relevant_experience or []),
        strengths=list(evaluation.strengths or []),
        concerns=list(evaluation.concerns or []),
        score_breakdown=_compat_breakdown(evaluation),
        match_reasons=list(evaluation.strengths or []),
        improvement_suggestions=suggestions,
        match_explanation=evaluation.explanation or None,
        skill_compatibility=evaluation.skill_compatibility,
        experience_compatibility=evaluation.experience_compatibility,
        role_relevance=evaluation.role_relevance,
        application_advice=evaluation.application_advice,
        experience_flexibility_assessment=(
            evaluation.experience_flexibility_assessment or None
        ),
        evaluation_status=status,
        evaluation_cached=cached,
        sufficient_information=evaluation.sufficient_information,
        evaluation_error=None,
    )


def _pending_result(job: Job, *, explanation: str | None = None) -> RankedJobResult:
    return RankedJobResult(
        job=job,
        match_score=None,
        match_level=None,
        recommendation=None,
        evaluation_status="pending",
        evaluation_cached=False,
        match_explanation=explanation
        or "Evaluation pending — not yet scored by Gemini.",
        sufficient_information=None,
    )


def _failed_result(
    job: Job,
    *,
    code: str,
    message: str,
    cached: bool = False,
) -> RankedJobResult:
    safe = sanitize_error_text(message)
    return RankedJobResult(
        job=job,
        match_score=None,
        match_level=None,
        recommendation=None,
        evaluation_status="failed",
        evaluation_cached=cached,
        match_explanation=None,
        evaluation_error=f"{code}: {safe}",
        sufficient_information=None,
    )


def _get_eval_row(
    db: Session,
    *,
    profile_id: int,
    job_id: int,
    fingerprint: str,
) -> AiJobEvaluation | None:
    return (
        db.query(AiJobEvaluation)
        .filter(
            AiJobEvaluation.candidate_profile_id == profile_id,
            AiJobEvaluation.job_id == job_id,
            AiJobEvaluation.input_fingerprint == fingerprint,
        )
        .order_by(AiJobEvaluation.id.desc())
        .first()
    )


def _is_retryable_failure(row: AiJobEvaluation) -> bool:
    code = (row.error_code or "").strip()
    if code in PERMANENT_ERROR_CODES:
        return False
    if code and code not in RETRYABLE_ERROR_CODES:
        # Unknown codes: allow limited retries.
        pass
    retries = int(row.retry_count or 0)
    if retries >= max(0, settings.JOB_MATCH_MAX_FAILURE_RETRIES):
        return False
    return True


def _retry_delay_ready(row: AiJobEvaluation, *, now: datetime) -> bool:
    nxt = _as_aware(row.next_retry_at)
    if nxt is None:
        return True
    return now >= nxt


def _compute_next_retry_at(*, retry_count: int, now: datetime) -> datetime:
    base = max(1, settings.JOB_MATCH_RETRY_BASE_DELAY_SEC)
    cap = max(base, settings.JOB_MATCH_RETRY_MAX_DELAY_SEC)
    delay = min(cap, base * (2 ** max(0, retry_count - 1)))
    return now + timedelta(seconds=delay)


def _claim_is_stale(row: AiJobEvaluation, *, now: datetime) -> bool:
    claimed = _as_aware(row.claimed_at) or _as_aware(row.updated_at)
    if claimed is None:
        return True
    timeout = max(30, settings.JOB_MATCH_CLAIM_TIMEOUT_SEC)
    return (now - claimed).total_seconds() >= timeout


def _parse_stored_evaluation(row: AiJobEvaluation) -> GeminiJobEvaluationSchema | None:
    if not row.evaluation_json:
        return None
    try:
        return GeminiJobEvaluationSchema.model_validate_json(row.evaluation_json)
    except Exception:
        logger.warning(
            "Stored evaluation JSON invalid evaluation_id=%s", row.id, exc_info=True
        )
        return None


def _safe_error_message(message: str | None) -> str | None:
    if not message:
        return None
    return sanitize_error_text(message)[:500]


def try_claim_evaluation(
    db: Session,
    *,
    profile_id: int,
    job_id: int,
    fingerprint: str,
    model_name: str,
) -> AiJobEvaluation | None:
    """
    Atomically claim a job for evaluation.

    Returns the claimed row, or None if another worker holds a fresh claim /
    a successful result already exists / retry delay not elapsed.
    Commits before returning so Gemini work does not hold a write lock.
    """
    now = _utcnow()
    existing = _get_eval_row(
        db, profile_id=profile_id, job_id=job_id, fingerprint=fingerprint
    )

    if existing is not None:
        if existing.status in ("success", "insufficient_information"):
            return None
        if existing.status == "in_progress" and not _claim_is_stale(existing, now=now):
            return None
        if existing.status == "failed":
            if not _is_retryable_failure(existing):
                return None
            if not _retry_delay_ready(existing, now=now):
                return None

    try:
        if existing is None:
            row = AiJobEvaluation(
                candidate_profile_id=profile_id,
                job_id=job_id,
                input_fingerprint=fingerprint,
                gemini_model=model_name,
                prompt_version=PROMPT_VERSION,
                status="in_progress",
                claimed_at=now,
                retry_count=0,
                match_score=None,
                match_level=None,
                recommendation=None,
                evaluation_json=None,
                error_code=None,
                error_message=None,
                next_retry_at=None,
            )
            db.add(row)
        else:
            row = existing
            # Never overwrite a success that appeared between read and claim.
            db.refresh(row)
            if row.status in ("success", "insufficient_information"):
                db.rollback()
                return None
            if row.status == "in_progress" and not _claim_is_stale(row, now=now):
                db.rollback()
                return None
            row.status = "in_progress"
            row.claimed_at = now
            row.gemini_model = model_name
            row.prompt_version = PROMPT_VERSION
            row.error_code = None
            row.error_message = None

        db.commit()
        db.refresh(row)
        return row
    except IntegrityError:
        db.rollback()
        # Another request inserted/claimed the same fingerprint.
        logger.info(
            "Claim conflict profile_id=%s job_id=%s fingerprint=%s",
            profile_id,
            job_id,
            fingerprint[:12],
        )
        return None


def finalize_evaluation(
    db: Session,
    *,
    profile_id: int,
    job_id: int,
    fingerprint: str,
    model_name: str,
    status: str,
    evaluation: GeminiJobEvaluationSchema | None = None,
    error_code: str | None = None,
    error_message: str | None = None,
) -> AiJobEvaluation | None:
    """
    Persist evaluation outcome without holding locks during Gemini.

    Does not overwrite an existing successful evaluation with a failure.
    """
    now = _utcnow()
    row = _get_eval_row(
        db, profile_id=profile_id, job_id=job_id, fingerprint=fingerprint
    )
    if row is None:
        # Claim may have failed; still try to insert final state.
        row = AiJobEvaluation(
            candidate_profile_id=profile_id,
            job_id=job_id,
            input_fingerprint=fingerprint,
            gemini_model=model_name,
            prompt_version=PROMPT_VERSION,
            retry_count=0,
        )
        db.add(row)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            row = _get_eval_row(
                db, profile_id=profile_id, job_id=job_id, fingerprint=fingerprint
            )
            if row is None:
                return None

    assert row is not None
    if row.status in ("success", "insufficient_information") and status == "failed":
        # Keep successful result from a concurrent winner.
        db.rollback()
        return row

    row.gemini_model = model_name
    row.prompt_version = PROMPT_VERSION
    row.claimed_at = None

    if status == "failed":
        retries = int(row.retry_count or 0) + 1
        row.retry_count = retries
        row.status = "failed"
        row.error_code = error_code
        row.error_message = _safe_error_message(error_message)
        row.match_score = None
        row.match_level = None
        row.recommendation = None
        row.evaluation_json = None
        if error_code in PERMANENT_ERROR_CODES or retries >= settings.JOB_MATCH_MAX_FAILURE_RETRIES:
            # Exhausted / permanent — no next retry.
            row.next_retry_at = None
        else:
            row.next_retry_at = _compute_next_retry_at(retry_count=retries, now=now)
    else:
        row.status = status
        row.error_code = None
        row.error_message = None
        row.next_retry_at = None
        # Keep retry_count history for audit; do not reset required for correctness.
        if evaluation is not None:
            row.match_score = (
                float(evaluation.match_score)
                if evaluation.match_score is not None
                else None
            )
            row.match_level = evaluation.match_level
            row.recommendation = evaluation.recommendation
            row.evaluation_json = json.dumps(
                evaluation.model_dump(), ensure_ascii=False
            )
        else:
            row.match_score = None
            row.match_level = None
            row.recommendation = None
            row.evaluation_json = None

    try:
        db.commit()
        db.refresh(row)
        return row
    except IntegrityError:
        db.rollback()
        logger.warning(
            "Finalize integrity conflict profile_id=%s job_id=%s",
            profile_id,
            job_id,
        )
        return _get_eval_row(
            db, profile_id=profile_id, job_id=job_id, fingerprint=fingerprint
        )


def _evaluate_one(
    *,
    candidate_context: dict[str, Any],
    job_context: dict[str, Any],
) -> tuple[GeminiJobEvaluationSchema | None, str, str | None, str | None]:
    try:
        evaluation = evaluate_candidate_job(
            candidate_context=candidate_context,
            job_context=job_context,
        )
        if not evaluation.sufficient_information or evaluation.match_score is None:
            return evaluation, "insufficient_information", None, None
        return evaluation, "success", None, None
    except GeminiClientError as exc:
        return None, "failed", exc.code, str(exc)
    except Exception as exc:  # pragma: no cover
        return None, "failed", "unexpected_error", str(exc)[:300]


def recommend_jobs(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    min_score: float | None = None,
) -> tuple[list[RankedJobResult], int, CandidateProfileData | None, int | None]:
    profile, profile_id = _get_latest_profile(db)
    if profile is None or profile_id is None:
        return [], 0, None, None

    candidate_context = build_candidate_context(profile)
    model_name = (settings.GEMINI_MODEL or "").strip() or "unknown"
    now = _utcnow()

    jobs = (
        db.query(Job)
        .order_by(Job.created_at.desc(), Job.id.desc())
        .all()
    )
    eligible = [
        job
        for job in jobs
        if job_has_minimal_content(job) and not is_internship_role(job)
    ]

    results_by_id: dict[int, RankedJobResult] = {}
    # (priority, job, context, fingerprint) — lower priority first
    # 0 = never evaluated / corrupt / stale claim
    # 1 = retryable failed (delay elapsed)
    needs_eval: list[tuple[int, Job, dict[str, Any], str]] = []

    for job in eligible:
        job_context = attach_experience_flexibility(
            build_job_context(job),
            candidate_context,
        )
        fp = fingerprint_inputs(
            candidate_context=candidate_context,
            job_context=job_context,
            model_name=model_name,
            prompt_version=PROMPT_VERSION,
        )
        row = _get_eval_row(
            db, profile_id=profile_id, job_id=job.id, fingerprint=fp
        )

        if row is None:
            needs_eval.append((0, job, job_context, fp))
            continue

        if row.status in ("success", "insufficient_information"):
            parsed = _parse_stored_evaluation(row)
            if parsed is not None:
                status = (
                    "insufficient_information"
                    if row.status == "insufficient_information"
                    else "success"
                )
                results_by_id[job.id] = _result_from_evaluation(
                    job, parsed, status=status, cached=True
                )
            else:
                # Corrupt successful payload — re-evaluate.
                needs_eval.append((0, job, job_context, fp))
            continue

        if row.status == "in_progress":
            if _claim_is_stale(row, now=now):
                needs_eval.append((0, job, job_context, fp))
            else:
                results_by_id[job.id] = _pending_result(
                    job,
                    explanation="Evaluation in progress by another request.",
                )
            continue

        if row.status == "failed":
            if _is_retryable_failure(row) and _retry_delay_ready(row, now=now):
                needs_eval.append((1, job, job_context, fp))
            else:
                results_by_id[job.id] = _failed_result(
                    job,
                    code=row.error_code or "failed",
                    message=row.error_message or "Previous evaluation failed.",
                    cached=True,
                )
            continue

        # pending / unknown — treat as needing evaluation (never as a scored match).
        needs_eval.append((0, job, job_context, fp))

    # Full-catalog selection: prioritize never-evaluated, then retryable failures.
    # Within a priority class keep recency order (eligible already newest-first).
    needs_eval.sort(key=lambda item: (item[0],))
    # Stable: Python sort is stable so original newest-first order is preserved
    # within the same priority.

    shortlist_cap = max(1, settings.JOB_MATCH_SHORTLIST_LIMIT)
    consideration = needs_eval[:shortlist_cap]
    batch_size = max(0, settings.JOB_MATCH_EVAL_BATCH_SIZE)
    batch_candidates = consideration[:batch_size]

    # Jobs needing eval but not in this batch → pending in response
    batch_job_ids = {job.id for _, job, _, _ in batch_candidates}
    for _, job, _, _ in needs_eval:
        if job.id not in batch_job_ids and job.id not in results_by_id:
            results_by_id[job.id] = _pending_result(job)

    claimed_batch: list[tuple[Job, dict[str, Any], str]] = []
    for _, job, job_context, fp in batch_candidates:
        claimed = try_claim_evaluation(
            db,
            profile_id=profile_id,
            job_id=job.id,
            fingerprint=fp,
            model_name=model_name,
        )
        if claimed is None:
            # Lost race or delay — show pending/failed from fresh read
            latest = _get_eval_row(
                db, profile_id=profile_id, job_id=job.id, fingerprint=fp
            )
            if latest and latest.status in ("success", "insufficient_information"):
                parsed = _parse_stored_evaluation(latest)
                if parsed is not None:
                    results_by_id[job.id] = _result_from_evaluation(
                        job,
                        parsed,
                        status=latest.status,
                        cached=True,
                    )
                    continue
            if latest and latest.status == "failed":
                results_by_id[job.id] = _failed_result(
                    job,
                    code=latest.error_code or "failed",
                    message=latest.error_message or "Evaluation failed.",
                    cached=True,
                )
                continue
            results_by_id[job.id] = _pending_result(job)
            continue
        claimed_batch.append((job, job_context, fp))

    if claimed_batch:
        concurrency = max(1, min(settings.JOB_MATCH_EVAL_CONCURRENCY, len(claimed_batch)))
        logger.info(
            "Evaluating %s jobs with Gemini (concurrency=%s, backlog=%s)",
            len(claimed_batch),
            concurrency,
            max(0, len(needs_eval) - len(claimed_batch)),
        )
        outcomes: dict[
            int,
            tuple[Job, str, GeminiJobEvaluationSchema | None, str, str | None, str | None],
        ] = {}
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    _evaluate_one,
                    candidate_context=candidate_context,
                    job_context=job_context,
                ): (job, fingerprint)
                for job, job_context, fingerprint in claimed_batch
            }
            for future in as_completed(futures):
                job, fingerprint = futures[future]
                evaluation, status, err_code, err_msg = future.result()
                outcomes[job.id] = (
                    job,
                    fingerprint,
                    evaluation,
                    status,
                    err_code,
                    err_msg,
                )

        for job_id, (
            job,
            fingerprint,
            evaluation,
            status,
            err_code,
            err_msg,
        ) in outcomes.items():
            if status == "failed" or evaluation is None:
                finalize_evaluation(
                    db,
                    profile_id=profile_id,
                    job_id=job.id,
                    fingerprint=fingerprint,
                    model_name=model_name,
                    status="failed",
                    error_code=err_code,
                    error_message=err_msg,
                )
                results_by_id[job.id] = _failed_result(
                    job,
                    code=err_code or "failed",
                    message=err_msg or "Evaluation failed.",
                    cached=False,
                )
                continue

            finalize_evaluation(
                db,
                profile_id=profile_id,
                job_id=job.id,
                fingerprint=fingerprint,
                model_name=model_name,
                status=status,
                evaluation=evaluation,
            )
            results_by_id[job.id] = _result_from_evaluation(
                job, evaluation, status=status, cached=False
            )

    ranked = [results_by_id[job.id] for job in eligible if job.id in results_by_id]

    def sort_key(item: RankedJobResult) -> tuple:
        status_rank = {
            "success": 0,
            "insufficient_information": 1,
            "pending": 2,
            "failed": 3,
            "in_progress": 2,
        }.get(item.evaluation_status, 4)
        if item.match_score is None:
            return (status_rank, 0.0, -item.job.id)
        return (0, -float(item.match_score), -item.job.id)

    ranked.sort(key=sort_key)

    if min_score is not None:
        ranked = [
            item
            for item in ranked
            if item.match_score is not None and item.match_score >= min_score
        ]

    total = len(ranked)
    start = max(0, (page - 1) * page_size)
    end = start + page_size
    return ranked[start:end], total, profile, profile_id


def factor_breakdown_models(rows: list[dict[str, Any]]) -> list[FactorBreakdown]:
    return [FactorBreakdown.model_validate(row) for row in rows]


def simulate_catalog_progress(
    *,
    total_jobs: int,
    batch_size: int,
    shortlist_limit: int,
    already_success: int = 0,
) -> list[dict[str, int]]:
    """
    Pure helper used by verification to demonstrate backlog drain.

    Models never-evaluated jobs only (no failures). Newest-first within
    the unevaluated pool; each round evaluates up to batch_size from the
    first shortlist_limit of that pool.
    """
    remaining = max(0, total_jobs - already_success)
    rounds: list[dict[str, int]] = []
    round_no = 0
    while remaining > 0 and round_no < 10_000:
        round_no += 1
        window = min(shortlist_limit, remaining)
        evaluated = min(batch_size, window)
        remaining -= evaluated
        rounds.append(
            {
                "round": round_no,
                "considered": window,
                "evaluated": evaluated,
                "remaining_unevaluated": remaining,
            }
        )
    return rounds
