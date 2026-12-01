import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { formatMatchScore, matchLevelTone } from "@/lib/match-utils";
import type { MatchLevel } from "@/types/api";

const levelClass: Record<ReturnType<typeof matchLevelTone>, string> = {
  excellent:
    "border-emerald-600/30 bg-emerald-600/10 text-emerald-800 dark:text-emerald-300",
  good: "border-sky-600/30 bg-sky-600/10 text-sky-800 dark:text-sky-300",
  moderate:
    "border-amber-600/30 bg-amber-600/10 text-amber-900 dark:text-amber-300",
  low: "border-rose-600/30 bg-rose-600/10 text-rose-800 dark:text-rose-300",
  unknown: "",
};

export function MatchLevelBadge({
  level,
  score,
}: {
  level: MatchLevel | string | null | undefined;
  score?: number | null;
}) {
  // When score is null, MatchScoreBadge already shows "Not enough information".
  if (score == null) return null;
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
}: {
  score: number | null | undefined;
  level?: MatchLevel | string | null;
}) {
  const label = formatMatchScore(score);
  if (score == null) {
    return (
      <Badge variant="outline" className="font-normal">
        {label}
      </Badge>
    );
  }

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
