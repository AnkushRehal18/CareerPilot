"use client";

import Link from "next/link";

import {
  EvaluationStatusBadge,
  MatchLevelBadge,
  MatchRecommendationBadge,
  MatchScoreBadge,
} from "@/components/jobs/match-badges";
import {
  RemoteBadge,
  SourceBadge,
} from "@/components/jobs/status-badge";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  friendlyEvaluationError,
  hasScoredMatch,
  normalizeEvaluationStatus,
} from "@/lib/match-utils";
import type { MatchedJob } from "@/types/api";

function SkillChips({
  skills,
  tone,
  empty,
}: {
  skills: string[];
  tone: "matched" | "missing";
  empty: string;
}) {
  if (!skills.length) {
    return <p className="text-xs text-muted-foreground">{empty}</p>;
  }
  return (
    <div className="flex flex-wrap gap-1.5">
      {skills.map((skill) => (
        <Badge
          key={`${tone}-${skill}`}
          variant="outline"
          className={
            tone === "matched"
              ? "border-emerald-600/25 bg-emerald-600/5 text-foreground"
              : "border-border bg-muted/40 text-muted-foreground"
          }
        >
          {skill}
        </Badge>
      ))}
    </div>
  );
}

function previewSkills(skills: string[], limit = 4) {
  const preview = skills.slice(0, limit);
  const extra = Math.max(0, skills.length - preview.length);
  return extra > 0 ? [...preview, `+${extra} more`] : preview;
}

export function MatchedJobCard({ job }: { job: MatchedJob }) {
  const status = normalizeEvaluationStatus(
    job.evaluation_status,
    job.sufficient_information,
    job.match_score,
  );
  const scored = hasScoredMatch(job);
  const missingRequired = job.missing_required_skills?.length
    ? job.missing_required_skills
    : job.missing_skills;
  const missingPreferred = job.missing_preferred_skills ?? [];

  return (
    <Card className="transition-colors hover:border-foreground/20">
      <CardHeader className="gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-2">
          <CardTitle className="text-lg leading-snug">
            <Link
              href={`/jobs/${job.id}`}
              className="hover:underline focus-visible:underline"
            >
              {job.title}
            </Link>
          </CardTitle>
          <CardDescription className="text-sm text-foreground/80">
            {job.company}
            {job.location ? ` · ${job.location}` : ""}
          </CardDescription>
          <div className="flex flex-wrap gap-2 pt-0.5">
            <SourceBadge source={job.source} />
            <RemoteBadge isRemote={job.is_remote} />
            <EvaluationStatusBadge
              status={job.evaluation_status}
              sufficientInformation={job.sufficient_information}
              matchScore={job.match_score}
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <MatchScoreBadge
            score={job.match_score}
            level={job.match_level}
            status={job.evaluation_status}
            sufficientInformation={job.sufficient_information}
          />
          <MatchLevelBadge
            level={job.match_level}
            score={job.match_score}
            status={job.evaluation_status}
            sufficientInformation={job.sufficient_information}
          />
          <MatchRecommendationBadge
            recommendation={job.recommendation}
            matchScore={job.match_score}
            status={job.evaluation_status}
            sufficientInformation={job.sufficient_information}
          />
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {status === "pending" ? (
          <p className="text-sm text-muted-foreground">
            Gemini has not finished evaluating this job yet. No match score is
            available.
          </p>
        ) : null}

        {status === "failed" ? (
          <p className="text-sm text-muted-foreground">
            {friendlyEvaluationError(job.evaluation_error)}
          </p>
        ) : null}

        {status === "insufficient_information" ? (
          <p className="text-sm text-muted-foreground">
            There was not enough job information for a reliable Gemini
            evaluation. This is not a scored rejection.
          </p>
        ) : null}

        {scored ? (
          <>
            {job.experience_compatibility ? (
              <p className="text-sm text-muted-foreground">
                Experience compatibility:{" "}
                <span className="font-medium text-foreground">
                  {job.experience_compatibility}
                </span>
                {job.application_advice
                  ? ` · Advice: ${job.application_advice}`
                  : ""}
              </p>
            ) : null}
            <div className="space-y-1.5">
              <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Matched professional skills
              </p>
              <SkillChips
                skills={(job.matched_skills ?? []).slice(0, 8)}
                tone="matched"
                empty="No matched professional skills reported"
              />
            </div>
            <div className="space-y-1.5">
              <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Missing required skills
              </p>
              <SkillChips
                skills={previewSkills(missingRequired)}
                tone="missing"
                empty="No missing required skills listed"
              />
            </div>
            {missingPreferred.length > 0 ? (
              <div className="space-y-1.5">
                <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
                  Missing preferred skills
                </p>
                <SkillChips
                  skills={previewSkills(missingPreferred)}
                  tone="missing"
                  empty="No missing preferred skills listed"
                />
              </div>
            ) : null}
          </>
        ) : null}

        <div>
          <Link
            href={`/jobs/${job.id}`}
            className="text-sm font-medium text-foreground underline-offset-4 hover:underline"
          >
            View match details
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
