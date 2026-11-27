"use client";

import { Suspense, use } from "react";
import Link from "next/link";

import { Header } from "@/components/layout/header";
import { JobDetail } from "@/components/jobs/job-detail";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Button } from "@/components/ui/button";
import { useJob } from "@/hooks/use-jobs";

export default function JobDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <>
          <Header title="Job details" />
          <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
            <LoadingBlock rows={6} />
          </main>
        </>
      }
    >
      <JobDetailPageInner params={params} />
    </Suspense>
  );
}

function JobDetailPageInner({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: rawId } = use(params);
  const id = Number(rawId);
  const query = useJob(id);

  return (
    <>
      <Header
        title="Job details"
        description={
          query.data ? `${query.data.title} · ${query.data.company}` : undefined
        }
      />
      <main className="flex-1 px-4 py-6 sm:px-6 lg:px-8">
        {!Number.isFinite(id) || id <= 0 ? (
          <EmptyState title="Invalid job id" />
        ) : null}
        {query.isLoading ? <LoadingBlock rows={6} /> : null}
        {query.isError ? (
          <ErrorState error={query.error} title="Could not load job" />
        ) : null}
        {query.isSuccess && query.data === null ? (
          <div className="space-y-4">
            <EmptyState
              title="Job not found"
              description="This id is not in the saved jobs list."
            />
            <Button variant="outline" asChild>
              <Link href="/jobs">Back to jobs</Link>
            </Button>
          </div>
        ) : null}
        {query.data ? <JobDetail job={query.data} /> : null}
      </main>
    </>
  );
}
