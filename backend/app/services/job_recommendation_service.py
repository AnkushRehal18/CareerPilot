"""
Orchestrate AI job recommendations: context prep, cache, Gemini eval, ranking.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any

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
from app.services.gemini_client import GeminiClientError
from app.services.job_context_service import build_job_context, job_has_minimal_content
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
    evaluation_status: str = "pending"
    evaluation_cached: bool = False
    sufficient_information: bool | None = None
    evaluation_error: str | None = None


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
    """Map AI compatibility labels into FactorBreakdown-shaped dicts for API compat."""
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
        evaluation_status=status,
        evaluation_cached=cached,
        sufficient_information=evaluation.sufficient_information,
        evaluation_error=None,
    )


def _pending_result(job: Job) -> RankedJobResult:
    return RankedJobResult(
        job=job,
        match_score=None,
        match_level=None,
        recommendation=None,
        evaluation_status="pending",
        evaluation_cached=False,
        match_explanation="Evaluation pending — not yet scored by Gemini.",
        sufficient_information=None,
    )


def _failed_result(job: Job, *, code: str, message: str) -> RankedJobResult:
    return RankedJobResult(
        job=job,
        match_score=None,
        match_level=None,
        recommendation=None,
        evaluation_status="failed",
        evaluation_cached=False,
        match_explanation=None,
        evaluation_error=f"{code}: {message}",
        sufficient_information=None,
    )


def _load_cached_eval(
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
            AiJobEvaluation.status.in_(
                ("success", "insufficient_information", "failed")
            ),
        )
        .order_by(AiJobEvaluation.id.desc())
        .first()
    )


def _persist_evaluation(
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
) -> AiJobEvaluation:
    existing = (
        db.query(AiJobEvaluation)
        .filter(
            AiJobEvaluation.candidate_profile_id == profile_id,
            AiJobEvaluation.job_id == job_id,
            AiJobEvaluation.input_fingerprint == fingerprint,
        )
        .first()
    )
    row = existing or AiJobEvaluation(
        candidate_profile_id=profile_id,
        job_id=job_id,
        input_fingerprint=fingerprint,
        gemini_model=model_name,
        prompt_version=PROMPT_VERSION,
    )
    row.gemini_model = model_name
    row.prompt_version = PROMPT_VERSION
    row.status = status
    row.error_code = error_code
    row.error_message = error_message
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

    if existing is None:
        db.add(row)
    db.commit()
    db.refresh(row)
    return row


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


def _evaluate_one(
    *,
    candidate_context: dict[str, Any],
    job_context: dict[str, Any],
) -> tuple[GeminiJobEvaluationSchema | None, str, str | None, str | None]:
    """
    Returns (evaluation, status, error_code, error_message).
    Runs in a worker thread; does not touch the DB.
    """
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

    jobs = (
        db.query(Job)
        .order_by(Job.created_at.desc(), Job.id.desc())
        .all()
    )

    # Conservative preliminary filter
    eligible = [job for job in jobs if job_has_minimal_content(job)]
    shortlist_cap = max(1, settings.JOB_MATCH_SHORTLIST_LIMIT)
    shortlisted = eligible[:shortlist_cap]
    shortlisted_ids = {job.id for job in shortlisted}

    results_by_id: dict[int, RankedJobResult] = {}
    to_evaluate: list[tuple[Job, dict[str, Any], str]] = []

    for job in eligible:
        job_context = build_job_context(job)
        fp = fingerprint_inputs(
            candidate_context=candidate_context,
            job_context=job_context,
            model_name=model_name,
            prompt_version=PROMPT_VERSION,
        )
        cached = _load_cached_eval(
            db, profile_id=profile_id, job_id=job.id, fingerprint=fp
        )
        if cached is not None:
            if cached.status == "failed":
                results_by_id[job.id] = _failed_result(
                    job,
                    code=cached.error_code or "failed",
                    message=cached.error_message or "Previous evaluation failed.",
                )
                results_by_id[job.id].evaluation_cached = True
                continue
            parsed = _parse_stored_evaluation(cached)
            if parsed is not None:
                status = (
                    "insufficient_information"
                    if cached.status == "insufficient_information"
                    else "success"
                )
                results_by_id[job.id] = _result_from_evaluation(
                    job, parsed, status=status, cached=True
                )
                continue
            # Corrupt cache — re-evaluate if shortlisted
            if job.id in shortlisted_ids:
                to_evaluate.append((job, job_context, fp))
            else:
                results_by_id[job.id] = _pending_result(job)
            continue

        if job.id in shortlisted_ids:
            to_evaluate.append((job, job_context, fp))
        else:
            results_by_id[job.id] = _pending_result(job)

    batch_size = max(0, settings.JOB_MATCH_EVAL_BATCH_SIZE)
    batch = to_evaluate[:batch_size]
    deferred = to_evaluate[batch_size:]
    for job, _, _ in deferred:
        results_by_id[job.id] = _pending_result(job)

    if batch:
        concurrency = max(1, min(settings.JOB_MATCH_EVAL_CONCURRENCY, len(batch)))
        logger.info(
            "Evaluating %s jobs with Gemini (concurrency=%s, deferred=%s)",
            len(batch),
            concurrency,
            len(deferred),
        )
        # Run Gemini calls off the ORM session
        outcomes: dict[int, tuple[Job, str, GeminiJobEvaluationSchema | None, str, str | None, str | None]] = {}
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    _evaluate_one,
                    candidate_context=candidate_context,
                    job_context=job_context,
                ): (job, fingerprint)
                for job, job_context, fingerprint in batch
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

        for job_id, (job, fingerprint, evaluation, status, err_code, err_msg) in outcomes.items():
            if status == "failed" or evaluation is None:
                _persist_evaluation(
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
                )
                continue

            _persist_evaluation(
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

    # Jobs filtered out by preliminary gate → skip entirely
    ranked = [results_by_id[job.id] for job in eligible if job.id in results_by_id]

    def sort_key(item: RankedJobResult) -> tuple:
        # Scored successes first (desc), then insufficient, then pending, then failed
        status_rank = {
            "success": 0,
            "insufficient_information": 1,
            "pending": 2,
            "failed": 3,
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
