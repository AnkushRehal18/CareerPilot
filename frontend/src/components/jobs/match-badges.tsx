import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import {
  formatMatchScore,
  matchLevelTone,
  normalizeEvaluationStatus,
} from "@/lib/match-utils";
import type {
  EvaluationStatus,
  MatchLevel,
  MatchRecommendation,
} from "@/types/api";

const levelClass: Record<ReturnType<typeof matchLevelTone>, string> = {
  excellent:
    "border-emerald-600/30 bg-emerald-600/10 text-emerald-800 dark:text-emerald-300",
  good: "border-sky-600/30 bg-sky-600/10 text-sky-800 dark:text-sky-300",
  moderate:
    "border-amber-600/30 bg-amber-600/10 text-amber-900 dark:text-amber-300",
  low: "border-rose-600/30 bg-rose-600/10 text-rose-800 dark:text-rose-300",
  unknown: "",
};

const statusClass: Record<string, string> = {
  pending:
    "border-amber-600/30 bg-amber-600/10 text-amber-900 dark:text-amber-300",
  failed: "border-rose-600/30 bg-rose-600/10 text-rose-800 dark:text-rose-300",
  insufficient_information:
    "border-border bg-muted/50 text-muted-foreground",
  success:
    "border-emerald-600/30 bg-emerald-600/10 text-emerald-800 dark:text-emerald-300",
};

export function EvaluationStatusBadge({
  status,
  sufficientInformation,
  matchScore,
}: {
  status: EvaluationStatus | string | null | undefined;
  sufficientInformation?: boolean | null;
  matchScore?: number | null;
}) {
  const normalized = normalizeEvaluationStatus(
    status,
    sufficientInformation,
    matchScore,
  );

  const label =
    normalized === "success"
      ? "Evaluated"
      : normalized === "failed"
        ? "Evaluation failed"
        : normalized === "insufficient_information"
          ? "Insufficient information"
          : "Pending evaluation";

  return (
    <Badge
      variant="outline"
      className={cn("font-medium", statusClass[normalized] ?? statusClass.pending)}
    >
      {label}
    </Badge>
  );
}

export function MatchRecommendationBadge({
  recommendation,
  matchScore,
  status,
  sufficientInformation,
}: {
  recommendation: MatchRecommendation | string | null | undefined;
  matchScore?: number | null;
  status?: EvaluationStatus | string | null;
  sufficientInformation?: boolean | null;
}) {
  const normalized = normalizeEvaluationStatus(
    status,
    sufficientInformation,
    matchScore,
  );
  // Never treat recommendation as a scored rejection when score is null.
  if (normalized !== "success" || matchScore == null || !recommendation) {
    return null;
  }

  return (
    <Badge variant="outline" className="font-medium">
      {recommendation}
    </Badge>
  );
}

export function MatchLevelBadge({
  level,
  score,
  status,
  sufficientInformation,
}: {
  level: MatchLevel | string | null | undefined;
  score?: number | null;
  status?: EvaluationStatus | string | null;
  sufficientInformation?: boolean | null;
}) {
  const normalized = normalizeEvaluationStatus(
    status,
    sufficientInformation,
    score,
  );
  if (normalized !== "success" || score == null) return null;
  if (!level) return null;

  const tone = matchLevelTone(level);
  return (
    <Badge
      variant="outline"
      className={cn("capitalize font-medium", levelClass[tone])}
    >
      {level}
    </Badge>
  );
}

export function MatchScoreBadge({
  score,
  level,
  status,
  sufficientInformation,
}: {
  score: number | null | undefined;
  level?: MatchLevel | string | null;
  status?: EvaluationStatus | string | null;
  sufficientInformation?: boolean | null;
}) {
  const normalized = normalizeEvaluationStatus(
    status,
    sufficientInformation,
    score,
  );

  if (normalized === "pending") {
    return (
      <Badge
        variant="outline"
        className={cn("font-normal", statusClass.pending)}
      >
        Score pending
      </Badge>
    );
  }

  if (normalized === "failed") {
    return (
      <Badge
        variant="outline"
        className={cn("font-normal", statusClass.failed)}
      >
        No score
      </Badge>
    );
  }

  if (normalized === "insufficient_information" || score == null) {
    return (
      <Badge
        variant="outline"
        className={cn("font-normal", statusClass.insufficient_information)}
      >
        No reliable score
      </Badge>
    );
  }

  const label = formatMatchScore(score);
  const tone = matchLevelTone(level);
  return (
    <Badge
      variant="outline"
      className={cn("tabular-nums font-semibold", levelClass[tone])}
    >
      {label}
    </Badge>
  );
}
