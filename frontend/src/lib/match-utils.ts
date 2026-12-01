import type { QueryClient } from "@tanstack/react-query";

import type {
  EvaluationStatus,
  FactorBreakdown,
  JobMatchListResponse,
  MatchLevel,
  MatchedJob,
} from "@/types/api";

export function formatMatchScore(score: number | null | undefined): string {
  if (score == null || Number.isNaN(score)) {
    return "No score";
  }
  return `${Math.round(score)}%`;
}

export function formatWeight(weight: number | null | undefined): string {
  if (weight == null || Number.isNaN(weight)) return "—";
  return `${Math.round(weight * 100)}%`;
}

/** Labels for Gemini score_breakdown factors (explanatory only — do not sum). */
export function factorLabel(factor: string): string {
  const labels: Record<string, string> = {
    skills: "Skills",
    experience: "Experience",
    role_relevance: "Role relevance",
  };
  return labels[factor] ?? factor.replace(/_/g, " ");
}

export const AI_SCORE_FACTORS = [
  "skills",
  "experience",
  "role_relevance",
] as const;

export function findFactor(
  breakdown: FactorBreakdown[] | undefined,
  name: string,
): FactorBreakdown | undefined {
  return breakdown?.find((item) => item.factor === name);
}

export function matchLevelTone(
  level: MatchLevel | string | null | undefined,
): "excellent" | "good" | "moderate" | "low" | "unknown" {
  switch ((level ?? "").toLowerCase()) {
    case "excellent":
      return "excellent";
    case "good":
      return "good";
    case "moderate":
      return "moderate";
    case "low":
      return "low";
    default:
      return "unknown";
  }
}

export function normalizeEvaluationStatus(
  status: EvaluationStatus | string | null | undefined,
  sufficientInformation: boolean | null | undefined,
  matchScore: number | null | undefined,
): EvaluationStatus {
  const raw = (status ?? "").toLowerCase();
  if (raw === "success") return "success";
  if (raw === "failed") return "failed";
  if (raw === "insufficient_information") return "insufficient_information";
  if (raw === "in_progress" || raw === "pending") return "pending";
  if (sufficientInformation === false && matchScore == null) {
    return "insufficient_information";
  }
  if (matchScore != null) return "success";
  return "pending";
}

/** True only when Gemini returned a usable numeric score. */
export function hasScoredMatch(job: Pick<
  MatchedJob,
  "evaluation_status" | "sufficient_information" | "match_score"
>): boolean {
  const status = normalizeEvaluationStatus(
    job.evaluation_status,
    job.sufficient_information,
    job.match_score,
  );
  return status === "success" && job.match_score != null;
}

/** User-facing failed evaluation copy — never surfaces secrets or stack traces. */
export function friendlyEvaluationError(
  error?: string | null,
): string {
  void error;
  return "Gemini could not finish evaluating this job. Open Recommended Jobs later to try again.";
}

/**
 * Resolve a matched job only from React Query cache.
 * Never calls /api/jobs/matches (avoids triggering Gemini batches).
 */
export function findMatchedJobInCache(
  queryClient: QueryClient,
  jobId: number,
): MatchedJob | null {
  const direct = queryClient.getQueryData<MatchedJob | null>([
    "job-match",
    jobId,
  ]);
  if (direct) return direct;

  const lists = queryClient.getQueriesData<JobMatchListResponse>({
    queryKey: ["job-matches"],
  });
  for (const [, data] of lists) {
    const hit = data?.items?.find((job) => job.id === jobId);
    if (hit) return hit;
  }
  return null;
}

export function seedMatchedJobCache(
  queryClient: QueryClient,
  jobs: MatchedJob[],
): void {
  for (const job of jobs) {
    queryClient.setQueryData(["job-match", job.id], job);
  }
}
