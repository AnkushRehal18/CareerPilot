"use client";

import type { ReactNode } from "react";
import Link from "next/link";

import {
  EvaluationStatusBadge,
  MatchLevelBadge,
  MatchRecommendationBadge,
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
  AI_SCORE_FACTORS,
  factorLabel,
  findFactor,
  formatMatchScore,
  formatWeight,
  friendlyEvaluationError,
  hasScoredMatch,
  normalizeEvaluationStatus,
} from "@/lib/match-utils";
import type { FactorBreakdown, MatchedJob } from "@/types/api";

function SkillList({
  title,
  skills,
}: {
  title: string;
  skills: string[];
}) {
  if (!skills.length) return null;
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-medium text-foreground">{title}</h4>
      <div className="flex flex-wrap gap-1.5">
        {skills.map((skill) => (
          <Badge key={`${title}-${skill}`} variant="outline">
            {skill}
          </Badge>
        ))}
      </div>
    </div>
  );
}

function BulletList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-medium text-foreground">{title}</h4>
      <ul className="list-disc space-y-1 pl-5 text-sm text-foreground/90">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function FactorRow({ factor }: { factor: FactorBreakdown }) {
  const compatibility =
    factor.details && typeof factor.details.compatibility === "string"
      ? factor.details.compatibility
      : null;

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
      {compatibility ? (
        <p className="mt-1 text-xs text-muted-foreground">
          Compatibility: {compatibility}
        </p>
      ) : null}
      <p className="mt-1 text-xs text-muted-foreground">
        Explanatory weight {formatWeight(factor.configured_weight)}
        {factor.included && factor.effective_weight != null
          ? ` · Effective ${formatWeight(factor.effective_weight)}`
          : ""}
        {" · "}does not redefine overall match score
      </p>
      {!factor.included ? (
        <p className="mt-1 text-xs text-muted-foreground">
          {factor.unavailable_reason || "Not available for this comparison."}
        </p>
      ) : null}
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  if (!children) return null;
  return (
    <section className="space-y-3">
      <h3 className="text-sm font-semibold tracking-tight text-foreground">
        {title}
      </h3>
      {children}
    </section>
  );
}

function MatchInsightsBody({ match }: { match: MatchedJob }) {
  const status = normalizeEvaluationStatus(
    match.evaluation_status,
    match.sufficient_information,
    match.match_score,
  );
  const scored = hasScoredMatch(match);

  const orderedFactors = AI_SCORE_FACTORS.map((name) =>
    findFactor(match.score_breakdown, name),
  ).filter((item): item is FactorBreakdown => Boolean(item));

  const leftover = (match.score_breakdown ?? []).filter(
    (item) =>
      !(AI_SCORE_FACTORS as readonly string[]).includes(item.factor),
  );

  if (status === "pending") {
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <EvaluationStatusBadge
            status={match.evaluation_status}
            sufficientInformation={match.sufficient_information}
            matchScore={match.match_score}
          />
          <MatchScoreBadge
            score={match.match_score}
            status={match.evaluation_status}
            sufficientInformation={match.sufficient_information}
          />
        </div>
        <p className="text-sm text-muted-foreground">
          Gemini evaluation has not finished for this job. Open Recommended Jobs
          to continue loading evaluations — scores are never invented in the
          browser.
        </p>
        <Button variant="outline" size="sm" asChild>
          <Link href="/jobs/recommended">Go to Recommended Jobs</Link>
        </Button>
      </div>
    );
  }

  if (status === "failed") {
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <EvaluationStatusBadge
            status={match.evaluation_status}
            sufficientInformation={match.sufficient_information}
            matchScore={match.match_score}
          />
        </div>
        <p className="text-sm text-muted-foreground">
          {friendlyEvaluationError(match.evaluation_error)}
        </p>
        <Button variant="outline" size="sm" asChild>
          <Link href="/jobs/recommended">Retry from Recommended Jobs</Link>
        </Button>
      </div>
    );
  }

  if (status === "insufficient_information") {
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap gap-2">
          <EvaluationStatusBadge
            status={match.evaluation_status}
            sufficientInformation={match.sufficient_information}
            matchScore={match.match_score}
          />
          <MatchScoreBadge
            score={match.match_score}
            status={match.evaluation_status}
            sufficientInformation={match.sufficient_information}
          />
        </div>
        <p className="text-sm text-muted-foreground">
          The available job information was not enough for a reliable Gemini
          evaluation. Any recommendation label without a score is not a ranked
          rejection.
        </p>
        {match.match_explanation ? (
          <p className="text-sm text-foreground/90">{match.match_explanation}</p>
        ) : null}
      </div>
    );
  }

  if (!scored) {
    return (
      <p className="text-sm text-muted-foreground">
        Match details are incomplete for this job.
      </p>
    );
  }

  const missingRequired =
    match.missing_required_skills?.length > 0
      ? match.missing_required_skills
      : match.missing_skills;

  const skillsSection = (
    <div className="grid gap-5 sm:grid-cols-2">
      <SkillList
        title="Matched professional skills"
        skills={match.matched_skills ?? []}
      />
      <SkillList title="Missing required skills" skills={missingRequired} />
      <SkillList
        title="Missing preferred skills"
        skills={match.missing_preferred_skills ?? []}
      />
      <SkillList
        title="Transferable skills"
        skills={match.transferable_skills ?? []}
      />
    </div>
  );

  const hasSkillsContent =
    (match.matched_skills?.length ?? 0) > 0 ||
    missingRequired.length > 0 ||
    (match.missing_preferred_skills?.length ?? 0) > 0 ||
    (match.transferable_skills?.length ?? 0) > 0;

  const experienceConcerns = (match.concerns ?? []).filter((item) =>
    /experience|years|senior|junior|overqualif/i.test(item),
  );
  const hasExperienceContent =
    Boolean(match.experience_compatibility) ||
    (match.relevant_experience?.length ?? 0) > 0 ||
    experienceConcerns.length > 0;
  const hasRoleContent =
    Boolean(match.role_relevance) || Boolean(match.match_explanation);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center gap-2">
        <EvaluationStatusBadge
          status={match.evaluation_status}
          sufficientInformation={match.sufficient_information}
          matchScore={match.match_score}
        />
        <MatchScoreBadge
          score={match.match_score}
          level={match.match_level}
          status={match.evaluation_status}
          sufficientInformation={match.sufficient_information}
        />
        <MatchLevelBadge
          level={match.match_level}
          score={match.match_score}
          status={match.evaluation_status}
          sufficientInformation={match.sufficient_information}
        />
        <MatchRecommendationBadge
          recommendation={match.recommendation}
          matchScore={match.match_score}
          status={match.evaluation_status}
          sufficientInformation={match.sufficient_information}
        />
        {match.evaluation_cached ? (
          <Badge variant="outline" className="font-normal text-muted-foreground">
            Cached
          </Badge>
        ) : null}
      </div>

      <p className="text-sm text-muted-foreground">
        Overall match score{" "}
        <span className="font-medium text-foreground">
          {formatMatchScore(match.match_score)}
        </span>{" "}
        comes from Gemini based on professional experience and evidenced skills.
        Factor rows below are explanatory only and are not recalculated in the
        browser.
      </p>

      {match.application_advice ? (
        <Section title="Should you apply?">
          <p className="text-sm font-medium text-foreground">
            {match.application_advice}
          </p>
          {match.recommendation ? (
            <p className="text-sm text-muted-foreground">
              Recommendation label: {match.recommendation}
            </p>
          ) : null}
        </Section>
      ) : null}

      {hasSkillsContent ? (
        <Section title="Skills compatibility">
          {match.skill_compatibility ? (
            <p className="text-sm text-muted-foreground">
              Label: {match.skill_compatibility}
            </p>
          ) : null}
          {skillsSection}
        </Section>
      ) : null}

      {hasExperienceContent || match.experience_flexibility_assessment ? (
        <Section title="Experience compatibility">
          <>
            {match.experience_compatibility ? (
              <p className="text-sm text-muted-foreground">
                Label: {match.experience_compatibility}
              </p>
            ) : null}
            {match.experience_flexibility_assessment ? (
              <p className="text-sm text-foreground/90">
                {match.experience_flexibility_assessment}
              </p>
            ) : null}
            <BulletList
              title="Relevant professional experience"
              items={match.relevant_experience ?? []}
            />
            <BulletList
              title="Experience-related concerns"
              items={experienceConcerns}
            />
          </>
        </Section>
      ) : null}

      {hasRoleContent ? (
        <Section title="Role relevance">
          <>
            {match.role_relevance ? (
              <p className="text-sm text-muted-foreground">
                Label: {match.role_relevance}
              </p>
            ) : null}
          </>
        </Section>
      ) : null}

      <BulletList
        title="Reasons this may fit"
        items={
          (match.match_reasons?.length
            ? match.match_reasons
            : match.strengths) ?? []
        }
      />
      <BulletList title="Strengths" items={match.strengths ?? []} />
      <BulletList title="Concerns" items={match.concerns ?? []} />

      {match.match_explanation ? (
        <Section title="Why this recommendation">
          <p className="text-sm text-foreground/90">{match.match_explanation}</p>
        </Section>
      ) : null}

      <BulletList
        title="Improvement suggestions"
        items={match.improvement_suggestions ?? []}
      />

      {orderedFactors.length > 0 || leftover.length > 0 ? (
        <Section title="Score breakdown (explanatory)">
          <div className="grid gap-2 sm:grid-cols-2">
            {[...orderedFactors, ...leftover].map((factor) => (
              <FactorRow key={factor.factor} factor={factor} />
            ))}
          </div>
        </Section>
      ) : null}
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
          Gemini match details from Recommended Jobs — scores are never
          recalculated in the browser.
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
              Match insights are not loaded for this job yet. Visit Recommended
              Jobs to evaluate matches with Gemini, then return here to review
              the details.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" size="sm" asChild>
                <Link href="/jobs/recommended">Recommended Jobs</Link>
              </Button>
              <Button variant="outline" size="sm" asChild>
                <Link href="/resume">Upload resume</Link>
              </Button>
            </div>
          </div>
        ) : null}
        {query.data ? <MatchInsightsBody match={query.data} /> : null}
      </CardContent>
    </Card>
  );
}
