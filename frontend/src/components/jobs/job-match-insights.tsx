"use client";

import Link from "next/link";

import {
  MatchLevelBadge,
  MatchScoreBadge,
} from "@/components/jobs/match-badges";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useJobMatch } from "@/hooks/use-jobs";
import {
  factorLabel,
  findFactor,
  formatMatchScore,
  formatWeight,
} from "@/lib/match-utils";
import type { FactorBreakdown, MatchedJob } from "@/types/api";

function SkillList({
  title,
  skills,
  empty,
}: {
  title: string;
  skills: string[];
  empty: string;
}) {
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-medium text-foreground">{title}</h4>
      {skills.length === 0 ? (
        <p className="text-sm text-muted-foreground">{empty}</p>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {skills.map((skill) => (
            <Badge key={`${title}-${skill}`} variant="outline">
              {skill}
            </Badge>
          ))}
        </div>
      )}
    </div>
  );
}

function FactorRow({ factor }: { factor: FactorBreakdown }) {
  return (
    <div className="rounded-lg border border-border px-3 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-sm font-medium">{factorLabel(factor.factor)}</p>
        <p className="text-sm tabular-nums text-foreground">
          {factor.included && factor.score != null
            ? formatMatchScore(factor.score)
            : "Not available"}
        </p>
      </div>
      <p className="mt-1 text-xs text-muted-foreground">
        Configured weight {formatWeight(factor.configured_weight)}
        {factor.included && factor.effective_weight != null
          ? ` · Effective weight ${formatWeight(factor.effective_weight)}`
          : ""}
      </p>
      {!factor.included ? (
        <p className="mt-1 text-xs text-muted-foreground">
          {factor.unavailable_reason || "Not available for this comparison."}
        </p>
      ) : null}
    </div>
  );
}

function MatchInsightsBody({ match }: { match: MatchedJob }) {
  const orderedFactors = ["skills", "title", "experience", "location"]
    .map((name) => findFactor(match.score_breakdown, name))
    .filter((item): item is FactorBreakdown => Boolean(item));

  const leftover = match.score_breakdown.filter(
    (item) =>
      !["skills", "title", "experience", "location"].includes(item.factor),
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <MatchScoreBadge score={match.match_score} level={match.match_level} />
        <MatchLevelBadge level={match.match_level} score={match.match_score} />
      </div>

      {match.match_explanation ? (
        <p className="text-sm text-muted-foreground">{match.match_explanation}</p>
      ) : null}

      <div className="grid gap-5 sm:grid-cols-2">
        <SkillList
          title="Matched skills"
          skills={match.matched_skills}
          empty="No matched skills reported"
        />
        <SkillList
          title="Missing skills"
          skills={match.missing_skills}
          empty="No missing skills listed"
        />
      </div>

      <div className="space-y-2">
        <h4 className="text-sm font-medium text-foreground">Score breakdown</h4>
        <div className="grid gap-2 sm:grid-cols-2">
          {[...orderedFactors, ...leftover].map((factor) => (
            <FactorRow key={factor.factor} factor={factor} />
          ))}
        </div>
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div className="space-y-2">
          <h4 className="text-sm font-medium text-foreground">Match reasons</h4>
          {match.match_reasons.length === 0 ? (
            <p className="text-sm text-muted-foreground">No reasons provided.</p>
          ) : (
            <ul className="list-disc space-y-1 pl-5 text-sm text-foreground/90">
              {match.match_reasons.map((reason) => (
                <li key={reason}>{reason}</li>
              ))}
            </ul>
          )}
        </div>
        <div className="space-y-2">
          <h4 className="text-sm font-medium text-foreground">
            Improvement suggestions
          </h4>
          {match.improvement_suggestions.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No suggestions provided.
            </p>
          ) : (
            <ul className="list-disc space-y-1 pl-5 text-sm text-foreground/90">
              {match.improvement_suggestions.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

export function JobMatchInsights({ jobId }: { jobId: number }) {
  const query = useJobMatch(jobId);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Why this job matches your profile</CardTitle>
        <CardDescription>
          Scores come from the backend matching engine — nothing is recalculated
          in the browser.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {query.isLoading ? <LoadingBlock rows={4} /> : null}
        {query.isError ? (
          <ErrorState error={query.error} title="Could not load match details" />
        ) : null}
        {query.isSuccess && query.data === null ? (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              No match metadata is available for this job. Upload a resume to
              build a profile, or open Recommended Jobs after discovery.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" size="sm" asChild>
                <Link href="/resume">Upload resume</Link>
              </Button>
              <Button variant="outline" size="sm" asChild>
                <Link href="/jobs/recommended">Recommended Jobs</Link>
              </Button>
            </div>
          </div>
        ) : null}
        {query.data ? <MatchInsightsBody match={query.data} /> : null}
      </CardContent>
    </Card>
  );
}
