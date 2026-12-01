"use client";

import Link from "next/link";

import {
  MatchLevelBadge,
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

export function MatchedJobCard({ job }: { job: MatchedJob }) {
  const missingPreview = job.missing_skills.slice(0, 4);
  const missingExtra = Math.max(0, job.missing_skills.length - missingPreview.length);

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
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <MatchScoreBadge score={job.match_score} level={job.match_level} />
          <MatchLevelBadge level={job.match_level} score={job.match_score} />
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Matched skills
          </p>
          <SkillChips
            skills={job.matched_skills.slice(0, 8)}
            tone="matched"
            empty="No matched skills reported"
          />
        </div>
        <div className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Missing skills
          </p>
          <SkillChips
            skills={
              missingExtra > 0
                ? [...missingPreview, `+${missingExtra} more`]
                : missingPreview
            }
            tone="missing"
            empty="No missing skills listed"
          />
        </div>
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
