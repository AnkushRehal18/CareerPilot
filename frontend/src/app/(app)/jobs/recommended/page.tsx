"use client";

import { useState } from "react";
import Link from "next/link";

import { MatchedJobCard } from "@/components/jobs/matched-job-card";
import { Header } from "@/components/layout/header";
import { EmptyState } from "@/components/shared/empty-state";
import { ErrorState } from "@/components/shared/error-state";
import { LoadingBlock } from "@/components/shared/loading-state";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useJobMatches } from "@/hooks/use-jobs";

const MIN_SCORE_OPTIONS = [
  { value: "all", label: "All", minScore: null },
  { value: "50", label: "50+", minScore: 50 },
  { value: "65", label: "65+", minScore: 65 },
  { value: "80", label: "80+", minScore: 80 },
] as const;

export default function RecommendedJobsPage() {
  const [page, setPage] = useState(1);
  const [minScoreKey, setMinScoreKey] =
    useState<(typeof MIN_SCORE_OPTIONS)[number]["value"]>("all");

  const selected =
    MIN_SCORE_OPTIONS.find((option) => option.value === minScoreKey) ??
    MIN_SCORE_OPTIONS[0];

  const query = useJobMatches({
    page,
    page_size: 20,
    min_score: selected.minScore,
  });

  const items = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const pageSize = query.data?.page_size ?? 20;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const missingProfile =
    query.isSuccess &&
    query.data?.profile_id == null &&
    (query.data?.message != null || total === 0);
  const engine = query.data?.evaluation_engine ?? "gemini";

  return (
    <>
      <Header
        title="Recommended Jobs"
        description="Jobs ranked against your saved profile by Gemini"
      />
      <main className="flex-1 space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card p-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="w-full max-w-xs space-y-1.5">
            <Label>Minimum match score</Label>
            <Select
              value={minScoreKey}
              onValueChange={(value) => {
                setMinScoreKey(
                  value as (typeof MIN_SCORE_OPTIONS)[number]["value"],
                );
                setPage(1);
              }}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Minimum score" />
              </SelectTrigger>
              <SelectContent>
                {MIN_SCORE_OPTIONS.map((option) => (
                  <SelectItem key={option.value} value={option.value}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">
              A minimum score shows only successful Gemini evaluations. Pending,
              failed, and insufficient-information jobs are excluded — that does
              not mean they are poor matches.
            </p>
          </div>
          <p className="text-sm text-muted-foreground">
            Engine: {engine} · Sorted by Gemini match score · {total} result
            {total === 1 ? "" : "s"}
            {query.isFetching && !query.isLoading ? " · Updating…" : ""}
          </p>
        </div>

        <div className="flex items-center justify-between gap-3">
          <p className="text-sm text-muted-foreground">
            Page {page} of {totalPages}
          </p>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1 || query.isFetching}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= totalPages || query.isFetching}
              onClick={() => setPage((current) => current + 1)}
            >
              Next
            </Button>
          </div>
        </div>

        {query.isLoading ? <LoadingBlock rows={6} /> : null}
        {query.isError ? (
          <ErrorState
            error={query.error}
            title="Could not load recommended jobs"
          />
        ) : null}

        {missingProfile ? (
          <div className="space-y-4">
            <EmptyState
              title="No candidate profile found"
              description={
                query.data?.message ??
                "Upload a resume or update your profile to unlock job matching."
              }
            />
            <div className="flex flex-wrap gap-2">
              <Button asChild>
                <Link href="/resume">Upload resume</Link>
              </Button>
              <Button variant="outline" asChild>
                <Link href="/profile">Update profile</Link>
              </Button>
            </div>
          </div>
        ) : null}

        {query.isSuccess && !missingProfile && items.length === 0 ? (
          <EmptyState
            title="No matching jobs"
            description={
              selected.minScore != null
                ? "No successful evaluations meet this score yet. Lower the filter, or keep “All” to see pending and failed evaluations too."
                : "Discover jobs first, then return here for ranked recommendations."
            }
          />
        ) : null}

        {query.isSuccess && items.length > 0 ? (
          <div className="grid gap-4">
            {items.map((job) => (
              <MatchedJobCard key={job.id} job={job} />
            ))}
          </div>
        ) : null}
      </main>
    </>
  );
}
