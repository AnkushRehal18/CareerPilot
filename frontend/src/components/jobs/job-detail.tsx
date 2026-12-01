"use client";

import Link from "next/link";
import { ExternalLink, Loader2 } from "lucide-react";

import { JobMatchInsights } from "@/components/jobs/job-match-insights";
import {
  EnrichmentBadge,
  RemoteBadge,
  SourceBadge,
} from "@/components/jobs/status-badge";
import { ErrorState } from "@/components/shared/error-state";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { useEnrichJob } from "@/hooks/use-jobs";
import { formatDate, formatExperience, titleCase } from "@/lib/format";
import type { Job } from "@/types/api";

function DetailItem({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="mt-1 text-sm text-foreground">{value || "—"}</dd>
    </div>
  );
}

export function JobDetail({ job }: { job: Job }) {
  const enrich = useEnrichJob(job.id);
  const current = enrich.data ?? job;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-2">
            <CardTitle className="text-2xl leading-tight">
              {current.title}
            </CardTitle>
            <CardDescription className="text-base text-foreground/80">
              {current.company}
              {current.location ? ` · ${current.location}` : ""}
            </CardDescription>
            <div className="flex flex-wrap gap-2 pt-1">
              <SourceBadge source={current.source} />
              <EnrichmentBadge status={current.enrichment_status} />
              <RemoteBadge isRemote={current.is_remote} />
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              onClick={() => enrich.mutate({ force: false })}
              disabled={enrich.isPending}
            >
              {enrich.isPending ? (
                <>
                  <Loader2 className="size-4 animate-spin" />
                  Enriching…
                </>
              ) : (
                "Enrich job"
              )}
            </Button>
            <Button
              variant="outline"
              onClick={() => enrich.mutate({ force: true })}
              disabled={enrich.isPending}
            >
              Force re-enrich
            </Button>
            {current.job_url ? (
              <Button variant="outline" asChild>
                <a href={current.job_url} target="_blank" rel="noreferrer">
                  Job URL
                  <ExternalLink className="size-3.5" />
                </a>
              </Button>
            ) : null}
            {current.apply_url ? (
              <Button variant="secondary" asChild>
                <a href={current.apply_url} target="_blank" rel="noreferrer">
                  Apply URL
                  <ExternalLink className="size-3.5" />
                </a>
              </Button>
            ) : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {enrich.isError ? (
            <ErrorState error={enrich.error} title="Enrichment failed" />
          ) : null}
          {enrich.isSuccess ? (
            <p className="text-sm text-muted-foreground">
              Enrichment finished with status{" "}
              <span className="font-medium text-foreground">
                {current.enrichment_status}
              </span>
              {current.enrichment_error
                ? `: ${current.enrichment_error}`
                : "."}
            </p>
          ) : null}
          {current.enrichment_error && !enrich.isSuccess ? (
            <p className="text-sm text-destructive">{current.enrichment_error}</p>
          ) : null}
        </CardContent>
      </Card>

      <JobMatchInsights jobId={job.id} />

      <Card>
        <CardHeader>
          <CardTitle>Details</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            <DetailItem label="Salary" value={current.salary} />
            <DetailItem
              label="Salary range"
              value={
                current.salary_min != null || current.salary_max != null
                  ? `${current.salary_currency ?? ""} ${current.salary_min ?? "?"} – ${current.salary_max ?? "?"}`.trim()
                  : null
              }
            />
            <DetailItem
              label="Employment type"
              value={titleCase(current.employment_type || current.job_type)}
            />
            <DetailItem
              label="Workplace type"
              value={titleCase(current.workplace_type)}
            />
            <DetailItem
              label="Experience"
              value={formatExperience(
                current.experience_min,
                current.experience_max,
              )}
            />
            <DetailItem label="Education" value={current.education} />
            <DetailItem label="Skills" value={current.skills} />
            <DetailItem
              label="Search keyword"
              value={current.search_keyword}
            />
            <DetailItem label="Created" value={formatDate(current.created_at)} />
            <DetailItem
              label="Enriched at"
              value={formatDate(current.enriched_at)}
            />
            <DetailItem
              label="Enrichment attempted"
              value={current.enrichment_attempted ? "Yes" : "No"}
            />
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Description</CardTitle>
        </CardHeader>
        <CardContent>
          {current.description ? (
            <div className="whitespace-pre-wrap text-sm leading-relaxed text-foreground/90">
              {current.description}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              No description available yet. Try enrichment.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Qualifications</CardTitle>
        </CardHeader>
        <CardContent>
          {current.qualifications ? (
            <div className="whitespace-pre-wrap text-sm leading-relaxed">
              {current.qualifications}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">—</p>
          )}
          <Separator className="my-4" />
          <Button variant="outline" asChild>
            <Link href="/jobs">Back to jobs</Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
