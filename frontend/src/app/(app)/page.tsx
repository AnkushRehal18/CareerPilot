"use client";

import Link from "next/link";
import { BriefcaseBusiness, Radar, Sparkles } from "lucide-react";

import { Header } from "@/components/layout/header";
import { JobsTable } from "@/components/jobs/jobs-table";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useHealth } from "@/hooks/use-health";
import { useEnrichJobs, useJobs } from "@/hooks/use-jobs";
import { getApiBaseUrl } from "@/lib/api";

export default function DashboardPage() {
  const health = useHealth();
  const jobsQuery = useJobs({ page: 1, page_size: 8 });
  const enrichBatch = useEnrichJobs();

  const jobs = jobsQuery.data?.items ?? [];
  const total = jobsQuery.data?.total ?? 0;
  const enriched = jobs.filter(
    (job) =>
      job.enrichment_status === "success" ||
      job.enrichment_status === "partial",
  ).length;
  const pending = jobs.filter(
    (job) =>
      !job.enrichment_attempted || job.enrichment_status === "pending",
  ).length;
  const remote = jobs.filter((job) => job.is_remote).length;

  return (
    <>
      <Header
        title="Dashboard"
        description="Overview of discovered jobs and backend health"
      />
      <main className="flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <StatCard
            title="Total jobs"
            value={jobsQuery.isLoading ? "…" : String(total)}
            hint="Saved in SQLite"
          />
          <StatCard
            title="API status"
            value={
              health.isLoading
                ? "…"
                : health.data?.status === "ok"
                  ? "Healthy"
                  : "Offline"
            }
            hint={
              health.data
                ? `${health.data.app} v${health.data.version}`
                : getApiBaseUrl()
            }
          />
          <StatCard
            title="Enriched (page)"
            value={jobsQuery.isLoading ? "…" : String(enriched)}
            hint={`${pending} pending on this page`}
          />
          <StatCard
            title="Remote (page)"
            value={jobsQuery.isLoading ? "…" : String(remote)}
            hint="From latest jobs page"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          <Button asChild>
            <Link href="/jobs/discover">
              <Radar className="size-4" />
              Discover jobs
            </Link>
          </Button>
          <Button variant="outline" asChild>
            <Link href="/jobs">
              <BriefcaseBusiness className="size-4" />
              View all jobs
            </Link>
          </Button>
          <Button
            variant="secondary"
            disabled={enrichBatch.isPending}
            onClick={() => enrichBatch.mutate({ limit: 5 })}
          >
            <Sparkles className="size-4" />
            {enrichBatch.isPending ? "Enriching…" : "Enrich pending (5)"}
          </Button>
        </div>

        {enrichBatch.isError ? (
          <ErrorState error={enrichBatch.error} title="Batch enrichment failed" />
        ) : null}
        {enrichBatch.isSuccess ? (
          <p className="text-sm text-muted-foreground">
            Batch enrichment: {enrichBatch.data.succeeded} succeeded,{" "}
            {enrichBatch.data.failed} failed, {enrichBatch.data.skipped}{" "}
            skipped.
          </p>
        ) : null}

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Recent jobs</CardTitle>
              <CardDescription>Latest listings from the API</CardDescription>
            </div>
            <Button variant="outline" size="sm" asChild>
              <Link href="/jobs">See all</Link>
            </Button>
          </CardHeader>
          <CardContent>
            {jobsQuery.isLoading ? <LoadingBlock rows={5} /> : null}
            {jobsQuery.isError ? (
              <ErrorState error={jobsQuery.error} title="Could not load jobs" />
            ) : null}
            {jobsQuery.isSuccess && jobs.length === 0 ? (
              <EmptyState
                title="No jobs saved yet"
                description="Run discovery to pull listings from Indeed, LinkedIn, Glassdoor, or Google."
              />
            ) : null}
            {jobsQuery.isSuccess && jobs.length > 0 ? (
              <JobsTable jobs={jobs} />
            ) : null}
          </CardContent>
        </Card>
      </main>
    </>
  );
}

function StatCard({
  title,
  value,
  hint,
}: {
  title: string;
  value: string;
  hint: string;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription>{title}</CardDescription>
        <CardTitle className="text-3xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  );
}
